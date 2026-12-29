/* show.c - shows what is chosen on the screen: a picture until it is taken off, the video once */
#include "sample.h"

volatile int show_now, show_drives;
static volatile int asked;

void show_ask(int what) { if (what == asked || show_drives) what = 0; if (what) display_note = 0; asked = what; }      /* tapped again: off */

/* ---- whether the car drives. The third entry of the listener tells the speed level and whether the driver's use of the screen is restricted.
 * The car speaks only when it changes, so it counts as standing until it says otherwise, within moments of moving off ---- */
static void hu_other(void *self, int a, int b) { (void)self; (void)a; (void)b; }
static void hu_speed(void *self, int level, int restricted)
{
  (void)self; (void)level;
  show_drives = (restricted & 0xFF) != 0;
  if (show_drives) asked = 0;
}
#define FOUR (void *)hu_other, (void *)hu_other, (void *)hu_other, (void *)hu_other
static void *const hu_calls[20] = { (void *)hu_other, (void *)hu_other, (void *)hu_speed, (void *)hu_other, FOUR, FOUR, FOUR, FOUR };
static const void *const hu_listener[1] = { hu_calls };
static void listen_to_car(void)
{
  HANDLE q = dll_load(L"QtVictoriaIF.dll");
  void *(*info)(void) = dll_function(q, "?GetInstance@QVICIFHUInfo@@SAPAV1@XZ");
  unsigned char (*listen)(void *, const void *) = dll_function(q, "?AddEventCallback@QVICIFHUInfo@@QAA_NPBVAbstractQVICIFHUInfoCallBack@@@Z");
  void *hu = info ? info() : 0;
  LOG("[car] the car's speed messages are heard: %d", hu && listen ? listen(hu, hu_listener) & 0xFF : 0);
}

/* ---- the video: tools/make-video.py says what the file looks like ---- */
enum { VW = W / 2, VH = H / 2, ROW = VW / 4, MOST = 262144 };
static u8 points[VH][ROW], packed[MOST];               /* the present picture, 2 bits for each point; a block as it is in the file */
static u8 line[VH][W];                                 /* its rows at twice the width */
static u32 grey[256];

static int point(int r, int x) { return (points[r][x / 4] >> x % 4 * 2 & 3) * 85; }

static void widen(int r)
{
  int v = point(r, 0);
  for (int x = 0; x < VW; x++) {
    int next = x + 1 < VW ? point(r, x + 1) : v;
    line[r][2 * x] = (u8)v; line[r][2 * x + 1] = (u8)((v + next) / 2);
    v = next;
  }
}

static void frame(const u8 *change)                    /* what has changed goes onto the sheet, twice as high, the rows between are the middle of two */
{
  static u8 is_new[VH + 1];
  for (int r = 0; r < VH; r++) {
    is_new[r] = 0;
    for (int i = 0; i < ROW; i++) if (change[r * ROW + i]) { points[r][i] ^= change[r * ROW + i]; is_new[r] = 1; }
    if (is_new[r]) widen(r);
  }
  for (int r = 0; r < VH; r++) {
    const u8 *a = line[r], *b = line[r + 1 < VH ? r + 1 : r];
    u32 *to = display_sheet + 2 * r * W;
    if (is_new[r]) { for (int x = 0; x < W; x++) to[x] = grey[a[x]]; display_changed(2 * r, 1); }
    if (is_new[r] || is_new[r + 1]) { for (int x = 0; x < W; x++) to[W + x] = grey[(a[x] + b[x]) / 2]; display_changed(2 * r + 1, 1); }
  }
}

static int read_all(HANDLE h, void *to, u32 n) { DWORD got = 0; return ReadFile(h, to, n, &got, 0) && got == n; }

static void video(const wchar_t *path, int what)
{
  struct { char is[4]; unsigned short w, h, fps, block; u32 many; } head;
  u32 n = 0, i = 0, shown = 0, bytes = VH * ROW;
  u8 *block = 0;
  HANDLE f = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
  if (f == INVALID_HANDLE_VALUE || !read_all(f, &head, sizeof head) || memcmp(head.is, "DIMV", 4) || head.w != VW || head.h != VH || !head.fps || !head.block || !(block = ihu_alloc(head.block * bytes))) {
    LOG("[video] %s cannot be played", path);
    display_note = L"The video cannot be read.";
    if (f != INVALID_HANDLE_VALUE) CloseHandle(f);
    return;
  }
  for (int k = 0; k < 256; k++) grey[k] = 0xFF000000u | (u32)k * 0x010101u;
  memset(points, 0, sizeof points); memset(line, 0, sizeof line);
  for (int k = 0; k < W * H; k++) display_sheet[k] = 0xFF000000u;
  display_changed(0, H);
  u32 t0 = GetTickCount();
  for (; i < head.many && asked == what; i++) {
    u32 in = i % head.block, left = head.many - i;
    if (!in && (!read_all(f, &n, 4) || n > MOST || !read_all(f, packed, n) || unpack(packed, (int)n, block, (int)(head.block * bytes)) != (int)((left < head.block ? left : head.block) * bytes))) {
      LOG("[video] picture %u cannot be read", i);
      display_note = L"The video cannot be read.";
      break;
    }
    frame(block + in * bytes);
    int early = (int)(t0 + i * 1000u / head.fps - GetTickCount());
    if (early < -50 && i % 8) continue;                /* late: this one is not shown, but what it changes counts */
    if (early > 0) Sleep((DWORD)early);
    if (!display_put()) break;
    shown++;
  }
  LOG("[video] %u of %u pictures in %u ms, %u shown", i, head.many, GetTickCount() - t0, shown);
  ihu_free(block);
  CloseHandle(f);
}

static DWORD show_thread(void *unused)
{
  static const wchar_t *const FILE_OF[5] = { L"", L"grid.png", L"colours.png", L"white.png", L"apple.vid" };
  static wchar_t path[320];
  (void)unused;
  Sleep(500);
  display_repair();
  listen_to_car();
  for (;; Sleep(50)) {
    int what = asked;
    if (!what) { if (show_now) { display_close(); show_now = 0; } continue; }
    wsprintfW(path, L"%s%s", g_pictures, FILE_OF[what]);
    LOG("[show] %s", FILE_OF[what]);
    show_now = what;
    if (what == 4) video(path, what);
    else if (!picture_load(path, display_sheet, W, H)) display_note = L"The picture cannot be read.";
    else for (display_changed(0, H); asked == what && display_put(); ) Sleep(100);      /* again and again: the car may have taken its display back */
    __sync_val_compare_and_swap(&asked, what, 0);      /* it is over, or did not work */
  }
}

void show_start(void)
{
  DWORD id;
  HANDLE h = CreateThread(0, 0x40000, show_thread, 0, 0x10000 /* STACK_SIZE_PARAM_IS_A_RESERVATION */, &id);
  if (h) CloseHandle(h); else LOG("[show] the thread cannot be started, error %u", GetLastError());
}
