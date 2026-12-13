/*
 * The part of the STinG client API (TPL) that the kit's programs use - written for this kit
 * from the layout in STinG 1.26's TRANSPRT.H (Peter Rottengatter, Ronald Andersson).
 *
 * Build with: -m68000 -mshort -ffixed-d2 -ffixed-a2 -nostdlib
 *   -mshort             STinG (Pure C) passes and returns 16-bit ints
 *   -ffixed-d2/-a2      Pure C functions may change d2 and a2; gcc must not keep values there
 * Pointers come back in d0 (STinG's functions are cdecl), which is where gcc reads them.
 */
#ifndef STINGAPI_H
#define STINGAPI_H

typedef short int16;
typedef unsigned short uint16;
typedef long int32;
typedef unsigned long uint32;
typedef unsigned char uint8;

#define STIK_COOKIE   0x5354694BL           /* 'STiK' */
#define STIK_MAGIC    "STiKmagic"

typedef struct {
    const char *module, *author, *version;
} DRV_HDR;

typedef struct {
    char magic[10];
    DRV_HDR *(*get_dftab)(const char *name);   /* "TRANSPORT_TCPIP" gives the TPL */
    int16 (*ETM_exec)(const char *name);
    void *cfg;
    void *sting_basepage;
} DRV_LIST;

typedef struct {
    const char *module, *author, *version;
    void *(*KRmalloc)(int32 length);
    void (*KRfree)(void *block);
    int32 (*KRgetfree)(int16 which);
    void *(*KRrealloc)(void *block, int32 length);
    const char *(*get_err_text)(int16 error);
    const char *(*getvstr)(const char *name);   /* a DEFAULT.CFG variable, "0" if missing */
    int16 (*carrier_detect)(void);
    int16 (*TCP_open)(uint32 host, uint16 port, uint16 tos, uint16 buffer);
    int16 (*TCP_close)(int16 handle, int16 timeout, int16 *result);
    int16 (*TCP_send)(int16 handle, const void *buffer, int16 length);
    int16 (*TCP_wait_state)(int16 handle, int16 state, int16 timeout);
    int16 (*TCP_ack_wait)(int16 handle, int16 timeout);
    int16 (*UDP_open)(uint32 host, uint16 port);
    int16 (*UDP_close)(int16 handle);
    int16 (*UDP_send)(int16 handle, const void *buffer, int16 length);
    int16 (*CNkick)(int16 handle);
    int16 (*CNbyte_count)(int16 handle);
    int16 (*CNget_char)(int16 handle);
    void *(*CNget_NDB)(int16 handle);
    int16 (*CNget_block)(int16 handle, void *buffer, int16 length);
    void (*housekeep)(void);
    int16 (*resolve)(const char *domain, char **real, uint32 *list, int16 listlen);
    void (*ser_disable)(void);
    void (*ser_enable)(void);
    int16 (*set_flag)(int16 flag);
    void (*clear_flag)(int16 flag);
    void *(*CNgetinfo)(int16 handle);
    int16 (*on_port)(const char *port);         /* switch a port on: TRUE (-1) if it worked */
    void (*off_port)(const char *port);
    int16 (*setvstr)(const char *name, const char *value);
    int16 (*query_port)(const char *port);      /* TRUE if the port is on */
    int16 (*CNgets)(int16 handle, char *buffer, int16 length, char delim);
    int16 (*ICMP_send)(uint32 host, uint8 type, uint8 code, const void *data, uint16 length);
    int16 (*ICMP_handler)(void *handler, int16 install);
    void (*ICMP_discard)(void *datagram);
    int16 (*TCP_info)(int16 handle, void *buffer);
    int16 (*cntrl_port)(const char *port, uint32 argument, int16 code);
} TPL;

typedef struct {                        /* for CTL_KERN_FIRST_PORT / NEXT_PORT (port name NULL) */
    void *opaque;
    int16 name_len;
    char *port_name;
} PNTA;

/* cntrl_port codes */
#define CTL_KERN_FIRST_PORT    (('K' << 8) | 'F')
#define CTL_KERN_NEXT_PORT     (('K' << 8) | 'N')
#define CTL_GENERIC_SET_IP     (('G' << 8) | 'H')
#define CTL_GENERIC_GET_IP     (('G' << 8) | 'I')
#define CTL_GENERIC_SET_MASK   (('G' << 8) | 'L')
#define CTL_GENERIC_SET_MTU    (('G' << 8) | 'N')
#define CTL_SERIAL_SET_PRTCL   (('S' << 8) | 'P')   /* 0 = SLIP, 1 = PPP */

/* ---------- for port drivers (STX modules), layout from STinG 1.26's TRANSPRT.H / PORT.H ---------- */

typedef struct ip_dgram {
    uint8 hdr[20];                      /* IP header as sent (STinG fills in the checksum) */
    void *options;
    int16 opt_length;
    void *pkt_data;
    int16 pkt_length;
    uint32 timeout;
    uint32 ip_gateway;
    void *recvd;                        /* receiving port */
    struct ip_dgram *next;
} IP_DGRAM;

struct drv_desc;
typedef struct port_desc {
    char *name;
    int16 type;                         /* L_SER_PTP for a serial point-to-point link */
    int16 active;
    uint32 flags;
    uint32 ip_addr;
    uint32 sub_mask;
    int16 mtu, max_mtu;
    int32 stat_sd_data;
    IP_DGRAM *send;                     /* the kernel queues outgoing datagrams here */
    int32 stat_rcv_data;
    IP_DGRAM *receive;                  /* the driver queues incoming datagrams here */
    int16 stat_dropped;
    struct drv_desc *driver;
    struct port_desc *next;
} PORT;

typedef struct drv_desc {
    int16 (*set_state)(PORT *port, int16 state);
    int16 (*cntrl)(PORT *port, uint32 argument, int16 code);
    void (*send)(PORT *port);
    void (*receive)(PORT *port);
    char *name, *version;
    uint16 date;                        /* GEMDOS date */
    char *author;
    struct drv_desc *next;
    void *basepage;
} DRIVER;

#define L_SER_PTP 1

typedef struct {
    const char *module, *author, *version;
    void (*set_dgram_ttl)(IP_DGRAM *dgram);
    int16 (*check_dgram_ttl)(IP_DGRAM *dgram);
    int16 (*load_routing_table)(void);
    int32 (*set_sysvars)(int16 active, int16 fraction);
    void (*query_chains)(void **ports, void **drivers, void **layers);
    void *IP_send, *IP_fetch, *IP_handler;
    void (*IP_discard)(IP_DGRAM *dgram, int16 all);
    void *PRTCL_announce, *PRTCL_get_parameters, *PRTCL_request, *PRTCL_release, *PRTCL_lookup;
    void *TIMER_call;
    int32 (*TIMER_now)(void);
    int32 (*TIMER_elapsed)(int32 then);
} STX;

#define E_FNAVAIL   -32
#define E_PARAMETER -30

#define TCP_ACTIVE   0
#define TESTABLISH   4

#define E_NORMAL     0
#define E_NODATA    -2
#define E_EOF       -3

#endif
