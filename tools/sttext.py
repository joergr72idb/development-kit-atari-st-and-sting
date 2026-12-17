#!/usr/bin/env python3
"""The ST's text screen as plain text, read from a Hatari screenshot (make shot).

    sttext.py SHOT.png TOS.img OUT.txt

The ST keeps no text in memory: text is pixels. So every character cell of the screenshot is
compared with the system fonts of the TOS image: its GEM font headers ("8x8 system font",
"8x16 system font") give where each font's bitmap is (256 characters side by side, `form_width`
bytes a row). Works with EmuTOS and with Atari's TOS (the same header).

Hatari's screenshot: low resolution = 320x200 doubled (a pixel is 2x2), medium = 640x200 with each
line doubled, both with a border (the screen at column 96, row 58); high resolution = 640x400
without a border. Each of the three (8x8 font in low/medium, 8x16 in high) is tried at those
positions; the one with the most exact matches is taken, then each cell is the font character it
matches, or the nearest one within NEAR pixels.

A cell is split into its darker and brighter pixels; it is a character when that shape (or the
inverted one) is one of the font's, a space when it has one colour, else '#'. Like the C64 kit's
shot.txt: plain ASCII, inverse characters as normal ones, no spaces at the line ends.
"""
import re
import struct
import sys
import zlib

NEAR = 4                    # differing pixels a shape may have and still be a character
# resolution: (font height, columns, lines, pixel width, pixel height in the screenshot)
RESOLUTIONS = {"low": (8, 40, 25, 2, 2), "medium": (8, 80, 25, 1, 2), "high": (16, 80, 25, 1, 1)}
SCREEN_W, SCREEN_H = 640, 400   # the screen's size in the screenshot, in every resolution


def read_png(path):
    """8-bit RGB, RGBA or palette PNG -> (width, height, rows of brightness values)."""
    data = open(path, "rb").read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        sys.exit(f"sttext: {path} is no PNG")
    pos, idat, plte = 8, b"", b""
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + n]
        pos += 12 + n
        if kind == b"IHDR":
            w, h, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
            if depth != 8 or ctype not in (2, 3, 6) or interlace:
                sys.exit(f"sttext: {path}: only 8-bit RGB, RGBA or palette PNGs without interlacing")
        elif kind == b"PLTE":
            plte = chunk
        elif kind == b"IDAT":
            idat += chunk
    raw = zlib.decompress(idat)
    bpp = {2: 3, 3: 1, 6: 4}[ctype]
    pal = [0.3 * plte[i] + 0.59 * plte[i + 1] + 0.11 * plte[i + 2] for i in range(0, len(plte) - 2, 3)]
    stride = w * bpp
    rows, prev, p = [], bytearray(stride), 0
    for _ in range(h):
        f = raw[p]
        line = bytearray(raw[p + 1:p + 1 + stride])
        p += 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + b) & 255
            elif f == 3:
                line[x] = (line[x] + ((a + b) >> 1)) & 255
            elif f == 4:
                c = prev[x - bpp] if x >= bpp else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        if ctype == 3:
            rows.append([pal[i] for i in line])
        else:
            rows.append([0.3 * line[x] + 0.59 * line[x + 1] + 0.11 * line[x + 2] for x in range(0, stride, bpp)])
        prev = line
    return w, h, rows


def fonts(tos):
    """Font height -> {shape: character} from the GEM font headers in the TOS image."""
    out = {}
    for m in re.finditer(rb"(8x8|8x16) system font\0", tos):
        hdr = m.start() - 4
        first, last = struct.unpack(">HH", tos[hdr + 36:hdr + 40])
        dat, form_w, form_h = struct.unpack(">Ihh", tos[hdr + 76:hdr + 84])
        base = 0xFC0000 if dat >= 0xFC0000 else 0xE00000     # 192 KB or 256/512 KB TOS
        o = dat - base
        table = {}
        for code in range(min(last, 126), max(first, 32) - 1, -1):   # lower codes win on a tie
            shape = 0
            for r in range(form_h):
                shape = shape << 8 | tos[o + r * form_w + code - first]
            if shape:
                table[shape] = chr(code)
        out[form_h] = table
    return out


def cell_shape(lum, x0, y0, fh, pw, ph):
    vals = [lum[y0 + r * ph][x0 + c * pw] for r in range(fh) for c in range(8)]
    lo, hi = min(vals), max(vals)
    if hi - lo < 24:
        return None
    mid = (lo + hi) / 2
    shape = 0
    for v in vals:
        shape = shape << 1 | (v > mid)
    return shape


def cells(w, h, res, x0, y0):
    fh, cols, lines, pw, ph = RESOLUTIONS[res]
    if x0 < 0 or y0 < 0 or x0 + SCREEN_W > w or y0 + SCREEN_H > h:
        return []
    return [[(x0 + cx * 8 * pw, y0 + cy * fh * ph) for cx in range(cols)] for cy in range(lines)]


def nearest(shape, table, bits):
    full = (1 << bits) - 1
    best, ch = NEAR + 1, None
    for g, c in table.items():
        d = min(bin(shape ^ g).count("1"), bin(shape ^ full ^ g).count("1"))
        if d < best:
            best, ch = d, c
    return ch


def read_screen(w, h, lum, tables):
    origins = {(96, 58), (0, 0), ((w - SCREEN_W) // 2, (h - SCREEN_H) // 2)}
    best = None
    for res, (fh, _, _, pw, ph) in RESOLUTIONS.items():
        table = tables.get(fh)
        if not table:
            continue
        full = (1 << (8 * fh)) - 1
        for x0, y0 in origins:
            grid = cells(w, h, res, x0, y0)
            score = 0
            for line in grid:
                for x, y in line:
                    s = cell_shape(lum, x, y, fh, pw, ph)
                    score += s is not None and (s in table or s ^ full in table)
            if grid and (best is None or score > best[0]):
                best = (score, res, grid)
    if best is None:
        sys.exit("sttext: the screenshot is smaller than an ST screen")
    _, res, grid = best
    fh, _, _, pw, ph = RESOLUTIONS[res]
    table, full = tables[fh], (1 << (8 * fh)) - 1
    out = []
    for line in grid:
        text = ""
        for x, y in line:
            s = cell_shape(lum, x, y, fh, pw, ph)
            text += " " if s is None else table.get(s) or table.get(s ^ full) or nearest(s, table, 8 * fh) or "#"
        out.append(text.rstrip())
    while out and not out[-1]:
        out.pop()
    return out


def main():
    if len(sys.argv) != 4:
        sys.exit("usage: sttext.py SHOT.png TOS.img OUT.txt")
    w, h, lum = read_png(sys.argv[1])
    tables = fonts(open(sys.argv[2], "rb").read())
    if not tables:
        sys.exit(f"sttext: no system font found in {sys.argv[2]}")
    lines = read_screen(w, h, lum, tables)
    with open(sys.argv[3], "w") as f:
        f.write("".join(l + "\n" for l in lines))


if __name__ == "__main__":
    main()
