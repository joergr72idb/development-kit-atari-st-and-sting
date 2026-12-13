#ifndef STINGLIB_H
#define STINGLIB_H
#include "stingapi.h"

extern TPL *tpl;

void out(const char *s);
void outnum(long n);
void outip(uint32 ip);
long parse_num(const char *s);
int parse_ip(const char *s, uint32 *ip);
const char *cfg(const char *name, const char *def);
int sting_init(void);
void wait_key_or(int seconds);

#endif
