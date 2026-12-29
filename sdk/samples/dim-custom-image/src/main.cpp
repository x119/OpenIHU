/* main.cpp - the app's view program, started by QtArbiter when the tile is opened.
 *
 * Opens its log, registers with the unit (args.h), shows qml\main.qml with the unit's own Qt 5.1, answers the HMI
 * (shell.cpp). Keep the order of the steps: it is known to run on a car (IHU 3.2). */
#include "view.h"
#include "args.h"

void operator delete(void *) noexcept {}                 /* nothing here is ever freed */
void operator delete(void *, unsigned int) noexcept {}

wchar_t g_base[260];

static QString qs(const wchar_t *s) { return QString::fromWCharArray((const ushort_t *)s, (int)ihu_wcslen(s)); }

/* Qt's messages, QML errors among them: without this a QML error is just a black tile */
static void on_qt_message(QtMsgType type, const QMessageLogContext &, const QString &text)
{
  ihu_log(L"[qt %d] %s", (int)type, (const wchar_t *)text.utf16());
}

/* ---- small things the C files need ---- */

wchar_t g_data[300], g_pictures[300];

HANDLE dll_load(const wchar_t *name)
{
  HANDLE h = LoadLibraryW(name);
  if (!h) ihu_log(L"[dll] %s cannot be loaded, error %u", name, GetLastError());
  return h;
}

void *dll_function(HANDLE dll, const char *name)
{
  wchar_t w[220];
  int i = 0;
  if (!dll) return 0;
  for (; name[i] && i < 219; i++) w[i] = (wchar_t)name[i];
  w[i] = 0;
  void *p = GetProcAddressW(dll, w);
  if (!p) ihu_log(L"[dll] there is no %s", w);
  return p;
}

int keep(const wchar_t *path, const void *what, DWORD n)
{
  DWORD put = 0;
  HANDLE h = CreateFileW(path, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL | 0x80000000u, 0);      /* FILE_FLAG_WRITE_THROUGH */
  if (h == INVALID_HANDLE_VALUE) return 0;
  int ok = WriteFile(h, what, n, &put, 0) && put == n;
  ok = FlushFileBuffers(h) && ok;
  CloseHandle(h);
  return ok;
}

/* ---- what the unit's Qt does for us ---- */

int picture_load(const wchar_t *path, u32 *to, int w, int h)
{
  QImage p(qs(path), 0);
  if (p.isNull() || p.width() != w || p.height() != h || p.bytesPerLine() != w * 4) { ihu_log(L"[picture] %s cannot be used: %d x %d, %d bytes in a row", path, p.width(), p.height(), p.bytesPerLine()); return 0; }
  const u32 *from = reinterpret_cast<const u32 *>(p.constBits());
  for (int i = 0; i < w * h; i++) to[i] = from[i] | 0xFF000000u;
  return 1;
}

int unpack(const u8 *from, int n, u8 *to, int cap)
{
  QByteArray b = qUncompress(from, n);
  const QByteArrayData *d = static_cast<const QByteArrayData *>(b.d);
  if (!d || d->size <= 0 || d->size > cap) return 0;
  memcpy(to, reinterpret_cast<const char *>(d) + d->offset, (size_t)d->size);
  return d->size;
}

/* ---- a crash: first the car's own map goes back onto the driver display, then a line in the log ---- */

static LONG on_crash(void **info)
{
  static volatile int count;
  if (!info || !info[0] || !info[1]) return 0;
  const DWORD *r = (const DWORD *)info[0], *c = (const DWORD *)info[1];      /* EXCEPTION_RECORD; CONTEXT: flags, r0 to r12, sp, lr, pc */
  if (r[1] & 0x66u || (r[0] != 0x80000002u && (r[0] & 0xF0000000u) != 0xC0000000u) || r[0] == 0xC0000027u || r[0] == 0xC0000029u) return 0;      /* unwinding, or no crash */
  if (__sync_fetch_and_add(&count, 1) > 3) return 0;
  display_crash();
  ihu_log(L"[crash] code %x at %x, lr %x, address %x, ihu_main is at %x", r[0], r[3], c[15], r[4] > 1 ? r[6] : 0, (unsigned)(size_t)ihu_main);
  return 0;                                              /* EXCEPTION_CONTINUE_SEARCH */
}

extern "C" int ihu_main(void)
{
  static prog_args args;                                   /* static: Qt keeps a reference to argc */
  static wchar_t dir[260], path[320], qdir[300];
  int n = (int)GetModuleFileNameW(0, dir, 260);
  while (n > 0 && dir[n - 1] != L'\\') n--;
  dir[n] = 0;                                              /* "\HDD3\Qt\0x000000DD\app\" */
  int b = n - 1;                                           /* the folder above it, cut off by hand: CE knows no ".." */
  while (b > 0 && dir[b - 1] != L'\\') b--;
  for (int i = 0; i < b; i++) g_base[i] = dir[i];
  wsprintfW(path, L"%sdata", g_base);                      /* the only folder to write to: app\ is replaced by an update */
  CreateDirectoryW(path, 0);
  wsprintfW(g_data, L"%sdata\\", g_base);
  wsprintfW(g_pictures, L"%sqml\\pictures\\", dir);
  wsprintfW(path, L"%sview.log", g_data);
  wsprintfW(qdir, L"%sview.1.log", g_data);                /* the run before: if that one crashed, this is where it says so */
  DeleteFileW(qdir);
  MoveFileW(path, qdir);
  ihu_log_to_file(path);
  {
    HANDLE core = LoadLibraryW(L"coredll.dll");
    void *(*handler)(DWORD, void *) = core ? (void *(*)(DWORD, void *))GetProcAddressW(core, L"AddVectoredExceptionHandler") : 0;
    if (handler) handler(0, (void *)on_crash);
  }
  args_get(&args);
  ihu_log(L"[view] " APP_NAME L" " APP_VERSION L" starting in %s with %d arguments: %s", dir, args.argc - 1, ihu_cmdline ? ihu_cmdline : L"(none)");
  /* Qt objects live for the whole process: their real sizes are not known, so generously allocated, never freed */
  qInstallMessageHandler(on_qt_message);
  new (ihu_alloc(1024)) QGuiApplication(args.argc, args.argv, 0x050100);
  QQuickView *view = new (ihu_alloc(1024)) QQuickView(0);
  ihu_log(L"[view] Qt is up");
  view->setResizeMode(QQuickView::SizeRootObjectToView);
  {                                                        /* the whole screen, see-through, as the unit composes apps */
    QSurfaceFormat f = view->window()->requestedFormat();
    f.setSamples(8);
    view->window()->setFormat(f);
    view->window()->resize(768, 1024);
    view->quickWindow()->setColor(QColor(Qt::transparent));
    view->quickWindow()->setClearBeforeRendering(true);
  }

  Shell *shell = shell_start(view);
  wsprintfW(qdir, L"%sqml", dir);
  wsprintfW(path, L"%s\\main.qml", qdir);
  view->setSource(QUrl::fromLocalFile(qs(path)));
  if (!view->rootObject()) {                               /* one name that this Qt does not know is enough for that */
    ihu_log(L"[view] main.qml cannot be loaded (see above): Rescue.qml instead");
    wsprintfW(path, L"%s\\Rescue.qml", qdir);
    view->setSource(QUrl::fromLocalFile(qs(path)));
  }
  show_start();
  shell_qml_loaded(shell);
  ihu_log(L"[view] entering the event loop");
  int rc = QGuiApplication::exec();
  ihu_log(L"[view] exit %d", rc);
  return rc;
}
