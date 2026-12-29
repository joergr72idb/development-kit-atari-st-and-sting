#!/usr/bin/env python3
"""The C line of every address, for the Retro Workbench's inspector: build/NAME.lines from what a compiler can tell.

    clines.py cc65   OUT DBG                         cl65 -g -Wl --dbgfile,DBG
    clines.py sdcc   OUT CDB SOURCE...               sdcc --debug
    clines.py z88dk  OUT MAP                         zcc -Cc-gcline -Ca-debug -m (takes the line labels out of the map)
    clines.py gcc    OUT OBJDUMP PROGRAM SOURCE...   gcc -g, before the strip
    clines.py amiga  OUT PREFIX PROGRAM SOURCE=OBJECT...    each source also compiled alone, with -g
    clines.py watcom OUT WDUMP EXE SOURCE=OBJECT...  wcc -d1, a second link with DEBUG WATCOM LINES
    clines.py c68    OUT QCC MAP "FLAGS" SOURCE...   compiles and links once more, in OUT.d

The file: one line per piece of code, "840 ../../core/main.c:7", the address in hex as in the program's label file or map,
the source as the Makefile names it, sorted; "8B2 -" where code without a C line begins. The program itself does not
change. When anything goes wrong there is no OUT, one line says why, and the build goes on (exit 0).

The same file in every kit's tools/, a copy of retro-workbench's kits/tools/clines.py."""
import difflib
import os
import re
import shutil
import struct
import subprocess
import sys


def text(path):
    with open(path, encoding="latin-1") as f:
        return f.read()


def ran(*cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    out = r.stdout.decode("latin-1")
    if r.returncode:
        raise ValueError(f"{os.path.basename(cmd[0])}: {(out.strip().splitlines() or ['error'])[-1]}")
    return out


def by_name(sources):
    """A compiler that writes main.c only: the source with that name."""
    names = {}
    for s in sources:
        if names.setdefault(os.path.basename(s), s) != s:
            raise ValueError(f"two sources are called {os.path.basename(s)}")
    return names


def pairs(args):
    return [tuple(a.rsplit("=", 1)) for a in args]


def with_gaps(pieces):
    """[(start, size, file, line)] -> [(start, file, line)], with an end where nothing follows."""
    out, end = [], None
    for start, size, file, line in sorted(pieces, key=lambda p: (p[0], -p[1])):
        if end is not None and start > end:
            out.append((end, None, 0))
        out.append((start, file, line))
        end = max(end or 0, start + size)
    return out + ([(end, None, 0)] if end is not None else [])


def cc65(dbg):
    items = {}
    for l in text(dbg).splitlines():
        kind, _, rest = l.partition("\t")
        if kind in ("file", "line", "seg", "span"):
            f = dict(re.findall(r'(\w+)=("[^"]*"|[^,]*)', rest))
            items.setdefault(kind, {})[f["id"]] = f
    pieces = []
    for l in items.get("line", {}).values():
        if l.get("type") != "1" or "span" not in l:                 # 1 = from C
            continue
        for s in l["span"].split("+"):
            span = items["span"][s]
            start = int(items["seg"][span["seg"]]["start"], 16) + int(span["start"])
            pieces.append((start, int(span["size"]), items["file"][l["file"]]["name"].strip('"'), int(l["line"])))
    return with_gaps(pieces)


def sdcc(cdb, *sources):
    names = by_name(sources)
    return [(int(a, 16), names[f], int(n)) for f, n, a in re.findall(r"^L:C\$(.+?)\$(\d+)\$[^:]*:([0-9A-F]+)$", text(cdb), re.M) if f in names]


def z88dk(mapfile):
    t = text(mapfile)
    # only the lines inside functions (FILE::FUNCTION::...): variables and headers are noted too, wherever the code is just then
    found = re.findall(r"^__C_LINE_\d+\w*\s*= \$([0-9A-F]+) ;.*, ([^,\n]+?)::[^\n]*:(\d+)$", t, re.M)
    with open(mapfile, "w", encoding="latin-1") as f:                # older workbenches would take them for names
        f.write(re.sub(r"^__C_LINE_.*\n", "", t, flags=re.M))
    return [(int(a, 16), file, int(n)) for a, file, n in found]


def dwarf(objdump, program):
    """The rows of objdump's line table: (address, file name, line)."""
    t = ran(objdump, "--dwarf=decodedline", program)
    return [(int(a, 16), f, int(n)) for f, n, a in re.findall(r"^(\S+)\s+(\d+)\s+(0x[0-9a-f]+|0)\b", t, re.M)]


def gcc(objdump, program, *sources):
    names = by_name(sources)
    return [(a, names.get(f), n) for a, f, n in dwarf(objdump, program)]


def amiga(prefix, program, *objects):
    def functions(file):
        return {n: int(a, 16) for a, n in re.findall(r"^([0-9a-f]{8}) [Tt] (_\w+)$", ran(prefix + "nm", file), re.M)}
    there, out = functions(program), []
    for source, obj in pairs(objects):
        here = functions(obj)
        moved = {there[n] - a for n, a in here.items() if n in there}
        if not here:
            continue
        if len(moved) != 1:
            raise ValueError(f"{os.path.basename(source)} is not in the program as compiled alone")
        base = moved.pop()
        out += [(base + a, source if f == os.path.basename(source) else None, n) for a, f, n in dwarf(prefix + "objdump", obj)]
    return out


def watcom(wdump, exe, *objects):
    t = ran(wdump, "-q", "-Dman", exe)
    sources = {o.lower(): s for s, o in pairs(objects)}
    where = {}
    for base, block in re.findall(r"^ Base:.*?seg = ([0-9A-F]+H,\s+off = [0-9A-F]+)H\n((?:\s+\d+\) .*\n)*)", t, re.M):
        seg = int(base.split("H")[0], 16)
        for file, at in re.findall(r"fileoff = ([0-9A-F]+)H,.*?@([0-9A-F]+)H", block):
            where[int(file, 16)] = seg * 16 + int(at, 16)
    out = []
    for name, module in re.findall(r"^\s+\d+\) Name:\s+(\S+)\n(.*?)(?=^\s+\d+\) Name:|^\s+Addr Info|\Z)", t, re.M | re.S):
        source = sources.get(name.lower())
        for info, rows in re.findall(r"^\s+Data \d+:.*?addr info off = ([0-9A-F]+)H.*\n((?:\s+number =.*\n)*)", module, re.M):
            if source:
                out += [(where[int(info, 16)] + int(a, 16), source, int(n))
                        for n, a in re.findall(r"number =\s+(\d+),\s+code offset = ([0-9A-F]+)H", rows)]
    return out


def c68(tmp, qcc, mapfile, flags, *sources):
    """C68 leaves out some optimisations when it notes the lines (-g). So the notes are moved to the same instructions of
    the normal compile, as labels, and a table of the labels goes into the data of a second program."""
    os.makedirs(tmp, exist_ok=True)
    flags = [("-I" + os.path.abspath(f[2:])) if f.startswith("-I") else f for f in flags.split()]
    asm = []
    for i, source in enumerate(sources):
        shutil.copy(source, f"{tmp}/s{i}.c")                          # short names: qcc cuts long paths
        got = []
        for extra in (["-g"], []):
            ran(qcc, *flags, *extra, "-S", f"s{i}.c", cwd=tmp)
            got.append([l for l in text(f"{tmp}/s{i}.s").splitlines() if not l.startswith("!")])
        noted, notes = [], []                                         # the -g text without its notes; (its row, line)
        for l in got[0]:
            m = re.match(r"\t\.line\t(\d+)", l)
            if m:
                notes.append((len(noted), int(m[1])))
            else:
                noted.append(l)
        to = {}
        for a, b, n in difflib.SequenceMatcher(None, noted, got[1], autojunk=False).get_matching_blocks():
            to.update({a + k: b + k for k in range(n)})
        labels, table = {}, []
        for n, (row, line) in enumerate(notes):
            if row in to:
                labels.setdefault(to[row], []).append(f"_LN{i}_{n}")
                table.append(f"\t.data4\t{line},_LN{i}_{n}")
        with open(f"{tmp}/l{i}.s", "w", encoding="latin-1") as f:
            for k, l in enumerate(got[1]):
                f.write("".join(f"{x}:\n" for x in labels.get(k, [])) + l + "\n")
            f.write(f'\t.sect\t.data\n\t.align\t2\n\t.ascii\t"RPLINES{chr(65 + i)}"\n\t.data4\t{len(table)}\n' + "\n".join(table) + "\n")
        asm.append(f"l{i}.s")
    ran(qcc, *flags, "-ms", "-o", "lines", *asm, cwd=tmp)

    def functions(path):
        return sorted((int(a, 16), n) for n, a in re.findall(r"^(_\S+)\s+([0-9A-F]{8})\*?\s+TEXT\b", text(path), re.M))
    if functions(f"{tmp}/lines.MAP") != functions(mapfile):
        raise ValueError("the program with the line labels came out different")
    out = []
    with open(f"{tmp}/lines", "rb") as f:
        b = f.read()
    for m in re.finditer(rb"RPLINES([A-Z])", b):
        n, = struct.unpack_from(">I", b, m.end())
        out += [(at, sources[m[1][0] - 65], line) for line, at in struct.iter_unpack(">II", b[m.end() + 4:m.end() + 4 + 8 * n])]
    return out


def main():
    kind, out, *args = sys.argv[1:]
    try:
        if kind == "c68":
            args.insert(0, out + ".d")
        rows = {"cc65": cc65, "sdcc": sdcc, "z88dk": z88dk, "gcc": gcc, "amiga": amiga, "watcom": watcom, "c68": c68}[kind](*args)
        if not any(f for _, f, _ in rows):
            raise ValueError("the compiler wrote no line numbers")
        last, lines = None, []
        for a, f, n in sorted(rows, key=lambda r: r[0]):              # stable: the last one at an address is the innermost
            what = f"{f}:{n}" if f else "-"
            if lines and lines[-1][0] == a and what == "-":
                continue
            if what != last:
                lines.append((a, what))
            last = what
        with open(out, "w", encoding="utf-8") as f:
            f.write("".join(f"{a:X} {w}\n" for a, w in lines))
    except Exception as e:                                            # whatever it is: the program is built, only this is missing
        if os.path.exists(out):
            os.remove(out)
        print(f"no C lines for the inspector: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
