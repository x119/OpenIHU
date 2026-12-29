/* shell.cpp - the app's dealings with the unit's HMI: where on the screen it may draw, and when.
 *
 * Every app with a tile has to answer the HMI's widget-state messages through IVIExtension.dll. The sequence follows
 * sls13n's sensus-sdk; in this form it is known to run on a car (IHU 3.2).
 *
 * Built with ihu/toolchain.py and no Qt headers, so the object that receives Qt signals has its meta-object written
 * out by hand (what moc would generate for this class). tests/emulate.py calls every slot through it, as Qt does. */
#include "view.h"

/* ---- meta-object of Shell ---------------------------------------------------- */

enum { SHELL_NAMES = 7, SHELL_SLOTS = 5 };

static const struct {
  QByteArrayData data[SHELL_NAMES];
  char chars[41];
} shell_strings = {
  { /* the last number: where the text starts, counted from its own entry */
    { -1, 5, 0, (SHELL_NAMES - 0) * 16 + 0 },      /* 0 "Shell" */
    { -1, 6, 0, (SHELL_NAMES - 1) * 16 + 6 },      /* 1 "onWill" */
    { -1, 0, 0, (SHELL_NAMES - 2) * 16 + 13 },     /* 2 "" */
    { -1, 5, 0, (SHELL_NAMES - 3) * 16 + 14 },     /* 3 "onDid" */
    { -1, 7, 0, (SHELL_NAMES - 4) * 16 + 20 },     /* 4 "onFrame" */
    { -1, 6, 0, (SHELL_NAMES - 5) * 16 + 28 },     /* 5 "onFull" */
    { -1, 5, 0, (SHELL_NAMES - 6) * 16 + 35 },     /* 6 "onAsk" */
  },
  "Shell\0onWill\0\0onDid\0onFrame\0onFull\0onAsk"
};

static const unsigned shell_data[] = {
  7,        /* revision */
  0,        /* class name */
  0, 0,     /* class info */
  SHELL_SLOTS, 14,    /* methods: count, offset */
  0, 0,     /* properties */
  0, 0,     /* enums */
  0, 0,     /* constructors */
  0,        /* flags */
  0,        /* signal count */
  /* slots: name, argc, parameters, tag, flags (public slot) */
  1, 0, 39, 2, 0x0a,  /* onWill */
  3, 0, 40, 2, 0x0a,  /* onDid */
  4, 0, 41, 2, 0x0a,  /* onFrame */
  5, 0, 42, 2, 0x0a,  /* onFull */
  6, 1, 43, 2, 0x0a,  /* onAsk */
  /* parameters: return type (43 = void), types (2 = int), names (none) */
  43,
  43,
  43,
  43,
  43, 2, 2,
  0
};

static void shell_static_metacall(QObject *o, QMetaObject::Call c, int id, void **a);
static QMetaObject shell_meta = { { 0 /* QObject's, set at start */, &shell_strings, shell_data, shell_static_metacall, 0, 0 } };

/* ---- the collapsed tile ----------------------------------------------------------- */

/* The name and picture on the home screen while the tile is collapsed are what the app registers here, not what the
 * manifest says (those icons are for the menu). The unit draws them over the open app too, so there they have to be
 * empty. The three strings are passed as addresses, and the function called destroys them. At most 63 bytes each. */
typedef void (*register_fn)(void *ui, void *name, void *spoken, void *picture, int slider, unsigned, unsigned, unsigned, int);
static register_fn register_app;
static wchar_t tile_picture[320];

static void put_text(void *at, const wchar_t *s) { new (at) QString(QString::fromWCharArray((const ushort_t *)s, (int)ihu_wcslen(s))); }

static void describe(QIVIBuiltInSystemUI *ui, bool collapsed)
{
  void *text[3];
  if (!register_app) return;
  put_text(&text[0], collapsed ? APP_NAME : L"");
  put_text(&text[1], L"");
  put_text(&text[2], collapsed ? tile_picture : L"");
  register_app(ui, &text[0], &text[1], &text[2], 0, 0, 0, 0, 0);
  ihu_log(L"[view] tile: %s", collapsed ? L"name and picture given" : L"cleared, the app is open");
}

/* ---- the handshake --------------------------------------------------------------- */

class Shell : public QObject {
public:
  QQuickView *const view;

  Shell(QQuickView *v, QIVIBuiltInSystemUI *ui)
    : QObject(0), view(v), sysui(ui), timer(0), ticks(0), changing(false), allowed(false), loaded(false), frames(0), blank(0), described(0), last(), pulse(0), told_note(0), told_now(0), told_drives(0) {}

  const QMetaObject *metaObject() const override { return &shell_meta; }
  void *qt_metacast(const char *name) override
  {
    const char *mine = "Shell";
    int i = 0;
    while (name && name[i] && name[i] == mine[i]) i++;
    if (name && name[i] == 0 && mine[i] == 0) return this;
    return QObject::qt_metacast(name);
  }
  int qt_metacall(QMetaObject::Call c, int id, void **a) override
  {
    id = QObject::qt_metacall(c, id, a);
    if (id < 0) return id;
    if (c == QMetaObject::InvokeMetaMethod) {
      if (id < SHELL_SLOTS) shell_static_metacall(this, c, id, a);
      id -= SHELL_SLOTS;
    }
    return id;
  }

  /* The HMI is about to change this app's place, or the user has begun to swipe to another pane: say "go ahead" and
   * STAY VISIBLE. Hidden here, the pane would be black until the finger is lifted. */
  void onWill()
  {
    ihu_log(L"[view] notifyWillSetWidgetState");
    show_ask(0);                                       /* the unit may end the app after this: nothing of ours may stay on the driver display */
    changing = true;
    described = 0;                                     /* given anew after every change, as the unit may have shown another app */
    watch();
    sysui->reportWillSetWidgetStateCompleted(QIVIBuiltInSystemUI::PausingResultNoCapture);
  }

  /* the change is done: take the new place and report at once */
  void onDid()
  {
    ihu_log(L"[view] notifyDidSetWidgetState");
    changing = false;
    applyLayout();
    sysui->reportDidSetWidgetStateCompleted(QIVIBuiltInSystemUI::DrawingResultFirstDrawCompleted);
    watch();
  }

  void onFrame() { if (!frames++) ihu_log(L"[view] first frame drawn"); }      /* also for a black picture: proves little */

  void onFull()                                        /* only when the user presses the button: never by itself, never repeatedly */
  {
    ihu_log(L"[view] full screen asked for");
    if (sysui) sysui->requestFullScreenView();
  }

  /* a picture was tapped: 1 to 4, see show.c */
  void onAsk(int what)
  {
    ihu_log(L"[view] asked for %d", what);
    if (what >= 0 && what <= 4) show_ask(what);
    beat();
  }

  /* the QML is there: show the window if the unit already gave the app its place */
  void start()
  {
    loaded = true;
    pulse = startTimer(200, Qt::CoarseTimer);
    if (!sysui) {                                      /* no way to ask the unit: just show it */
      last.width = 768; last.height = 1024; last.layoutState = 4;
      place(last);
      render(true);
      return;
    }
    applyLayout();
    watch();
  }

  /* The window covers the whole screen and never moves; the app moves inside it (qml/main.qml). */
  void applyLayout()
  {
    if (!sysui) return;
    SystemUI_LayoutInfo l = sysui->getWidgetAttribute();
    int now = l.layoutState == 2 ? 1 : 2;
    if (described != now) { described = now; describe(sysui, now == 1); }
    if (changing && l.layoutState != 3 && l.layoutState != 4) return;      /* on its way out: as it is until onDid */
    if (l.x != last.x || l.y != last.y || l.width != last.width || l.height != last.height || l.secondaryY != last.secondaryY || l.layoutState != last.layoutState) {
      last = l;
      ihu_log(L"[view] layout x=%d y=%d w=%d h=%d touch=%d,%d state=%u", l.x, l.y, l.width, l.height, l.secondaryX, l.secondaryY, l.layoutState);
      place(l);
    }
    render(l.layoutState == 3 || l.layoutState == 4);    /* on the home screen, full screen */
  }

  void place(const SystemUI_LayoutInfo &l)
  {
    QObject *root = reinterpret_cast<QObject *>(view->rootObject());
    if (!root) return;
    int top = l.layoutState == 3 && l.secondaryY > l.y && l.secondaryY < l.y + l.height - 100 ? l.secondaryY : l.y;   /* below the unit's banner */
    const struct { const char *name; int value; } set[] = {
      { "safeX", l.x }, { "safeY", l.y }, { "safeWidth", l.width }, { "safeHeight", l.height }, { "freeY", top }, { "layoutState", (int)l.layoutState } };
    for (unsigned i = 0; i < sizeof set / sizeof *set; i++) root->setProperty(set[i].name, QVariant(set[i].value));
  }

protected:
  /* right after a change the unit may not have settled the place yet: ask again for six seconds */
  void timerEvent(QTimerEvent *e) override
  {
    if (pulse && e->timerId() == pulse) { beat(); return; }
    applyLayout();
    /* shown for two seconds and nothing drawn: the window is hidden and shown again */
    if (allowed && !frames && ++blank % 8 == 0) {
      ihu_log(L"[view] no frame drawn yet: the window is shown again");
      view->window()->hide();
      view->window()->show();
      view->window()->requestActivate();
      if (blank < 40) ticks = 24;
    }
    if (--ticks <= 0 && timer) { killTimer(timer); timer = 0; ihu_log(L"[view] settled: state %u, %u frames drawn", last.layoutState, frames); }
  }

private:
  /* five times a second: what is on the driver display, and what went wrong */
  void beat()
  {
    QObject *root = reinterpret_cast<QObject *>(view->rootObject());
    if (!root) return;
    int now = show_now, drives = show_drives;
    const wchar_t *note = display_note;
    if (now != told_now) { told_now = now; root->setProperty("now", QVariant(now)); }
    if (drives != told_drives) { told_drives = drives; root->setProperty("drives", QVariant(drives)); }
    if (note == told_note) return;
    told_note = note;
    void *q;
    put_text(&q, note ? note : L"");
    root->setProperty("note", QVariant(*reinterpret_cast<QString *>(&q)));
    reinterpret_cast<QString *>(&q)->~QString();
  }

  void watch()
  {
    ticks = 24;
    if (!timer) timer = startTimer(250, Qt::CoarseTimer);
  }

  void render(bool on)
  {
    if (on == allowed || (on && !loaded)) return;
    allowed = on;
    ihu_log(on ? L"[view] window shown" : L"[view] window hidden");
    if (!on) { view->window()->hide(); return; }
    view->window()->show();
    view->window()->requestActivate();
  }

  QIVIBuiltInSystemUI *sysui;
  int timer, ticks;
  bool changing, allowed, loaded;
  unsigned frames, blank;
  int described;                                       /* the tile: 0 to be given, 1 name and picture, 2 empty */
  SystemUI_LayoutInfo last;

  int pulse;                                           /* the timer of beat */
  const wchar_t *told_note;                            /* what the QML has been told */
  int told_now, told_drives;
};

static void shell_static_metacall(QObject *o, QMetaObject::Call c, int id, void **a)
{
  Shell *s = static_cast<Shell *>(o);
  if (c != QMetaObject::InvokeMetaMethod) return;
  if (id == 0) s->onWill();
  else if (id == 1) s->onDid();
  else if (id == 2) s->onFrame();
  else if (id == 3) s->onFull();
  else if (id == 4) s->onAsk(*static_cast<int *>(a[1]));
}

static void link_signal(QObject *sender, const char *signal, QObject *receiver, const char *slot, const wchar_t *what,
                        Qt::ConnectionType type = Qt::AutoConnection)
{
  /* "2" and "1" are what Qt's SIGNAL() and SLOT() macros put in front. A wrong name shows only in this log line. */
  QMetaObject::Connection c = QObject::connect(sender, signal, receiver, slot, type);
  ihu_log(L"[view] connect %s: %s", what, c.d_ptr ? L"ok" : L"FAILED");
}

/* ---- IVIExtension.dll, loaded while running: in the import table it would keep the program from starting ------------ */

struct LateImport { void **slot; const char *name; };
extern "C" LateImport late_IVIExtension[];                /* made by ihu/toolchain.py from qt.imports */

static bool load_ivi()
{
  HANDLE m = LoadLibraryW(L"IVIExtension.dll");
  if (!m) { ihu_log(L"[view] IVIExtension.dll cannot be loaded, error %u", GetLastError()); return false; }
  for (LateImport *f = late_IVIExtension; f->slot; f++) {
    static wchar_t w[200];
    int i = 0;
    for (; f->name[i] && i < 199; i++) w[i] = (wchar_t)f->name[i];
    w[i] = 0;
    *f->slot = GetProcAddressW(m, w);                     /* wide names on CE */
    if (!*f->slot) { ihu_log(L"[view] IVIExtension.dll has no %s", w); return false; }
  }
  register_app = (register_fn)GetProcAddressW(m, L"?registerAppDescriptions@QIVIBuiltInSystemUI@@QAAXVQString@@00W4SliderType@1@III_N@Z");
  if (!register_app) ihu_log(L"[view] IVIExtension.dll cannot register a name for the tile");
  wsprintfW(tile_picture, L"%sapp\\tile_icon.png", g_base);
  ihu_log(L"[view] IVIExtension.dll loaded");
  return true;
}

/* ---- setting it up ------------------------------------------------------------------- */

Shell *shell_start(QQuickView *view)
{
  QIVIBuiltInSystemUI *sysui = load_ivi() ? new (ihu_alloc(1024)) QIVIBuiltInSystemUI() : 0;
  shell_meta.d.superdata = qobject_meta_import;
  Shell *shell = new (ihu_alloc(sizeof(Shell) + 64)) Shell(view, sysui);
  link_signal(view->object(), "2frameSwapped()", shell, "1onFrame()", L"frameSwapped");
  if (sysui) {
    link_signal(sysui->object(), "2notifyWillSetWidgetState()", shell, "1onWill()", L"notifyWillSetWidgetState");
    link_signal(sysui->object(), "2notifyDidSetWidgetState()", shell, "1onDid()", L"notifyDidSetWidgetState");
    SystemUI_StartUpInfo st = sysui->requestGetStartUpInformation();
    ihu_log(L"[view] start-up info: resume=%u category=%u audio=%u", st.isResume, st.appCategory, st.audioPriority);
    sysui->requestSwitchImageOperationOnTile(true);
  }
  return shell;
}

void shell_qml_loaded(Shell *shell)
{
  QObject *root = reinterpret_cast<QObject *>(shell->view->rootObject());
  if (root) {
    link_signal(root, "2fullScreenAsked()", shell, "1onFull()", L"fullScreenAsked");
    link_signal(root, "2asked(int)", shell, "1onAsk(int)", L"asked");
  } else ihu_log(L"[view] the QML did not load");
  shell->start();
}
