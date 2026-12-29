/* internet.c - how an app on the unit gets out to the internet. This file is the sample; the rest is the usual app around it.
 *
 * An ordinary connect() fails with error 10013: the unit's firewall refuses it. Two things open it, both needed:
 *   1. register_host   tells the unit's network framework which host the app wants
 *   2. open_firewall   adds a "hard" permit for the ports to the Windows firewall
 * After that ordinary sockets work (3. talk). For https:// the talking goes through tls.c. Everything that can block runs on a thread, so the screen never stands still. */
#include "internet.h"
#include "tls.h"

const wchar_t *internet_status = L"", *internet_response = L"";

/* ---- 1. the host, registered with QVICIFStreamCore in QtVictoriaIF.dll: only on the main thread ---------------------- */

typedef struct { const char *p; unsigned n; } stream_text;              /* n: without the 0 at the end */
typedef struct { void *const *vtable; } stream_callback;

static void *(*stream_instance)(void);
static int (*stream_set_on)(void *core, const stream_callback *, unsigned short);      /* returns a C++ bool: only the lowest byte counts */
static int (*stream_set_off)(void *core);
static int (*stream_connect)(void *core, const stream_text *url, unsigned short, int, const stream_text *);
static int (*stream_control)(void *core, int what);                     /* 0 start, 1 stop */

static void *g_core;                                                    /* set while a host is registered */
static volatile int g_answered;

/* The framework calls the third function with its answer. In the car it never did; 2 seconds of silence mean yes. */
static void on_nothing(void *me) {}
static void on_status(void *me, int status, const void *data, unsigned n) { ihu_log(L"[internet] framework says %d (0 is yes)", status); g_answered = 1; }
static void *const g_vtable[4] = { (void *)on_nothing, (void *)on_nothing, (void *)on_status, (void *)on_nothing };
static const stream_callback g_callback = { g_vtable };

static void register_host(const char *address)                          /* "https://<host>:443/" or "http://<host>:80/" */
{
  static const stream_text none = { "", 0 };
  const stream_text url = { address, strlen(address) };
  int on, a = 0, b = 0;
  g_answered = 0;
  if (!stream_control) {                                                /* loaded while running: in the import table it could keep the app from starting */
    HANDLE m = LoadLibraryW(L"QtVictoriaIF.dll");
    if (!m) { ihu_log(L"[internet] no QtVictoriaIF.dll, error %u", GetLastError()); return; }
    stream_instance = GetProcAddressW(m, L"?GetInstance@QVICIFStreamCore@@SAPAV1@XZ");
    stream_set_on = GetProcAddressW(m, L"?SetOnEventCallback@QVICIFStreamCore@@QAA_NPAVAbstractQVICIFStreamCoreCallback@@G@Z");
    stream_set_off = GetProcAddressW(m, L"?SetOffEventCallback@QVICIFStreamCore@@QAA_NXZ");
    stream_connect = GetProcAddressW(m, L"?RequestStreamConnection@QVICIFStreamCore@@QBA?AW4QVICIF_RES_TYPE@1@UQVICIF_Common_String@@GW4QVICIF_STREAM_TYPE@1@0@Z");
    if (stream_instance && stream_set_on && stream_set_off && stream_connect)
      stream_control = GetProcAddressW(m, L"?RequestStreamControl@QVICIFStreamCore@@QBA?AW4QVICIF_RES_TYPE@1@W4QVICIF_CONTROL_TYPE@1@@Z");
    if (!stream_control) { ihu_log(L"[internet] QtVictoriaIF.dll lacks a function"); return; }
  }
  g_core = stream_instance();
  if (!g_core) { ihu_log(L"[internet] no StreamCore"); return; }
  on = stream_set_on(g_core, &g_callback, 100) & 0xff;
  if (!on) g_core = 0;                                                  /* somebody else has it */
  else if ((a = stream_connect(g_core, &url, 1, 0, &none)) == 1) b = stream_control(g_core, 0);
  ihu_log(L"[internet] host registered: %d %d %d (1 1 1 is good)", on, a, b);
}

static void give_host_back(void)                                        /* after every request: a registration that is kept gets lost */
{
  if (!g_core) return;
  stream_control(g_core, 1);
  stream_set_off(g_core);
  g_core = 0;
}

/* ---- 2. the permit in the Windows firewall ----------------------------------------------------------------------------- */

typedef struct { unsigned a; unsigned short b, c; BYTE d[8]; } fw_guid; /* the 32-bit layouts of fwpmtypes.h */
typedef struct { unsigned type; union { unsigned u; const void *p; } v; } fw_value;
typedef struct { fw_guid field; unsigned match; fw_value value; } fw_condition;
typedef struct { fw_guid key; const wchar_t *name, *text; unsigned flags, wait, pid; const void *sid; const wchar_t *user; BOOL kernel; } fw_session;
typedef struct { fw_guid key; const wchar_t *name, *text; unsigned flags; const void *provider; unsigned blob[2]; unsigned short weight, pad; } fw_sublayer;
typedef struct {
  fw_guid key; const wchar_t *name, *text; unsigned flags; const void *provider; unsigned blob[2];
  fw_guid layer, sublayer; fw_value weight; unsigned nconditions; fw_condition *conditions; unsigned action; fw_guid callout;
  unsigned pad, context[4]; void *reserved; unsigned pad2, id[2]; fw_value effective;
} fw_filter;
_Static_assert(sizeof(fw_condition) == 28 && sizeof(fw_session) == 48 && sizeof(fw_sublayer) == 44 && sizeof(fw_filter) == 152, "fwpmtypes.h");

static const fw_guid LAYER_CONNECT_V4 = { 0xc38d57d1, 0x05a7, 0x4c33, { 0x90, 0x4f, 0x7f, 0xbc, 0xee, 0xe6, 0x0e, 0x82 } };
static const fw_guid PROTOCOL = { 0x3971ef2b, 0x623e, 0x4f9a, { 0x8c, 0xb1, 0x6e, 0x79, 0xb8, 0x06, 0xb9, 0xa7 } };
static const fw_guid REMOTE_PORT = { 0xc35a604d, 0xd22b, 0x4e1a, { 0x91, 0xb4, 0x68, 0xf6, 0x74, 0xee, 0x67, 0x4b } };
static const fw_guid OUR_SUBLAYER = { 0x2b61c7de, 0x4e0a, 0x4d93, { 0x9c, 0x35, 0x7a, 0x18, 0xe4, 0x5d, 0x06, 0xde } };      /* CHANGE THIS in your own app */

static void open_firewall(void)
{
  static const struct { unsigned protocol, port; } RULE[] = { { 6, 443 }, { 6, 80 }, { 17, 53 } };      /* TCP for https and http; UDP for looking up a name */
  static const unsigned HIGHEST[2] = { 0xffffffffu, 0xffffffffu };
  static HANDLE engine;                                                 /* stays open: the rules go when it is closed, at the latest with the app */
  HANDLE m = LoadLibraryW(L"fwpuclnt.dll"), e = 0;
  DWORD (*engine_open)(const wchar_t *, unsigned, void *, const fw_session *, HANDLE *) = m ? GetProcAddressW(m, L"FwpmEngineOpen0") : 0;
  DWORD (*sublayer_add)(HANDLE, const fw_sublayer *, void *) = m ? GetProcAddressW(m, L"FwpmSubLayerAdd0") : 0;
  DWORD (*filter_add)(HANDLE, const fw_filter *, void *, unsigned *) = m ? GetProcAddressW(m, L"FwpmFilterAdd0") : 0;
  fw_session session = { .name = APP_NAME, .text = APP_NAME, .flags = 1 };      /* 1: dynamic */
  fw_sublayer layer = { .key = OUR_SUBLAYER, .name = APP_NAME, .text = APP_NAME, .weight = 0xffff };
  DWORD r;
  if (engine) return;
  if (!engine_open || !sublayer_add || !filter_add) { ihu_log(L"[internet] no firewall functions"); return; }
  r = engine_open(0, 10, 0, &session, &e);
  if (r) { ihu_log(L"[internet] firewall cannot be opened: %x", (unsigned)r); return; }
  r = sublayer_add(e, &layer, 0);
  ihu_log(L"[internet] firewall layer: %x (0 is good)", (unsigned)r);
  for (int i = 0; i < 3; i++) {
    unsigned id[2];
    fw_condition when[2] = { { PROTOCOL, 0, { 1, { RULE[i].protocol } } }, { REMOTE_PORT, 0, { 2, { RULE[i].port } } } };
    fw_filter f = { .name = APP_NAME, .text = APP_NAME, .layer = LAYER_CONNECT_V4, .sublayer = OUR_SUBLAYER,
                    .weight = { 4, { .p = HIGHEST } }, .nconditions = 2, .conditions = when,
                    .action = 0x1002,                                   /* permit */
                    .flags = 8 };                                       /* a hard one. Without it every call returns 0 and connect still gives 10013 */
    r = filter_add(e, &f, 0, id);
    ihu_log(L"[internet] firewall opened for port %u: %x (0 is good)", RULE[i].port, (unsigned)r);
  }
  engine = e;
}

/* ---- 3. the request, on a thread of its own ------------------------------------------------------------------------------ */

typedef struct {
  volatile int done;                     /* the thread has finished */
  int users;                             /* the thread and the screen: the last one frees the memory */
  const wchar_t *failed;                 /* 0, or the step that failed ... */
  int error;                             /* ... with this Winsock error */
  int secure;                            /* https */
  char host[128];
  int asked, n;                          /* the lengths of the two texts */
  char ask[4096];                        /* the request, header and body */
  char text[65536];                      /* the answer, header and body. What is longer is cut off */
} request;

static void leave(request *r) { if (__sync_sub_and_fetch(&r->users, 1) == 0) ihu_free(r); }

static void fail(request *r, const wchar_t *step) { r->error = WSAGetLastError(); r->failed = step; }

/* adds a text to the request, as UTF-8; 0 if there is no room for it */
static int add(request *r, const wchar_t *s)
{
  int n = WideCharToMultiByte(65001, 0, s, -1, r->ask + r->asked, (int)sizeof r->ask - r->asked, 0, 0);
  if (n > 0) r->asked += n - 1;                                         /* without the 0 at the end */
  return n > 0;
}

static void join(char *to, const char *s) { to += strlen(to); while ((*to++ = *s++)) {} }
static int begins(const wchar_t *s, const wchar_t *with) { while (*with && *s == *with) s++, with++; return !*with; }

/* 0, or what is wrong with it */
static const wchar_t *write_request(request *r, const wchar_t *method, const wchar_t *url, const wchar_t *body)
{
  wchar_t host[128], length[40];
  int n = 0;
  r->secure = begins(url, L"https://");
  if (!r->secure && !begins(url, L"http://")) return L"Failed: not a http:// or https:// address";
  for (url += r->secure ? 8 : 7; *url && *url != '/'; url++) {
    if (n == 127 || *url <= ' ' || *url > '~' || *url == ':' || *url == '@' || *url == '?' || *url == '#') return L"Failed: not a host name";      /* nor a port of its own */
    r->host[n] = (char)*url; host[n++] = *url;
  }
  host[n] = 0;
  if (!n) return L"Failed: not a host name";
  wsprintfW(length, L"Content-Length: %d\r\n", WideCharToMultiByte(65001, 0, body, -1, 0, 0, 0, 0) - 1);      /* in bytes, not letters */
  if (add(r, method) && add(r, L" ") && add(r, *url ? url : L"/") && add(r, L" HTTP/1.0\r\nHost: ") && add(r, host)
      && add(r, L"\r\nUser-Agent: InternetSample\r\nConnection: close\r\n")
      && (!*body || (add(r, L"Content-Type: application/json; charset=UTF-8\r\n") && add(r, length)))
      && add(r, L"\r\n") && add(r, body)) return 0;                      /* an empty line, then the body */
  return L"Failed: the request is too long";
}

int recv_wait(SOCKET s, char *to, int n)
{
  fd_set ready = { 1, { s } };
  struct timeval wait = { 15, 0 };
  int k = select(0, &ready, 0, 0, &wait);
  if (!k) WSASetLastError(10060);
  return k > 0 ? recv(s, to, n, 0) : -1;
}

static SOCKET connect_to(request *r)
{
  static BYTE winsock[1024];
  struct hostent *h;
  WSAStartup(0x0202, winsock);
  h = gethostbyname(r->host);            /* without a connection this can take minutes */
  if (!h) { fail(r, L"Name not found"); return ~0u; }
  for (int i = 0; h->h_addr_list[i]; i++) {                             /* every address: the first one need not work */
    int port = r->secure ? 443 : 80;
    struct sockaddr_in to = { .sin_family = 2, .sin_port = (unsigned short)(port >> 8 | port << 8) };
    SOCKET s = socket(2, 1, 6);          /* internet, stream, TCP */
    memcpy(&to.sin_addr, h->h_addr_list[i], 4);
    if (s == ~0u) { fail(r, L"No socket"); return s; }
    if (!connect(s, &to, sizeof to)) return s;
    fail(r, L"Not connected");
    ihu_log(L"[internet] address %d: error %d", i + 1, r->error);
    closesocket(s);
  }
  return ~0u;
}

static void talk(request *r)
{
  SOCKET s = connect_to(r);
  tls *t = 0;
  int k = 1;
  if (s == ~0u) return;
  r->failed = 0;
  if (r->secure) t = tls_open(s, r->host, &r->failed, &r->error);
  if (!r->failed && !(t ? tls_send(t, r->ask, r->asked) : send(s, r->ask, r->asked, 0) == r->asked)) fail(r, L"Not sent");
  while (!r->failed && k > 0 && r->n < (int)sizeof r->text - 1) {       /* HTTP/1.0: the server closes the connection at the end */
    char *to = r->text + r->n;
    int room = (int)sizeof r->text - 1 - r->n;
    k = t ? tls_recv(t, to, room) : recv_wait(s, to, room);
    if (k > 0) r->n += k;
    if (k < 0) fail(r, L"No answer");
    if (k < 0 && t) r->error = tls_error(t);
  }
  tls_close(t);
  closesocket(s);
}

static DWORD request_thread(void *arg)
{
  request *r = arg;
  open_firewall();
  talk(r);
  __atomic_store_n(&r->done, 1, __ATOMIC_RELEASE);
  leave(r);
  return 0;
}

/* ---- the steps in their order, on the main thread ----------------------------------------------------------------------- */

static enum { IDLE, REGISTERING, SENDING } g_step;
static DWORD g_since;
static request *g_request;

static int finish(const wchar_t *status)
{
  internet_status = status;
  ihu_log(L"[internet] %s", status);
  if (g_request) leave(g_request);
  g_request = 0;
  give_host_back();
  g_step = IDLE;
  return 0;
}

void internet_send(const wchar_t *method, const wchar_t *url, const wchar_t *body)
{
  static char address[160];
  const wchar_t *wrong;
  if (g_step != IDLE) return;
  internet_status = L"Sending request...";
  internet_response = L"";
  ihu_log(L"[internet] %s %s", method, url);
  g_request = ihu_alloc(sizeof *g_request);
  if (!g_request) { finish(L"Failed: no memory"); return; }
  g_request->users = 1;
  wrong = write_request(g_request, method, url, body);
  if (wrong) { finish(wrong); return; }
  address[0] = 0;
  join(address, g_request->secure ? "https://" : "http://"); join(address, g_request->host); join(address, g_request->secure ? ":443/" : ":80/");
  register_host(address);                /* if it fails, the request is tried all the same: the log then has both results */
  g_since = GetTickCount();
  g_step = REGISTERING;
}

int internet_poll(void)
{
  static wchar_t status[128], body[sizeof g_request->text];
  DWORD id;
  if (g_step == REGISTERING && (g_answered || !g_core || GetTickCount() - g_since >= 2000)) {
    HANDLE t;
    g_request->users = 2;
    t = CreateThread(0, 0, request_thread, g_request, 0, &id);
    if (!t) { g_request->users = 1; return finish(L"Failed: no thread"); }
    CloseHandle(t);
    g_since = GetTickCount();
    g_step = SENDING;
  } else if (g_step == SENDING && __atomic_load_n(&g_request->done, __ATOMIC_ACQUIRE)) {
    const char *t = g_request->text, *b = t;
    int i;
    if (g_request->failed) {
      wsprintfW(status, L"%s, error %d%s", g_request->failed, g_request->error, g_request->error == 10013 ? L" (the unit's firewall)" : L"");
      return finish(status);
    }
    for (i = 0; i < 100 && t[i] && t[i] != '\r'; i++) status[i] = (wchar_t)t[i];      /* the first line: HTTP/1.1 200 OK */
    status[i] = 0;
    while (*b && memcmp(b, "\r\n\r\n", 4)) b++;                         /* an empty line, then the body. The memory was all 0, so the text ends */
    if (*b && MultiByteToWideChar(65001 /* UTF-8 */, 0, b + 4, -1, body, sizeof body / sizeof *body)) internet_response = body;
    return finish(i ? status : L"Failed: an empty answer");
  } else if (g_step == SENDING && GetTickCount() - g_since >= 30000) {
    return finish(L"No answer within 30 seconds");                      /* the thread goes on by itself and frees its memory */
  }
  return g_step != IDLE;
}
