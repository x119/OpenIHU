#!/usr/bin/env python3
"""Taps each button of the app's screen on a PC and compares what it would send with the guide. Needs PySide6-Essentials. Run by emulate.py, or alone.

Also looks for names in the QML that a PC knows and the unit's Qt 5.1 does not: one of them is enough for a black tile."""
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tests"))
from guide import GUIDE  # noqa: E402
LACKING = re.compile(r"\bdrag\s*[.{]|\bDrag\b|\bDropArea\b|import QtQuick 2\.[1-9]|import Qt(?!Quick 2\.0)|\bCanvas\b|\bmipmap\b|=>|`|\blet\s+\w+\s*=|\bconst\s+\w")
for n in ("main.qml", "Rescue.qml"):
    for i, ln in enumerate(open(os.path.join(HERE, "qml", n), encoding="utf-8"), 1):
        if LACKING.search(ln.split("//")[0]):
            sys.exit("%s:%d: the unit's Qt 5.1 does not know this, the app would stay black: %s" % (n, i, ln.strip()))

os.environ["QT_QUICK_BACKEND"] = "software"
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQuick import QQuickView  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

app = QGuiApplication(sys.argv[:1])
view = QQuickView()
view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
view.setSource(QUrl.fromLocalFile(os.path.join(HERE, "qml", "main.qml")))
if view.errors():
    sys.exit("\n".join(e.toString() for e in view.errors()))
root = view.rootObject()
view.resize(768, 1024)
view.show()
for k, v in dict(safeX=8, safeY=320, safeWidth=748, safeHeight=576, freeY=499, layoutState=3).items():
    root.setProperty(k, v)
asked = []
root.sendAsked.connect(lambda *a: asked.append(a))


def find(item, name):
    if item.objectName() == name:
        return item
    return next((f for c in item.childItems() for f in [find(c, name)] if f), None)


def tap(name):
    b = find(root, name)
    QTest.mouseClick(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, b.mapToScene(QPointF(b.width() / 2, b.height() / 2)).toPoint())
    QTest.qWait(20)


QTest.qWait(200)
for name in ["HTTPS", "HTTP"] + [g[0] for g in GUIDE]:      # the short place on the home screen, below the unit's banner: 748 x 397
    b = find(root, name)
    a, z = b.mapToScene(QPointF(0, 0)), b.mapToScene(QPointF(b.width(), b.height()))
    if a.x() < 8 or a.y() < 499 or z.x() > 756 or z.y() > 896 or b.width() < 56 or b.height() < 45:
        sys.exit("FAILED: %s is outside of the short place or too small to press: %s %s" % (name, a, z))
print("ok    every button is inside the short place on the home screen")
for way in ("HTTPS", "HTTP"):
    tap(way)
    for g in GUIDE:
        tap(g[0])
want = [(g[1], way + "://jsonplaceholder.typicode.com" + g[2], g[3]) for way in ("https", "http") for g in GUIDE]
if asked != want:
    sys.exit("FAILED: the buttons send\n%s" % "\n".join(map(str, asked)))
root.setProperty("busy", 1)
tap("HTTPS")
tap("Get")
if len(asked) != len(want) or root.property("secure"):
    sys.exit("FAILED: a button works while a request is running")
print("ok    each button sends what the guide says, over HTTPS and over HTTP, and none does while a request is running")
