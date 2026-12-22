/* hello-tile - OpenIHU SDK sample.
 * A native WinCE7 app for the Volvo SPA IHU that opens its own full-screen
 * window, draws a tile with OpenGL ES 2.0 and counts taps on it.
 * Tap the tile to change its colour, tap the X (top right) to quit.
 * by X119 / OpenIHU. */
#include <ihu/ihu.h>
#include <ihu/egl.h>
#include <ihu/gles2.h>
#include "font5x7.h"

static EGLDisplay g_dpy; static EGLSurface g_surf; static EGLContext g_ctx;
static int g_w, g_h;                 /* GL surface size (IHU: 768 x 1024 portrait) */
static int g_scrw, g_scrh;           /* GWES screen size, for touch mapping */
static GLuint g_pcol, g_ptex, g_font;
static int g_taps, g_dirty = 1;
static HWND g_wnd;

/* layout, in surface pixels */
#define TILE_X 84
#define TILE_Y 260
#define TILE_W 600
#define TILE_H 420
#define CLOSE_SZ 96

static const float TILE_COLORS[4][3] = {
  {0.10f, 0.45f, 0.80f}, {0.15f, 0.62f, 0.35f}, {0.80f, 0.35f, 0.12f}, {0.55f, 0.25f, 0.70f},
};

/* ---------- GL helpers ---------- */
static const char *VS =
  "attribute vec4 a_pos; attribute vec2 a_uv; varying vec2 v_uv;\n"
  "void main() { v_uv = a_uv; gl_Position = a_pos; }\n";
static const char *FS_COL =
  "precision mediump float; uniform vec4 u_color;\n"
  "void main() { gl_FragColor = u_color; }\n";
static const char *FS_TEX =
  "precision mediump float; uniform vec4 u_color; uniform sampler2D u_tex; varying vec2 v_uv;\n"
  "void main() { gl_FragColor = vec4(u_color.rgb, u_color.a * texture2D(u_tex, v_uv).a); }\n";

static GLuint shader(GLenum type, const char *src)
{
  GLuint s = glCreateShader(type); GLint ok = 0;
  glShaderSource(s, 1, &src, 0); glCompileShader(s);
  glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
  if (!ok) { char log[256]; wchar_t w[256]; int i; glGetShaderInfoLog(s, 255, 0, log);
    for (i = 0; log[i] && i < 255; i++) w[i] = (wchar_t)log[i]; w[i] = 0;
    ihu_log(L"[hello-tile] shader compile failed: %s", w); }
  return s;
}
static GLuint program(const char *fs)
{
  GLuint p = glCreateProgram(); GLint ok = 0;
  glAttachShader(p, shader(GL_VERTEX_SHADER, VS));
  glAttachShader(p, shader(GL_FRAGMENT_SHADER, fs));
  glBindAttribLocation(p, 0, "a_pos"); glBindAttribLocation(p, 1, "a_uv");
  glLinkProgram(p); glGetProgramiv(p, GL_LINK_STATUS, &ok);
  if (!ok) ihu_log(L"[hello-tile] program link failed");
  return p;
}

static void font_texture(void)
{
  static unsigned char pix[8 * 512];          /* 64 cells of 8x8 */
  int g, r, c;
  for (g = 0; g < FONT_N; g++)
    for (r = 0; r < 7; r++)
      for (c = 0; c < 5; c++)
        if (FONT_ROWS[g][r] & (0x10 >> c)) pix[r * 512 + g * 8 + c] = 255;
  glGenTextures(1, &g_font);
  glBindTexture(GL_TEXTURE_2D, g_font);
  glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
  glTexImage2D(GL_TEXTURE_2D, 0, GL_ALPHA, 512, 8, 0, GL_ALPHA, GL_UNSIGNED_BYTE, pix);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
}

/* vertex batch: x, y, z, w (clip space), u, v */
#define VSZ 6
static float g_v[6 * VSZ * 128]; static int g_nv;
static void quad(float x, float y, float w, float h, float u0, float v0, float u1, float v1)
{
  float *p = g_v + g_nv * VSZ;
  /* pixels (top-left origin) -> clip space, done on the CPU to keep the shader trivial */
  float x0 = x / g_w * 2.0f - 1.0f, x1 = (x + w) / g_w * 2.0f - 1.0f;
  float y0 = 1.0f - y / g_h * 2.0f, y1 = 1.0f - (y + h) / g_h * 2.0f;
  float q[6][VSZ] = { {x0, y0, 0, 1, u0, v0}, {x1, y0, 0, 1, u1, v0}, {x0, y1, 0, 1, u0, v1},
                      {x1, y0, 0, 1, u1, v0}, {x1, y1, 0, 1, u1, v1}, {x0, y1, 0, 1, u0, v1} };
  int i, j;
  if (g_nv + 6 > 6 * 128) return;
  for (i = 0; i < 6; i++) for (j = 0; j < VSZ; j++) *p++ = q[i][j];
  g_nv += 6;
}
static void flush(GLuint prog, float r, float g, float b, float a)
{
  if (!g_nv) return;
  glUseProgram(prog);
  glUniform4f(glGetUniformLocation(prog, "u_color"), r, g, b, a);
  if (prog == g_ptex) { glActiveTexture(GL_TEXTURE0); glBindTexture(GL_TEXTURE_2D, g_font);
                        glUniform1i(glGetUniformLocation(prog, "u_tex"), 0); }
  glVertexAttribPointer(0, 4, GL_FLOAT, GL_FALSE, VSZ * 4, g_v);
  glVertexAttribPointer(1, 2, GL_FLOAT, GL_FALSE, VSZ * 4, g_v + 4);
  glEnableVertexAttribArray(0); glEnableVertexAttribArray(1);
  glDrawArrays(GL_TRIANGLES, 0, g_nv);
  g_nv = 0;
}
static void rect(float x, float y, float w, float h, float r, float g, float b)
{
  quad(x, y, w, h, 0, 0, 0, 0); flush(g_pcol, r, g, b, 1.0f);
}
/* text: scale = pixels per font dot; returns width */
static int text_width(const char *s, int scale) { return (int)strlen(s) * 6 * scale; }
static void text(const char *s, float x, float y, int scale, float r, float g, float b)
{
  for (; *s; s++, x += 6 * scale) {
    char ch = (*s >= 'a' && *s <= 'z') ? (char)(*s - 32) : *s;
    int gi = 0;
    while (FONT_CHARS[gi] && FONT_CHARS[gi] != ch) gi++;
    if (!FONT_CHARS[gi] || gi == 0) continue;
    quad(x, y, 5.0f * scale, 7.0f * scale, gi * 8 / 512.0f, 0, (gi * 8 + 5) / 512.0f, 7 / 8.0f);
    if (g_nv >= 6 * 120) flush(g_ptex, r, g, b, 1.0f);
  }
  flush(g_ptex, r, g, b, 1.0f);
}
static void text_center(const char *s, float cx, float y, int scale, float r, float g, float b)
{
  text(s, cx - text_width(s, scale) / 2.0f, y, scale, r, g, b);
}
static void itoa_(int v, char *out) { char t[12]; int n = 0, i = 0; do { t[n++] = (char)('0' + v % 10); v /= 10; } while (v); while (n) out[i++] = t[--n]; out[i] = 0; }

static void render(void)
{
  const float *tc = TILE_COLORS[g_taps & 3];
  char line[32] = "TAPS: ";
  glViewport(0, 0, g_w, g_h);
  glDisable(GL_DEPTH_TEST); glDisable(GL_CULL_FACE);
  glEnable(GL_BLEND); glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
  glClearColor(0.04f, 0.05f, 0.07f, 1.0f);
  glClear(GL_COLOR_BUFFER_BIT);

  text_center("OPENIHU SDK", g_w / 2.0f, 90, 6, 0.85f, 0.88f, 0.92f);
  text_center("NATIVE APP SAMPLE", g_w / 2.0f, 160, 3, 0.55f, 0.60f, 0.68f);

  /* tile with a 1-tone border and a darker footer band */
  rect(TILE_X - 4, TILE_Y - 4, TILE_W + 8, TILE_H + 8, 0.80f, 0.82f, 0.86f);
  rect(TILE_X, TILE_Y, TILE_W, TILE_H, tc[0], tc[1], tc[2]);
  rect(TILE_X, TILE_Y + TILE_H - 90, TILE_W, 90, tc[0] * 0.6f, tc[1] * 0.6f, tc[2] * 0.6f);
  text_center("HELLO TILE", TILE_X + TILE_W / 2.0f, TILE_Y + 120, 8, 1, 1, 1);
  itoa_(g_taps, line + 6);
  text_center(line, TILE_X + TILE_W / 2.0f, TILE_Y + TILE_H - 64, 5, 1, 1, 1);

  text_center("TAP THE TILE", g_w / 2.0f, TILE_Y + TILE_H + 60, 4, 0.70f, 0.74f, 0.80f);

  /* close button */
  rect(g_w - CLOSE_SZ - 16, 16, CLOSE_SZ, CLOSE_SZ, 0.25f, 0.27f, 0.30f);
  text_center("X", g_w - CLOSE_SZ / 2.0f - 16, 16 + (CLOSE_SZ - 56) / 2.0f, 8, 1, 1, 1);

  eglSwapBuffers(g_dpy, g_surf);
  g_dirty = 0;
}

/* GWES gives screen pixels. The IHU panel is portrait 768x1024 = the GL surface.
 * The QEMU emulator shows that portrait frame scaled to fit the height of a
 * 1024x600 window, left aligned, so map back the same way when the screen is
 * landscape and the surface is portrait. */
static void to_surface(int sx, int sy, int *x, int *y)
{
  if (g_scrw > g_scrh && g_h > g_w) {
    *x = sx * g_h / g_scrh; *y = sy * g_h / g_scrh;
  } else {
    *x = sx * g_w / (g_scrw ? g_scrw : g_w); *y = sy * g_h / (g_scrh ? g_scrh : g_h);
  }
}

static LRESULT wndproc(HWND w, UINT m, WPARAM wp, LPARAM lp)
{
  switch (m) {
  case WM_LBUTTONDOWN: {
    int x, y; to_surface(GET_X_LPARAM(lp), GET_Y_LPARAM(lp), &x, &y);
    ihu_log(L"[hello-tile] tap screen(%d,%d) -> surface(%d,%d)", GET_X_LPARAM(lp), GET_Y_LPARAM(lp), x, y);
    if (x >= g_w - CLOSE_SZ - 16 && y < CLOSE_SZ + 32) { DestroyWindow(w); return 0; }
    if (x >= TILE_X && x < TILE_X + TILE_W && y >= TILE_Y && y < TILE_Y + TILE_H) { g_taps++; g_dirty = 1; }
    return 0; }
  case WM_TIMER: g_dirty = 1; return 0;     /* repaint now and then: the HMI may draw over us */
  case WM_PAINT: { PAINTSTRUCT ps; BeginPaint(w, &ps); EndPaint(w, &ps); g_dirty = 1; return 0; }
  case WM_ERASEBKGND: return 1;
  case WM_DESTROY: PostQuitMessage(0); return 0;
  }
  return DefWindowProcW(w, m, wp, lp);
}

static int gl_init(void)
{
  EGLint maj, min, n = 0;
  EGLConfig cfg;
  static const EGLint cattr[] = { EGL_RED_SIZE, 5, EGL_GREEN_SIZE, 6, EGL_BLUE_SIZE, 5,
    EGL_SURFACE_TYPE, EGL_WINDOW_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT, EGL_NONE };
  static const EGLint xattr[] = { EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE };
  g_dpy = eglGetDisplay(EGL_DEFAULT_DISPLAY);
  if (!eglInitialize(g_dpy, &maj, &min)) { ihu_log(L"[hello-tile] eglInitialize failed %x", eglGetError()); return 0; }
  ihu_log(L"[hello-tile] EGL %d.%d", maj, min);
  if (!eglChooseConfig(g_dpy, cattr, &cfg, 1, &n) || n < 1) { ihu_log(L"[hello-tile] no EGL config"); return 0; }
  eglBindAPI(EGL_OPENGL_ES_API);
  g_surf = eglCreateWindowSurface(g_dpy, cfg, (EGLNativeWindowType)g_wnd, 0);
  if (g_surf == EGL_NO_SURFACE) { ihu_log(L"[hello-tile] eglCreateWindowSurface failed %x", eglGetError()); return 0; }
  g_ctx = eglCreateContext(g_dpy, cfg, EGL_NO_CONTEXT, xattr);
  if (!eglMakeCurrent(g_dpy, g_surf, g_surf, g_ctx)) { ihu_log(L"[hello-tile] eglMakeCurrent failed %x", eglGetError()); return 0; }
  eglQuerySurface(g_dpy, g_surf, EGL_WIDTH, &g_w);
  eglQuerySurface(g_dpy, g_surf, EGL_HEIGHT, &g_h);
  if (g_w <= 0 || g_h <= 0) { g_w = 768; g_h = 1024; }
  ihu_log(L"[hello-tile] surface %dx%d", g_w, g_h);
  g_pcol = program(FS_COL); g_ptex = program(FS_TEX);
  font_texture();
  return 1;
}

int ihu_main(void)
{
  WNDCLASSW wc; MSG m;
  ihu_log(L"[hello-tile] start");
  g_scrw = GetSystemMetrics(SM_CXSCREEN); g_scrh = GetSystemMetrics(SM_CYSCREEN);
  memset(&wc, 0, sizeof wc);
  wc.lpfnWndProc = wndproc; wc.hInstance = ihu_instance; wc.lpszClassName = L"OpenIHUHelloTile";
  RegisterClassW(&wc);
  /* topmost so it sits above the HMI and receives the taps */
  g_wnd = CreateWindowExW(WS_EX_TOPMOST, wc.lpszClassName, L"hello-tile", WS_POPUP | WS_VISIBLE,
                          0, 0, g_scrw, g_scrh, 0, 0, ihu_instance, 0);
  ihu_log(L"[hello-tile] window %x screen %dx%d", (unsigned)g_wnd, g_scrw, g_scrh);
  SetWindowPos(g_wnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW);
  SetForegroundWindow(g_wnd);
  SetCursor(0);
  if (!gl_init()) return 1;
  SetTimer(g_wnd, 1, 3000, 0);
  for (;;) {
    while (PeekMessageW(&m, 0, 0, 0, PM_REMOVE)) {
      if (m.message == WM_QUIT) goto done;
      TranslateMessage(&m); DispatchMessageW(&m);
    }
    if (g_dirty) render();
    else Sleep(30);
  }
done:
  ihu_log(L"[hello-tile] exit after %d taps", g_taps);
  eglMakeCurrent(g_dpy, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
  eglDestroyContext(g_dpy, g_ctx); eglDestroySurface(g_dpy, g_surf); eglTerminate(g_dpy);
  return 0;
}
