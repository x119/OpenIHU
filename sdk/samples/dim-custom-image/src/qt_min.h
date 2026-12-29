/* qt_min.h - the few Qt 5.1 classes the app uses, declared by
 * hand so it builds with ihu/toolchain.py and no Qt headers, including QObject so
 * the view can receive signals. The declarations exist to produce the right MSVC-mangled names and
 * the right vtable layout; no Qt code is inlined.
 *
 * QObject's virtual functions are listed in the order of Qt 5.1's qobject.h
 * (the three Q_OBJECT ones first, then the destructor): that order is the
 * vtable. Do not reorder them. */
#pragma once
typedef unsigned short ushort_t;

class QEvent {
public:
  enum Type { KeyPress = 6, KeyRelease = 7, Wheel = 31 };
  Type type() const;
};
class QKeyEvent /* : QInputEvent : QEvent */ { public: int key() const; bool isAutoRepeat() const; };
class QTimerEvent { public: int timerId() const; };
class QChildEvent;
class QMetaMethod;
class QObject;
class QQmlEngine;

namespace Qt {
enum ConnectionType { AutoConnection, DirectConnection, QueuedConnection };
enum TimerType { PreciseTimer, CoarseTimer, VeryCoarseTimer };
enum GlobalColor { transparent = 19 };
}

class QString {
public:
  ~QString();
  static QString fromWCharArray(const ushort_t *s, int size);
  const ushort_t *utf16() const;
  void *d;
};

class QByteArray { public: ~QByteArray(); void *d; };        /* d: QByteArrayData below */
QByteArray qUncompress(const unsigned char *data, int nbytes);

class QImage {                    /* only on the stack: room for more than it needs */
public:
  QImage(const QString &file, const char *format);
  virtual ~QImage();
  bool isNull() const;
  int width() const;
  int height() const;
  int bytesPerLine() const;
  const unsigned char *constBits() const;
private:
  alignas(8) char d[64];
};

enum QtMsgType { QtDebugMsg, QtWarningMsg, QtCriticalMsg, QtFatalMsg };
class QMessageLogContext;
typedef void (*QtMessageHandler)(QtMsgType, const QMessageLogContext &, const QString &);
QtMessageHandler qInstallMessageHandler(QtMessageHandler handler);

class QUrl {
public:
  ~QUrl();
  static QUrl fromLocalFile(const QString &file);
  void *d;
};

struct QMetaObject {
  enum Call { InvokeMetaMethod, ReadProperty, WriteProperty, ResetProperty, QueryPropertyDesignable };
  class Connection {
  public:
    ~Connection();
    void *d_ptr;                  /* null when the connection could not be made */
  };
  typedef void (*StaticMetacall)(QObject *, Call, int, void **);
  struct {                        /* Qt 5 layout */
    const QMetaObject *superdata;
    const void *stringdata;       /* QByteArrayData[] followed by the characters */
    const unsigned *data;
    StaticMetacall static_metacall;
    const QMetaObject **relatedMetaObjects;
    void *extradata;
  } d;
};

/* one entry of a meta-object's string table (QArrayData, 16 bytes on the unit) */
struct QByteArrayData {
  int ref;                        /* -1: static data */
  int size;
  unsigned alloc;                 /* alloc : 31, capacityReserved : 1 */
  int offset;                     /* from this entry to its characters */
};

class QVariant {
public:
  QVariant(int v);
  QVariant(const QString &s);
  ~QVariant();
private:
  alignas(8) char d[16];
};

class QObject {
public:
  virtual const QMetaObject *metaObject() const;
  virtual void *qt_metacast(const char *name);
  virtual int qt_metacall(QMetaObject::Call call, int id, void **args);
  explicit QObject(QObject *parent);
  virtual ~QObject();
  virtual bool event(QEvent *e);
  virtual bool eventFilter(QObject *watched, QEvent *e);
  static QMetaObject::Connection connect(const QObject *sender, const char *signal, const QObject *receiver,
                                         const char *member, Qt::ConnectionType type);
  int startTimer(int interval, Qt::TimerType type);
  void killTimer(int id);
  void installEventFilter(QObject *filter);
  bool setProperty(const char *name, const QVariant &value);
protected:
  virtual void timerEvent(QTimerEvent *e);
  virtual void childEvent(QChildEvent *e);
  virtual void customEvent(QEvent *e);
  virtual void connectNotify(const QMetaMethod &signal);
  virtual void disconnectNotify(const QMetaMethod &signal);
  void *d_ptr;
};

class QSurfaceFormat {
public:
  ~QSurfaceFormat();
  void setSamples(int n);
  void *d;
};

class QColor {
public:
  QColor(Qt::GlobalColor c);
private:
  char d[16];
};

class QWindow {
public:
  void show();
  void hide();
  void requestActivate();
  void resize(int w, int h);
  QSurfaceFormat requestedFormat() const;
  void setFormat(const QSurfaceFormat &f);
};

class QQuickItem;
class QQuickWindow {
public:
  void setColor(const QColor &c);
  void setClearBeforeRendering(bool on);
  void update();
};

class QQmlEngine {
public:
  void addImportPath(const QString &dir);
};

class QQuickView /* : QQuickWindow : QWindow : QObject (QObject is the first base, so the pointers agree) */ {
public:
  enum ResizeMode { SizeViewToRootObject, SizeRootObjectToView };
  explicit QQuickView(QWindow *parent);
  void setSource(const QUrl &url);
  void setResizeMode(ResizeMode mode);
  QQmlEngine *engine() const;
  QQuickItem *rootObject() const;
  QQuickWindow *quickWindow() { return reinterpret_cast<QQuickWindow *>(this); }
  QWindow *window() { return reinterpret_cast<QWindow *>(this); }
  QObject *object() { return reinterpret_cast<QObject *>(this); }
};

class QGuiApplication {
public:
  QGuiApplication(int &argc, char **argv, int flags);
  static int exec();
};

/* IVIExtension.dll: the app side of the HMI's widget-state handshake. The
 * names and structures are from sls13n's sensus-sdk (reconstructed header). */
struct SystemUI_StartUpInfo { unsigned isResume, appCategory, audioPriority, unknown0c; };
/* secondaryX/Y: where the part of the place that no banner of the unit covers begins (on the home screen; else x, y) */
struct SystemUI_LayoutInfo { int x, y, width, height, secondaryX, secondaryY; unsigned layoutState; };

class QIVIBuiltInSystemUI /* : QObject */ {
public:
  enum PausingResult { PausingResultCapture = 0, PausingResultNoCapture = 1 };
  enum DrawingResult { DrawingResultFirstDrawCompleted = 0, DrawingResultNoDraw = 1 };
  QIVIBuiltInSystemUI();
  SystemUI_StartUpInfo requestGetStartUpInformation() const;
  SystemUI_LayoutInfo getWidgetAttribute() const;
  void requestSwitchImageOperationOnTile(bool enabled);
  void requestFullScreenView() const;
  void reportWillSetWidgetStateCompleted(PausingResult result) const;
  void reportDidSetWidgetStateCompleted(DrawingResult result) const;
  QObject *object() { return reinterpret_cast<QObject *>(this); }
};
