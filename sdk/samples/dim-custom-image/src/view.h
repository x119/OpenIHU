/* view.h - what the C++ files of the app share */
#pragma once
#include <ihu/ihu.h>
#include "qt_min.h"
#include "sample.h"

inline void *operator new(unsigned int, void *p) { return p; }

extern const QMetaObject *const qobject_meta_import __asm__("__imp_?staticMetaObject@QObject@@2UQMetaObject@@B");
extern wchar_t g_base[260];                          /* the package folder, "\\HDD3\\Qt\\0x000000DD\\" */

/* shell.cpp */
class Shell;
Shell *shell_start(QQuickView *view);                /* before the QML is loaded */
void shell_qml_loaded(Shell *shell);                 /* after it */
