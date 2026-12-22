// Hello Tile - OpenIHU QML sample (QtQuick 2.0 on the IHU's Qt 5.1).
// by X119 / OpenIHU
import QtQuick 2.0

Rectangle {
    id: root
    width: 768; height: 1024
    color: "#0b0d12"

    property int taps: 0
    property var palette: ["#1a73cc", "#269e59", "#cc5a1f", "#8c40b3"]

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 90
        text: "OpenIHU SDK"
        color: "#d9e0eb"; font.pixelSize: 56; font.bold: true
    }
    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 165
        text: "QML app sample"
        color: "#8c99ad"; font.pixelSize: 28
    }

    Rectangle {
        id: tile
        x: 84; y: 260; width: 600; height: 420
        radius: 18
        color: root.palette[root.taps % 4]
        border.color: "#ccd1db"; border.width: 4

        Text {
            anchors.centerIn: parent
            text: "Hello Tile"
            color: "white"; font.pixelSize: 64; font.bold: true
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom; anchors.bottomMargin: 30
            text: "Taps: " + root.taps
            color: "white"; font.pixelSize: 36
        }
        MouseArea {
            anchors.fill: parent
            onClicked: root.taps++
        }
    }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 740
        text: Qt.formatTime(clock.now, "hh:mm:ss")
        color: "#b3bccc"; font.pixelSize: 40
    }
    Timer {
        id: clock
        property date now: new Date()
        interval: 1000; running: true; repeat: true
        onTriggered: now = new Date()
    }
}
