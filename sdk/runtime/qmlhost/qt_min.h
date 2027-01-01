/* OpenIHU SDK - the handful of Qt 5.1 classes the QML host needs, declared by
 * hand so the host builds without Qt's headers. Only calls that pass no
 * float/qreal by value are used (the IHU's Qt is softfp, see docs).
 * Object sizes are over-allocated; we never inline Qt code. by X119 / OpenIHU. */
#pragma once
typedef unsigned short ushort_t;

class QString {
public:
  ~QString();
  static QString fromWCharArray(const ushort_t *s, int size);
  void *d;
};
class QUrl {
public:
  ~QUrl();
  static QUrl fromLocalFile(const QString &file);
  void *d;
};
class QWindow {
public:
  void show();
  void showFullScreen();
  void setGeometry(int x, int y, int w, int h);
};
class QQmlEngine {
public:
  void addImportPath(const QString &dir);
};
class QQuickView /* : public QQuickWindow : public QWindow */ {
public:
  enum ResizeMode { SizeViewToRootObject, SizeRootObjectToView };
  explicit QQuickView(QWindow *parent);
  virtual ~QQuickView();                         /* placement new: call it as view->QQuickView::~QQuickView() */
  void setSource(const QUrl &url);
  void setResizeMode(ResizeMode mode);
  QQmlEngine *engine() const;
  QWindow *window() { return reinterpret_cast<QWindow *>(this); }
};
class QGuiApplication {
public:
  QGuiApplication(int &argc, char **argv, int flags);
  static int exec();
};
