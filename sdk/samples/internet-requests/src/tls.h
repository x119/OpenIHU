/* tls.h - an encrypted connection over a socket that is already connected (tls.c, on BearSSL) */
#pragma once
#include "ihu_ws2.h"

typedef struct tls tls;

/* 0 if it fails: then *failed says what went wrong, and *error is a Winsock error or one of BearSSL's (BR_ERR_... in its headers) */
tls *tls_open(SOCKET s, const char *host, const wchar_t **failed, int *error);
int tls_send(tls *t, const char *from, int n);      /* 1: all sent */
int tls_recv(tls *t, char *to, int n);              /* how much came, 0: the server has finished, -1: broken off */
int tls_error(tls *t);
void tls_close(tls *t);                             /* frees the memory; the socket stays yours */

int recv_wait(SOCKET s, char *to, int n);           /* internet.c: recv, but gives up with error 10060 after 15 seconds of silence */
