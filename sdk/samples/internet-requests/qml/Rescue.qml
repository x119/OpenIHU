// Shown when main.qml cannot be loaded, so that a mistake in it is a sentence and not a black tile. Only the plainest items here.
import QtQuick 2.0

Item {
    id: plane
    width: 768; height: 1024
    property int safeX: 0
    property int safeY: 0
    property int safeWidth: 0
    property int safeHeight: 0
    property int freeY: 0
    property int layoutState: 0
    signal sendAsked(string method, string url, string body)

    Rectangle {
        x: plane.safeX; y: plane.safeY; width: plane.safeWidth; height: plane.safeHeight
        color: "#101418"
    }
    Text {
        x: plane.safeX + 30; y: plane.freeY + 30; width: plane.safeWidth - 60
        wrapMode: Text.WordWrap; color: "white"; font.pixelSize: 26
        text: "The app's screen could not be loaded. The reason is in the log: plug in a USB stick and wait 10 seconds."
    }
}
