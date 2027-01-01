/* oihu-qmlhost - OpenIHU QML app host.
 * The "view process" of an OpenIHU Qt app package: it starts Qt 5.1 (the IHU's
 * own Qt5Gui/Qt5Quick from \SD2\APL) and shows qml\main.qml from the folder the
 * exe was started from. App developers write only QML/JS; this exe is the same
 * for every app (rename it per app, ViewProcessName in ManifestFile.ini).
 * by X119 / OpenIHU. */
#include <ihu/ihu.h>
#include "qt_min.h"

inline void *operator new(unsigned int, void *p) { return p; }

static QString qs(const wchar_t *s) { return QString::fromWCharArray((const ushort_t *)s, (int)ihu_wcslen(s)); }

extern "C" int ihu_main(void)
{
  static char arg0[] = "oihu-qmlhost";
  static char *argv[] = { arg0, 0 };
  static int argc = 1;
  wchar_t dir[260], path[300];
  int n = (int)GetModuleFileNameW(0, dir, 260);
  while (n > 0 && dir[n - 1] != L'\\') n--;
  dir[n] = 0;                                    /* "\...\pkgdir\" */
  wsprintfW(path, L"%sqml\\main.qml", dir);
  ihu_log(L"[qmlhost] start, qml %s", path);
  if (!ihu_file_exists(path)) { ihu_log(L"[qmlhost] main.qml not found"); return 2; }

  /* Qt objects live for the whole process; allocate generously, never free
   * (the view is destroyed at the end, but its memory is left to the process) */
  new (ihu_alloc(1024)) QGuiApplication(argc, argv, 0x050100);
  ihu_log(L"[qmlhost] QGuiApplication up");
  QQuickView *view = new (ihu_alloc(1024)) QQuickView(0);
  wchar_t qdir[300]; wsprintfW(qdir, L"%sqml", dir);
  view->engine()->addImportPath(qs(qdir));       /* app-local QML modules */
  view->setResizeMode(QQuickView::SizeRootObjectToView);
  view->setSource(QUrl::fromLocalFile(qs(path)));
  view->window()->setGeometry(0, 0, 768, 1024);
  view->window()->show();
  ihu_log(L"[qmlhost] view shown, entering event loop");
  int rc = QGuiApplication::exec();
  /* The IHU has a limited number of window slots, and one that is not given back
   * seems to stay taken until the unit restarts. See docs/qt-apps.md. */
  view->QQuickView::~QQuickView();
  ihu_log(L"[qmlhost] exit %d", rc);
  return rc;
}
