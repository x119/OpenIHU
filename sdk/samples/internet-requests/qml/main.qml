// The whole screen of the unit, see-through, with the app inside the place it was given.
// src/shell.cpp sets the properties below. Never write those numbers into the QML.
import QtQuick 2.0

Item {
    id: plane
    width: 768; height: 1024

    property int safeX: 0
    property int safeY: 0
    property int safeWidth: 0
    property int safeHeight: 0
    property int freeY: 0                         // where the part below the unit's own banner begins
    property int layoutState: 0                   // 3: a place on the home screen, 4: full screen

    property string status: ""                    // from src/internet.c
    property string response: ""
    property int busy: 0
    signal sendAsked(string method, string url, string body)

    property string server: "jsonplaceholder.typicode.com"
    property bool secure: true                    // https:// or http://

    // The examples of the guide on https://jsonplaceholder.typicode.com, in its order. To add a request, add a line.
    property var requests: [
        { label: "Get",    method: "GET",    path: "/posts/1" },
        { label: "List",   method: "GET",    path: "/posts" },
        { label: "Create", method: "POST",   path: "/posts",   body: { title: "foo", body: "bar", userId: 1 } },
        { label: "Update", method: "PUT",    path: "/posts/1", body: { id: 1, title: "foo", body: "bar", userId: 1 } },
        { label: "Patch",  method: "PATCH",  path: "/posts/1", body: { title: "foo" } },
        { label: "Delete", method: "DELETE", path: "/posts/1" },
        { label: "Filter", method: "GET",    path: "/posts?userId=1" },
        { label: "Nested", method: "GET",    path: "/posts/1/comments" }
    ]
    property int chosen: -1
    property string sentBody: ""

    function send(i) {
        var r = requests[i]
        chosen = i
        sentBody = r.body ? JSON.stringify(r.body) : ""
        scroller.contentY = 0
        sendAsked(r.method, (secure ? "https://" : "http://") + server + r.path, sentBody)
    }

    Rectangle {                                   // everything outside of the app's place stays see-through
        x: plane.safeX; y: plane.safeY; width: plane.safeWidth; height: plane.safeHeight
        color: "#101418"
    }
    Item {                                        // nothing to press above freeY: the unit takes the touches there
        x: plane.safeX + 12; width: plane.safeWidth - 24
        y: plane.freeY + 8; height: plane.safeY + plane.safeHeight - plane.freeY - 20

        Row {
            id: buttons
            spacing: 6
            Repeater {
                model: plane.requests
                Rectangle {
                    objectName: modelData.label
                    width: (plane.safeWidth - 24 - 7 * 6) / 8; height: 60; radius: 8
                    color: touch.pressed ? "#4a9be8" : index === plane.chosen ? "#1a73cc" : "#27313b"
                    Text { anchors.centerIn: parent; scale: Math.min(1, (parent.width - 10) / Math.max(1, width)); text: modelData.label; color: plane.busy && index !== plane.chosen ? "#6b7885" : "white"; font.pixelSize: 21; font.bold: true }
                    MouseArea { id: touch; anchors.fill: parent; enabled: !plane.busy; onClicked: plane.send(index) }
                }
            }
        }

        Row {                                     // for the next request
            id: ways
            anchors.top: buttons.bottom; anchors.topMargin: 8; spacing: 6
            Repeater {
                model: ["HTTPS", "HTTP"]
                Rectangle {
                    objectName: modelData
                    property bool on: plane.secure === (index === 0)
                    width: (plane.safeWidth - 24 - 7 * 6) / 8; height: 52; radius: 8
                    color: on ? "#1f4d3a" : "#101418"; border.width: 2; border.color: on ? "#3fa679" : "#27313b"
                    Text { anchors.centerIn: parent; scale: Math.min(1, (parent.width - 10) / Math.max(1, width)); text: modelData; color: parent.on ? "white" : "#8a96a2"; font.pixelSize: 21; font.bold: true }
                    MouseArea { anchors.fill: parent; enabled: !plane.busy; onClicked: plane.secure = index === 0 }
                }
            }
        }
        Text {                                    // what is sent
            id: request
            anchors.left: ways.right; anchors.leftMargin: 14; anchors.right: parent.right; anchors.top: ways.top; anchors.topMargin: -1
            elide: Text.ElideRight; textFormat: Text.PlainText; color: "#a9b6c2"; font.pixelSize: 20
            text: plane.chosen < 0 ? "Tap a request to send it to " + plane.server : plane.requests[plane.chosen].method + " " + plane.requests[plane.chosen].path + "  " + plane.sentBody
        }
        Text {                                    // "Sending request...", then "HTTP/1.1 200 OK" or what went wrong
            anchors.left: request.left; anchors.right: parent.right; anchors.bottom: ways.bottom; anchors.bottomMargin: -1
            elide: Text.ElideRight; textFormat: Text.PlainText; text: plane.status; color: "white"; font.pixelSize: 21; font.bold: true
        }

        Rectangle {
            anchors.top: ways.bottom; anchors.topMargin: 8; anchors.bottom: parent.bottom
            width: parent.width; radius: 8; color: "#1b2229"
            Flickable {
                id: scroller
                property real line: answer.contentHeight / Math.max(1, answer.lineCount)
                x: 14; y: 8; width: parent.width - 34
                height: Math.floor((parent.height - 16) / Math.max(1, line)) * line      // whole lines only
                contentWidth: width; contentHeight: answer.height; flickableDirection: Flickable.VerticalFlick; clip: true
                Text {
                    id: answer
                    width: scroller.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
                    text: plane.response !== "" ? plane.response : "The response appears here."
                    color: plane.response !== "" ? "white" : "#6b7885"; font.pixelSize: 20
                }
            }
            Rectangle {                           // the scroll bar
                visible: scroller.visibleArea.heightRatio < 1
                width: 5; radius: 2; color: "#5b6875"; anchors.right: parent.right; anchors.rightMargin: 6
                height: Math.max(30, scroller.visibleArea.heightRatio * scroller.height)
                y: scroller.y + (scroller.height - height) * Math.max(0, Math.min(1, scroller.contentY / Math.max(1, scroller.contentHeight - scroller.height)))
            }
        }
    }
}
