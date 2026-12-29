#!/usr/bin/env python3
"""The app's screen on a PC (needs PySide6-Essentials): python tools/preview.py [FOLDER for pictures instead of a window]

The pictures only change what this window shows. H changes between the half screen and the full one."""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
folder = sys.argv[1] if len(sys.argv) > 1 else None
if folder:
    os.environ.setdefault("QT_QUICK_BACKEND", "software")
from PySide6.QtCore import QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QFont, QGuiApplication, QKeySequence, QShortcut  # noqa: E402
from PySide6.QtQuick import QQuickView  # noqa: E402

app = QGuiApplication(sys.argv[:1])
app.setFont(QFont("Segoe UI"))
view = QQuickView()
view.setColor(QColor("#405060"))
view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
view.setSource(QUrl.fromLocalFile(os.path.join(HERE, "qml", "main.qml")))
if view.errors():
    sys.exit("\n".join(e.toString() for e in view.errors()))
root = view.rootObject()
view.resize(768, 1024)


def place(half):
    for k, v in (dict(safeX=8, safeY=320, safeWidth=748, safeHeight=576, freeY=499, layoutState=3) if half else dict(safeX=10, safeY=56, safeWidth=748, safeHeight=856, freeY=56, layoutState=4)).items():
        root.setProperty(k, v)


def find(item, name):
    if item.objectName() == name:
        return item
    return next((f for c in item.childItems() for f in [find(c, name)] if f), None)


STATES = {"start": dict(), "shown": dict(now=4), "failed": dict(note="Another app has the driver display. Close Android Auto first."), "drives": dict(drives=1)}


def state(n):
    for k, v in {**dict(now=0, note="", drives=0), **STATES[n]}.items():
        root.setProperty(k, v)


place(True)
state("start")
root.asked.connect(lambda n: root.setProperty("now", 0 if root.property("now") == n else n))
root.fullScreenAsked.connect(lambda: place(False))
view.show()
if folder:
    os.makedirs(folder, exist_ok=True)
    steps = [(n, half) for n in STATES for half in (True, False)]

    def shoot(i=0):
        if i:
            view.grabWindow().save(os.path.join(folder, "%s-%s.png" % (steps[i - 1][0], "half" if steps[i - 1][1] else "full")))
        if i == len(steps):
            return app.quit()
        place(steps[i][1]); state(steps[i][0])
        QTimer.singleShot(200, lambda: shoot(i + 1))
    QTimer.singleShot(400, shoot)
else:
    QShortcut(QKeySequence("H"), view).activated.connect(lambda: place(root.property("layoutState") == 4))
app.exec()
