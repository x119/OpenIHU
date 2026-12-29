// a button: "fill" the main ones, else a quiet one
import QtQuick 2.0

Rectangle {
    id: b
    property string label: ""
    property string sub: ""
    property bool fill: false
    signal clicked()
    height: 74; radius: 10
    color: fill ? (touch.pressed ? "#4a9be8" : "#1a73cc") : touch.pressed ? "#3a4652" : "#27313b"
    Column {
        anchors.verticalCenter: parent.verticalCenter; x: 8; width: parent.width - 16
        Text { width: parent.width; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight; textFormat: Text.PlainText; text: b.label; color: "white"; font.pixelSize: 25; font.bold: true }
        Text { width: parent.width; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight; textFormat: Text.PlainText; text: b.sub; visible: text !== ""; color: "#d8ffffff"; font.pixelSize: 19 }
    }
    MouseArea { id: touch; anchors.fill: parent; onClicked: b.clicked() }
}
