#!/usr/bin/env python3
"""Taps through the app's screen on a PC. Needs PySide6-Essentials.

Also looks for names in the QML that a PC knows and the unit's Qt 5.1 does not: one of them is enough for a black tile."""
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LACKING = re.compile(r"\bdrag\s*[.{]|\bDrag\b|\bDropArea\b|import QtQuick 2\.[1-9]|import Qt(?!Quick 2\.0)|\bCanvas\b|\bmipmap\b"
                     r"|\b(left|right|top|bottom)?[pP]adding:|=>|`|\blet\s+\w+\s*=|\bconst\s+\w"
                     r"|\.(includes|startsWith|endsWith|repeat|padStart|padEnd|find|findIndex|fill|entries|values)\("
                     r"|Object\.(assign|values|entries)|Number\.is|Math\.(sign|trunc|log10|hypot)|\bfor\s*\([^;)]* of ")
for f in glob.glob(os.path.join(HERE, "qml", "*.qml")):
    for i, ln in enumerate(open(f, encoding="utf-8"), 1):
        if LACKING.search(ln.split("//")[0]):
            sys.exit("%s:%d: the unit's Qt does not know this: %s" % (f, i, ln.strip()))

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
root.asked.connect(asked.append)
root.fullScreenAsked.connect(lambda: asked.append("full"))


def find(item, name):
    if item.objectName() == name:
        return item
    return next((f for c in item.childItems() for f in [find(c, name)] if f), None)


def tap(name):
    b = find(root, name)
    QTest.qWait(20)
    QTest.mouseClick(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, b.mapToScene(QPointF(b.width() / 2, b.height() / 2)).toPoint())


def expect(what, props, *taps):
    asked.clear()
    for k, v in props.items():
        root.setProperty(k, v)
    for n in taps:
        tap(n)
    if asked != what:
        sys.exit("FAILED: %s after %s, expected %s" % (asked, props, what))


QTest.qWait(200)
expect([1, 2, 3, 4, "full"], {}, "grid", "colours", "white", "apple", "full screen")
expect([4], dict(now=4), "apple")                                  # the program takes it off then
expect([], dict(drives=1), "grid", "apple")
expect([1, 4], dict(drives=0, layoutState=4, safeX=10, safeY=56, safeHeight=856, freeY=56), "grid", "apple")
print("ok    the screen: what each picture asks for, and that none does while the car drives")
