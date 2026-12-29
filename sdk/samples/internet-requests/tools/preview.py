#!/usr/bin/env python3
"""The app's screen on a PC (needs PySide6-Essentials): python tools/preview.py [FOLDER for pictures instead of a window]

The requests go to the real server, sent by this script and not by the app's own code. H changes between the half screen and the full one."""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
folder = sys.argv[1] if len(sys.argv) > 1 else None
if folder:
    os.environ.setdefault("QT_QUICK_BACKEND", "software")
from PySide6.QtCore import Q_ARG, QByteArray, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QFont, QGuiApplication, QKeySequence, QShortcut  # noqa: E402
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest  # noqa: E402
from PySide6.QtQml import QQmlComponent  # noqa: E402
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
net = QNetworkAccessManager()
bar = QQmlComponent(view.engine())                 # what the car itself draws over the top of the half screen
bar.setData(b"""import QtQuick 2.0
Rectangle { x: 8; y: 320; width: 748; height: 179; color: "#2b2f33"; visible: parent !== null && parent.layoutState === 3
Text { anchors.centerIn: parent; text: "The car's own bar"; color: "#8a929a"; font.pixelSize: 24 } MouseArea { anchors.fill: parent } }""", QUrl())
bar_item = bar.create()
bar_item.setParentItem(root)


def put(values):
    for k, v in values.items():
        root.setProperty(k, v)


def place(half):
    put(dict(safeX=8, safeY=320, safeWidth=748, safeHeight=576, freeY=499, layoutState=3) if half else dict(safeX=10, safeY=56, safeWidth=748, safeHeight=856, freeY=56, layoutState=4))


def ask(method, url, body):
    put(dict(busy=1, status="Sending request...", response=""))
    r = QNetworkRequest(QUrl(url))
    r.setAttribute(QNetworkRequest.Attribute.Http2AllowedAttribute, False)      # the app speaks HTTP/1 as well
    if body:
        r.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json; charset=UTF-8")
    a = net.sendCustomRequest(r, method.encode(), QByteArray(body.encode("utf-8")))

    def done():
        code = a.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        status = "HTTP/1.1 %d %s" % (code, a.attribute(QNetworkRequest.Attribute.HttpReasonPhraseAttribute)) if code else a.errorString()
        put(dict(busy=0, status=status, response=bytes(a.readAll()).decode("utf-8", "replace")))
        a.deleteLater()
    a.finished.connect(done)


place(True)
root.sendAsked.connect(ask)
view.setTitle("Internet Sample")
view.show()
if folder:                                         # a picture before, then one of each answer, and the first and last ones on the full screen
    os.makedirs(folder, exist_ok=True)
    names = [""] + ["Get", "List", "Create", "Update", "Patch", "Delete", "Filter", "Nested"]

    def shoot(i=0, waited=0):
        if waited and root.property("busy"):
            return QTimer.singleShot(50, lambda: shoot(i, waited + 1)) if waited < 200 else sys.exit("no answer")
        if waited:
            QTimer.singleShot(100, lambda: (view.grabWindow().save(os.path.join(folder, "%d-%s.png" % (i, names[i] or "start"))), shoot(i + 1)))
        elif i == len(names):
            app.quit()
        else:
            place(i not in (1, 8))
            root.setProperty("secure", i != 2)
            if i:
                root.metaObject().invokeMethod(root, "send", Q_ARG("QVariant", i - 1))
            QTimer.singleShot(50, lambda: shoot(i, 1))
    QTimer.singleShot(400, shoot)
else:
    QShortcut(QKeySequence("H"), view).activated.connect(lambda: place(root.property("layoutState") == 4))
app.exec()
