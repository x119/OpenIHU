/* display.c - shows a picture on the driver display.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 * This file is not under the project's MIT licence. It is a shortened and changed version (2026-12) of src/plane.c of Android Auto+
 * (https://github.com/aaayd/SensusAndroidAutoPlus), most of which was written by Andrey Yastrebov, with parts by Salru13, KxP and aaayd.
 *
 * The unit's navigation draws its map on plane 2 of the display unit, 640x480, whose two buffers stand in two registers. Both are pointed at
 * memory of ours, and put back at the end. It is only done if the registers hold exactly what the car's own library says; else hands off.
 * An earlier version of this app has done it in a car (IHU 3.2). What an IHU 3.0 has instead was read from its firmware, see UNITS.
 *
 * The registers stay as they are when a program dies. So the file display.own says what was the car's for as long as something is shown: the
 * crash handler puts it back at once, and if that did not happen either, the next start does. */
#include "sample.h"

enum { BYTES = W * H * 4, REST = 60, FLIP = 20 };       /* a picture of the display takes 17 ms */
enum { READ = (int)0x8000000Cu, WRITE = (int)0x80000008u, VERSION = 0x12090003 };
enum { PLACE = 0xF0, MAP = 0x20 };                      /* in `order`: where the car's map has its place, and that it is there */

/* The registers have numbers of the driver's own, and each unit's driver counts them differently: on an IHU 3.0, 0x1B6 is another register of
 * plane 2. So its version decides, and one that is not listed is left alone. */
static const struct unit {
  const wchar_t *name, *version;
  u32 first, second, order;                            /* plane 2's two addresses, and which planes the second output shows */
} UNITS[] = {                                          /* in the chip's manual: P2DSA0R, P2DSA1R, DS2PR */
  { L"IHU 3.2", L"11.103", 0x1B6, 0x1B7, 0x27D },
  { L"IHU 3.0", L"11.37",  0x1B4, 0x1B5, 0x274 },
};
enum { NOTE = 0x44504F32 };
#define GUARD 0x5AFE0B1Du

typedef struct { u32 body[256], guard[4]; } object;    /* the largest object is known to have 0xD4 bytes */
typedef struct { void *base, *first; u32 first_protect, size, state, protect, type; } region;     /* MEMORY_BASIC_INFORMATION */
typedef struct { int w, h, zero; u32 shown, back, more; } surface;

static struct {
  void (*make)(void *); void (*end)(void *);
  int (*open)(void *, int, int);
  void (*show)(void *, int);
  int (*width)(void *); int (*height)(void *);
  u32 (*front)(void *);
  u32 (*back)(void *);
  void *(*reserve)(int, int, surface *); int (*release)(void *);
  void (*info)(int, unsigned, surface *);
  void (*view_make)(void *); void (*view_end)(void *);
  int (*view)(void *, u32, u32, u32 *); int (*view_close)(void *);
  DWORD (*query)(const void *, region *, DWORD);
  void *(*copy)(void *, const void *, size_t);         /* the unit's own memcpy: ours goes byte by byte, too slow for the display's memory */
} f;

static HANDLE driver;
static const struct unit *unit;                        /* set before `driver` is */
static struct { u32 what, ours[2], cars[2]; } own;    /* what display.own holds */
static volatile int on;                                /* the display may be reading our memory */
static volatile int stopped;                           /* the program has crashed: nothing of ours goes on the display any more */

/* ---- the driver ---- */
static int driver_open(void)
{
  static int tried;
  DWORD got = 0;
  if (driver || tried) return driver != 0;
  tried = 1;
  HANDLE h = CreateFileW(L"DTD1:", GENERIC_READ | GENERIC_WRITE, 0, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
  if (h == INVALID_HANDLE_VALUE) { LOG("[display] the driver cannot be opened, error %u", GetLastError()); return 0; }
  for (unsigned i = 0; i < sizeof UNITS / sizeof *UNITS; i++) {         /* it does not tell its version, only whether this is it */
    const struct unit *u = &UNITS[i];
    if (!DeviceIoControl(h, (DWORD)VERSION, (void *)u->version, (DWORD)(ihu_wcslen(u->version) + 1) * 2, 0, 0, &got, 0)) continue;
    LOG("[display] the driver is version %s, as on an %s", u->version, u->name);
    unit = u;
    driver = h;
    return 1;
  }
  LOG("[display] the driver is of a version that is not known, error %u: its registers are left alone", GetLastError());
  CloseHandle(h);
  return 0;
}

static int read_one(u32 number, u32 *value) { DWORD got = 0; return driver && DeviceIoControl(driver, (DWORD)READ, &number, 4, value, 4, &got, 0) && got == 4; }

static int write_both(u32 first, u32 second)           /* in one call, with the driver's own lock around the two */
{
  u32 a[7] = { 2, unit->first, first, 0xFFFFFFFFu, unit->second, second, 0xFFFFFFFFu }, none[4];
  DWORD got = 0;
  return DeviceIoControl(driver, (DWORD)WRITE, a, sizeof a, none, sizeof none, &got, 0) != 0;
}

/* ---- the unit's library ---- */
static int look_up(void)
{
  static int done;
  if (done) return done > 0;
  done = -1;
  HANDLE g = dll_load(L"GraphicsLib.dll"), core = dll_load(L"coredll.dll");
  if (!g || !core) return 0;
  f.make = dll_function(g, "??0NPrimarySurface@@QAA@XZ");
  f.end = dll_function(g, "??1NPrimarySurface@@UAA@XZ");
  f.open = dll_function(g, "?Open@NPrimarySurface@@QAAHHH@Z");
  f.show = dll_function(g, "?Show@NPrimarySurface@@QAAXH@Z");
  f.width = dll_function(g, "?GetWidth@NSurface@@QAAHXZ");
  f.height = dll_function(g, "?GetHeight@NSurface@@QAAHXZ");
  f.front = dll_function(g, "?GetCurrentDisplayingAddress@NSurface@@QAAKXZ");
  f.back = dll_function(g, "?GetCurrent3DRenderAddress@NSurface@@QAAKXZ");
  f.reserve = dll_function(g, "NGFX_CreatePixmapSurface");
  f.release = dll_function(g, "NGFX_DeletePixmapSurface");
  f.info = dll_function(g, "NGFX_GetSurfaceInfo");
  f.view_make = dll_function(g, "??0NUGMAccess@@QAA@XZ");
  f.view_end = dll_function(g, "??1NUGMAccess@@UAA@XZ");
  f.view = dll_function(g, "?Open@NUGMAccess@@QAAHKKPAK@Z");
  f.view_close = dll_function(g, "?Close@NUGMAccess@@QAAHXZ");
  f.query = dll_function(core, "VirtualQuery");
  f.copy = dll_function(core, "memcpy");
  if (!f.make || !f.end || !f.open || !f.show || !f.width || !f.height || !f.front || !f.back || !f.reserve || !f.release || !f.info
      || !f.view_make || !f.view_end || !f.view || !f.view_close || !f.query || !f.copy) return 0;
  done = 1;
  return 1;
}

static void fresh(object *o) { memset(o, 0, sizeof *o); for (int i = 0; i < 4; i++) o->guard[i] = GUARD; }
static int whole(const object *o) { for (int i = 0; i < 4; i++) if (o->guard[i] != GUARD) return 0; return 1; }
static int apart(u32 a, u32 b) { return a && b && !((a | b) & 15) && a <= 0xFFFFFFFFu - BYTES && b <= 0xFFFFFFFFu - BYTES && (a < b ? b - a : a - b) >= BYTES; }

/* the addresses that the car's own programs draw to, in the order of the two registers. show: the plane is put on the display, if it is hidden */
static int cars_own(u32 *a, int show)
{
  static object s __attribute__((aligned(64)));
  fresh(&s);
  f.make(s.body);
  int ok = f.open(s.body, 1, 0) == 1 && whole(&s) && s.body[2] == 2 && f.width(s.body) == W && f.height(s.body) == H;       /* word 2: the number of its plane */
  if (ok) {
    u32 shown = f.front(s.body);
    a[0] = s.body[8]; a[1] = s.body[9];
    ok = apart(a[0], a[1]) && (shown == a[0] || shown == a[1]);
  } else LOG("[display] the car's map surface is not as it is known: plane %u", s.body[2]);
  if (ok && show) f.show(s.body, -1);                  /* at once, without a flip */
  f.end(s.body);
  return ok;
}
static int is_ours(u32 a) { return a && (a == own.ours[0] || a == own.ours[1]); }

static int writable(const u8 *p)            /* all of a buffer is there, and may be written */
{
  region m;
  memset(&m, 0, sizeof m);
  if (!p || ((u32)p & 3) || !f.query(p, &m, sizeof m)) return 0;
  if (m.state != 0x1000 || (m.protect & 0x101) || !(m.protect & 0x44)) return 0;     /* committed; not closed, no guard; read and write */
  u32 at = (u32)(p - (const u8 *)m.base);
  return at < m.size && BYTES <= m.size - at;
}

/* ---- putting back ---- */
static void own_path(wchar_t *w) { wsprintfW(w, L"%sdisplay.own", g_data); }

/* 1: the registers hold what is the car's. Another program's addresses are not touched */
static int put_back(void)
{
  u32 a = 0, b = 0;
  if (read_one(unit->first, &a) && read_one(unit->second, &b) && !is_ours(a) && !is_ours(b)) return 1;
  return write_both(own.cars[0], own.cars[1]);
}

void display_crash(void)
{
  stopped = 1;
  __sync_synchronize();
  if (on && driver) put_back();                        /* `on` stays: if the program lives on, display_close does the rest */
}

void display_repair(void)
{
  static wchar_t w[320], tries[320];
  DWORD n = 0;
  u32 now[2];
  own_path(w);
  if (!ihu_file_exists(w)) return;
  wsprintfW(tries, L"%sdisplay.fix", g_data);          /* a repair that ends the program must not do so at every start */
  u8 *t = ihu_file_exists(tries) ? ihu_read_file(tries, &n) : 0, count = t && n ? t[0] : 0;
  ihu_free(t);
  if (count >= 2) {
    LOG("[display] putting the car's map back has ended the program twice: it is left alone. A restart of the unit does it");
    DeleteFileW(w); DeleteFileW(tries);
    return;
  }
  count++;
  keep(tries, &count, 1);
  void *was = ihu_read_file(w, &n);
  int done = !was || n != sizeof own;                  /* shorter: the run ended before anything was changed */
  if (!done) {
    memcpy(&own, was, sizeof own);
    done = own.what != NOTE;
    if (!done && look_up() && driver_open() && cars_own(now, 0)) { own.cars[0] = now[0]; own.cars[1] = now[1]; done = put_back(); }
    LOG("[display] the last run ended with its picture on the driver display: the car's own map is put back: %s", done ? L"done" : L"NOT done, again at the next start");
  }
  ihu_free(was);
  if (done) DeleteFileW(w);
  DeleteFileW(tries);
  memset(&own, 0, sizeof own);
}

/* ---- showing ---- */
u32 display_sheet[W * H] __attribute__((aligned(64))); /* drawn here first: the display's memory is slow to write in small pieces */
const wchar_t *volatile display_note;
static object window[2] __attribute__((aligned(64)));
static int view_built[2], view_open[2], uncovered, ready, next, taken;
static void *piece[2];
static u8 *mem[2];
static u8 dirty[2][H];                                 /* the rows that this buffer does not have yet */
static u32 last_at;

void display_changed(int row, int rows) { for (; rows--; row++) dirty[0][row] = dirty[1][row] = 1; }

void display_close(void)                               /* the car's values first, our memory after that */
{
  static wchar_t w[320];
  if (on) {
    surface s;
    memset(&s, 0, sizeof s);
    if (uncovered) f.info(0, 1, &s);                   /* the navigation had nothing to show: no old map of its own comes back */
    if (s.w == W && s.h == H && s.shown != (u32)mem[0] && s.shown != (u32)mem[1] && s.back != (u32)mem[0] && s.back != (u32)mem[1] && writable((u8 *)s.shown) && writable((u8 *)s.back)) {
      memset((void *)s.shown, 0, BYTES);
      memset((void *)s.back, 0, BYTES);
    }
    int ok = 0;
    for (int i = 0; i < 5 && !ok; i++) { ok = put_back(); if (!ok) Sleep(50); }
    LOG("[display] the car's own map is back: %s", ok ? L"yes" : L"NO, the driver refuses it. The next start of the app tries again");
    if (!ok) { ready = 0; return; }                    /* all stays, our memory too */
    Sleep(REST);                                       /* the display still reads the old one until its next picture */
    on = 0;
  }
  own_path(w);
  DeleteFileW(w);
  for (int i = 1; i >= 0; i--) {
    if (view_open[i]) f.view_close(window[i].body);
    if (view_built[i]) f.view_end(window[i].body);
    if (piece[i]) f.release(piece[i]);
    view_open[i] = view_built[i] = 0; piece[i] = 0; mem[i] = 0;
  }
  uncovered = ready = 0;
}

static int give_up(const wchar_t *tell, const wchar_t *why, u32 a, u32 b)
{
  LOG("[display] %s (%x, %x)", why, a, b);
  display_close();
  display_note = tell;
  return 0;
}
static const wchar_t FAILED[] = L"That did not work. The log says why.";

static int kind(void)                                  /* of the driver display: 1 the 8-inch one, which shows no map, 2 the 12.3-inch one, 0 not known */
{
  static u32 room[64] __attribute__((aligned(8)));     /* the unit's object has 108 bytes */
  HANDLE as = dll_load(L"AppSettingLib.dll");
  void *(*make)(void *) = dll_function(as, "??0APS_SystemSetting@@QAA@XZ");
  int (*get)(void *) = dll_function(as, "?GetCombinedInstrument@APS_SharedMemoryCarConfigGetter@@QAAEXZ");
  void (*drop)(void *) = dll_function(as, "??1APS_SystemSetting@@UAA@XZ");
  if (!make || !get || !drop) return 0;
  make(room);
  int k = get(room) & 0xFF;
  drop(room);
  return k;
}

static int open_it(void)
{
  static wchar_t path[320];
  u32 a = 0, b = 0;
  if (on || stopped) return give_up(L"Restart the unit first: the last picture could not be taken off.", L"not opened", 0, 0);
  if (kind() == 1) return give_up(L"Only the 12.3-inch driver display shows a map.", L"the 8-inch display", 0, 0);
  if (!look_up() || !driver_open()) return give_up(FAILED, L"the unit's library or driver is not as it is known", 0, 0);
  memset(&own, 0, sizeof own);
  own.what = NOTE;
  if (!cars_own(own.cars, 0)) return give_up(FAILED, L"that is not the driver display's plane as it is known", 0, 0);
  if (!read_one(unit->first, &a) || !read_one(unit->second, &b)) return give_up(FAILED, L"the driver does not answer", 0, 0);
  if (a != own.cars[0] || b != own.cars[1]) return give_up(L"Another app has the driver display. Close Android Auto first.", L"the display reads other addresses than the car's", a, b);
  for (int i = 0; i < 2; i++) {
    surface s;
    u32 at = 0;
    memset(&s, 0, sizeof s);
    piece[i] = f.reserve(W, H, &s);
    if (!piece[i]) return give_up(FAILED, L"no video memory for a buffer", (u32)i, 0);
    own.ours[i] = f.back(piece[i]);
    fresh(&window[i]);
    f.view_make(window[i].body); view_built[i] = 1;
    view_open[i] = f.view(window[i].body, own.ours[i], BYTES, &at) == 1;
    if (!whole(&window[i])) return give_up(FAILED, L"the memory object is larger than expected", (u32)i, 0);
    if (!view_open[i] || !writable((u8 *)at)) return give_up(FAILED, L"a buffer is not all there", own.ours[i], at);
    mem[i] = (u8 *)at;
  }
  if (!apart(own.ours[0], own.ours[1]) || !apart(own.ours[0], a) || !apart(own.ours[0], b) || !apart(own.ours[1], a) || !apart(own.ours[1], b)) return give_up(FAILED, L"our memory is not our own", own.ours[0], own.ours[1]);
  own_path(path);
  if (!keep(path, &own, sizeof own)) return give_up(FAILED, L"no note of it can be kept on the disk", 0, 0);
  LOG("[display] the car's buffers are %x and %x, ours %x and %x", a, b, own.ours[0], own.ours[1]);
  memset(dirty, 1, sizeof dirty);
  next = taken = 0; last_at = GetTickCount() - FLIP; ready = 1;
  return 1;
}

int display_put(void)
{
  u32 a = 0, b = 0, order = 0;
  if (stopped) return give_up(FAILED, L"something in the program has crashed", 0, 0);
  if (!ready && !open_it()) return 0;
  u32 since = GetTickCount() - last_at;
  if (since < FLIP) Sleep(FLIP - since);               /* the other buffer may be on the display still */
  int rows = 0;
  for (int r = 0; r < H; r++) if (dirty[next][r]) { f.copy(mem[next] + r * W * 4, display_sheet + r * W, W * 4); dirty[next][r] = 0; rows++; }
  if (!read_one(unit->first, &a) || !read_one(unit->second, &b)) return give_up(FAILED, L"the driver does not answer", 0, 0);
  if (on && is_ours(a) && is_ours(b) && !rows) return 1;          /* it shows it already */
  if (on && !(is_ours(a) && is_ours(b))) {             /* the unit has set up its display anew, or another program does what we do */
    u32 c[2] = { 0, 0 };
    if (++taken > 3 || !cars_own(c, 0) || a != c[0] || b != c[1]) return give_up(L"The car took the driver display back. Try again.", L"the display was taken back", a, b);
    own.cars[0] = c[0]; own.cars[1] = c[1];
    LOG("[display] the car has set its own addresses again, %x and %x: ours once more", a, b);
  }
  __sync_synchronize();
  if (stopped) return give_up(FAILED, L"something in the program has crashed", 0, 0);
  int first = !on;
  on = 1;                                              /* before the call: a crash inside it is put right as well */
  if (!write_both(own.ours[next], own.ours[next])) return give_up(FAILED, L"the display does not take our address", own.ours[next], 0);
  if (stopped) put_back();
  last_at = GetTickCount();
  next ^= 1;
  if (!read_one(unit->order, &order)) return give_up(FAILED, L"the driver does not answer", 0, 0);
  if ((order & PLACE) != MAP) {                        /* the navigation hides the plane when it has nothing to draw. Only now: our picture is on it */
    u32 c[2];
    if (order & PLACE) return give_up(FAILED, L"another plane has the map's place", order, 0);
    uncovered = 1;
    if (!cars_own(c, 1)) return give_up(FAILED, L"the plane cannot be shown", order, 0);
  }
  if (first) LOG("[display] ours is on the driver display, the order of the planes was %x", order);
  return 1;
}
