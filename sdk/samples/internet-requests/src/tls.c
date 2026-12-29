/* tls.c - HTTPS: TLS 1.2 with BearSSL by Thomas Pornin (third_party/bearssl, MIT).
 *
 * An app needs four things for it, and the unit does not hand them over by itself:
 *   roots    the certificate authorities to trust: cacert.pem in the package
 *   time     a certificate is only good between two dates. If the unit's clock is wrong, every one is refused
 *   random   numbers nobody can guess
 *   memory   about 40 KB for each connection
 * All of it runs on the request's thread. */
#include "tls.h"
#include <bearssl.h>

struct tls {
  br_ssl_client_context client;
  br_x509_minimal_context x509;
  br_sslio_context io;
  SOCKET socket;
  int error;                             /* of Winsock */
  unsigned char buffer[BR_SSL_BUFSIZE_BIDI];
};

/* ---- the roots, read once from cacert.pem and kept ------------------------------------------------------------------------ */

extern wchar_t g_base[260];              /* the folder of the app (main.cpp) */
static br_x509_trust_anchor g_root[200];
static unsigned g_roots;

typedef struct { unsigned char *p; size_t n; } bytes;

static void append(void *to, const void *p, size_t n)                   /* BearSSL hands over a name in pieces */
{
  bytes *b = to;
  unsigned char *q = ihu_alloc(b->n + n);
  if (q) { memcpy(q, b->p, b->n); memcpy(q + b->n, p, n); }
  ihu_free(b->p);
  b->p = q; b->n = q ? b->n + n : 0;
}

static unsigned char *copy(const unsigned char *p, size_t n)
{
  unsigned char *q = ihu_alloc(n);
  if (q) memcpy(q, p, n);
  return q;
}

static void add_root(const unsigned char *der, size_t n)
{
  static br_x509_decoder_context decoder;
  bytes name = { 0, 0 };
  br_x509_trust_anchor a = { { 0, 0 }, 0, { 0 } };
  const br_x509_pkey *key;
  int ok = 0;
  br_x509_decoder_init(&decoder, append, &name);
  br_x509_decoder_push(&decoder, der, n);
  key = br_x509_decoder_get_pkey(&decoder);
  if (key && name.p) {
    a.dn.data = name.p; a.dn.len = name.n;
    a.flags = br_x509_decoder_isCA(&decoder) ? BR_X509_TA_CA : 0;
    a.pkey = *key;                       /* its numbers are still in the decoder: copy them */
    if (key->key_type == BR_KEYTYPE_RSA) {
      a.pkey.key.rsa.n = copy(key->key.rsa.n, key->key.rsa.nlen);
      a.pkey.key.rsa.e = copy(key->key.rsa.e, key->key.rsa.elen);
      ok = a.pkey.key.rsa.n && a.pkey.key.rsa.e;
    } else if (key->key_type == BR_KEYTYPE_EC) {
      a.pkey.key.ec.q = copy(key->key.ec.q, key->key.ec.qlen);
      ok = a.pkey.key.ec.q != 0;
    }
  }
  if (ok) g_root[g_roots++] = a; else ihu_free(name.p);
}

static int letter(char c)
{
  return c >= 'A' && c <= 'Z' ? c - 'A' : c >= 'a' && c <= 'z' ? c - 'a' + 26 : c >= '0' && c <= '9' ? c - '0' + 52 : c == '+' ? 62 : c == '/' ? 63 : -1;
}

static void load_roots(void)
{
  static const char BEGIN[] = "-----BEGIN CERTIFICATE-----";
  static unsigned char der[8192];
  static wchar_t path[300];
  char *pem, *p;
  wsprintfW(path, L"%sapp\\cacert.pem", g_base);
  pem = p = ihu_read_file(path, 0);      /* with a 0 at its end */
  while (p && *p && g_roots < sizeof g_root / sizeof *g_root) {
    unsigned n = 0, bits = 0, have = 0;
    if (memcmp(p, BEGIN, sizeof BEGIN - 1)) { p++; continue; }
    for (p += sizeof BEGIN - 1; *p && *p != '-'; p++) {                 /* base64, up to "-----END" */
      if (letter(*p) < 0) continue;
      bits = bits << 6 | (unsigned)letter(*p); have += 6;
      if (have >= 8) { have -= 8; if (n < sizeof der) der[n++] = (unsigned char)(bits >> have); }
    }
    add_root(der, n);
  }
  ihu_free(pem);
  ihu_log(L"[tls] %u roots from cacert.pem", g_roots);
}

/* ---- the time, as BearSSL wants it: days since 1 January of the year 0, and seconds of the day ----------------------------- */

static void set_time(br_x509_minimal_context *x)
{
  WORD t[8] = { 0 };                     /* year, month, day of the week, day, hour, minute, second, milliseconds; UTC */
  unsigned y, m;
  GetSystemTime(t);
  y = t[0]; m = t[1];
  ihu_log(L"[tls] the unit's clock says %u-%u-%u %u:%u UTC", y, m, t[3], t[4], t[5]);
  if (m <= 2) { y--; m += 12; }          /* the year begins in March, so that the leap day is its last one */
  br_x509_minimal_set_time(x, y * 365 + y / 4 - y / 100 + y / 400 + (153 * (m - 3) + 2) / 5 + t[3] + 59, t[4] * 3600u + t[5] * 60u + t[6]);
}

/* ---- the connection ------------------------------------------------------------------------------------------------------- */

static int low_read(void *me, unsigned char *to, size_t n)
{
  tls *t = me;
  int k = recv_wait(t->socket, (char *)to, (int)n);
  if (k < 0) t->error = WSAGetLastError();
  return k > 0 ? k : -1;
}

static int low_write(void *me, const unsigned char *from, size_t n)
{
  tls *t = me;
  int k = send(t->socket, (const char *)from, (int)n, 0);
  if (k < 0) t->error = WSAGetLastError();
  return k > 0 ? k : -1;
}

int tls_error(tls *t)
{
  int e = br_ssl_engine_last_error(&t->client.eng);
  return t->error && (!e || e == BR_ERR_IO) ? t->error : e;
}

tls *tls_open(SOCKET s, const char *host, const wchar_t **failed, int *error)
{
  static volatile int busy;              /* an earlier request that took too long may still be in here */
  br_ssl_session_parameters p;
  BYTE seed[32];
  tls *t = ihu_alloc(sizeof *t);
  *error = 0;
  if (!t) { *failed = L"No memory"; return 0; }
  t->socket = s;
  while (__sync_lock_test_and_set(&busy, 1)) Sleep(20);
  if (!g_roots) load_roots();
  __sync_lock_release(&busy);

  br_ssl_client_init_full(&t->client, &t->x509, g_root, g_roots);       /* every cipher BearSSL has ... */
  br_ssl_engine_set_versions(&t->client.eng, BR_TLS12, BR_TLS12);       /* ... but nothing older than TLS 1.2 */
  br_ssl_engine_set_buffer(&t->client.eng, t->buffer, sizeof t->buffer, 1);
  set_time(&t->x509);
  if (!CeGenRandom(sizeof seed, seed)) { *failed = L"No random numbers"; *error = (int)GetLastError(); tls_close(t); return 0; }
  br_ssl_engine_inject_entropy(&t->client.eng, seed, sizeof seed);

  br_ssl_client_reset(&t->client, host, 0);                             /* the name goes to the server, and has to be in its certificate */
  br_sslio_init(&t->io, &t->client.eng, low_read, t, low_write, t);
  if (br_sslio_flush(&t->io) < 0 || !(br_ssl_engine_current_state(&t->client.eng) & BR_SSL_SENDAPP)) {      /* the handshake */
    int e = *error = tls_error(t);
    *failed = e == BR_ERR_X509_EXPIRED ? L"Certificate not valid today: is the clock right?"
            : e == BR_ERR_X509_NOT_TRUSTED ? L"Certificate not trusted"
            : e == BR_ERR_X509_BAD_SERVER_NAME ? L"Certificate of another server"
            : e > 10000 || !e ? L"Connection lost" : L"No secure connection";
    tls_close(t);
    return 0;
  }
  br_ssl_engine_get_session_parameters(&t->client.eng, &p);
  ihu_log(L"[tls] secure: version %x (303 is TLS 1.2), cipher %x", p.version, p.cipher_suite);
  return t;
}

int tls_send(tls *t, const char *from, int n) { return !br_sslio_write_all(&t->io, from, (size_t)n) && !br_sslio_flush(&t->io); }

int tls_recv(tls *t, char *to, int n)
{
  int k = br_sslio_read(&t->io, to, (size_t)n);
  return k > 0 ? k : tls_error(t) ? -1 : 0;                             /* a server that has finished says so. Without that, somebody cut the answer short */
}

void tls_close(tls *t)
{
  if (!t) return;
  memset(t, 0, sizeof *t);
  __asm__ volatile("" : : "r"(t) : "memory");                           /* so that the compiler does not leave the memset out */
  ihu_free(t);
}
