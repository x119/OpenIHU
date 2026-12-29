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
    property int now: 0                           // what is on the driver display, 0: the car's own map
    property int drives: 0
    property string note: ""
    signal fullScreenAsked()
    signal asked(int what)

    Rectangle {                                   // everything outside of the app's place stays see-through
        x: plane.safeX; y: plane.safeY; width: plane.safeWidth; height: plane.safeHeight
        color: "#101418"
    }
    Item {                                        // nothing to press above freeY: the unit takes the touches there
        x: plane.safeX + 24; width: plane.safeWidth - 48
        y: plane.freeY + 12; height: plane.safeY + plane.safeHeight - plane.freeY - 24

        Text { text: "Display Sample"; color: "white"; font.pixelSize: 30; font.bold: true }
        Text {
            objectName: "note"
            y: 40; width: parent.width - 220; wrapMode: Text.WordWrap; maximumLineCount: 2; textFormat: Text.PlainText; color: "#a9b6c2"; font.pixelSize: 21
            text: plane.drives ? "Only while the car stands." : plane.now ? "On the driver display. Tap again to take it off." : plane.note !== "" ? plane.note : "Tap one to show it on the driver display."
        }
        Btn { objectName: "full screen"; anchors.right: parent.right; visible: plane.layoutState === 3; width: 200; height: 68; label: "Full screen"; onClicked: plane.fullScreenAsked() }

        Grid {
            id: tiles
            y: 110; width: parent.width; spacing: 16
            columns: plane.layoutState === 4 ? 2 : 4
            Repeater {
                model: [["grid", "Grid"], ["colours", "Colours"], ["white", "White"], ["apple", "Bad Apple"]]
                Rectangle {
                    objectName: modelData[0]
                    property bool on: plane.now === index + 1
                    width: (tiles.width - (tiles.columns - 1) * tiles.spacing) / tiles.columns; height: width * 0.75 + 34
                    radius: 10; color: on ? "#1a73cc" : touch.pressed ? "#3a4652" : "#27313b"; opacity: plane.drives ? 0.4 : 1
                    Image {
                        x: 5; y: 5; width: parent.width - 10; height: parent.height - 44; smooth: true
                        source: "pictures/" + modelData[0] + ".png"
                    }
                    Text { anchors.bottom: parent.bottom; anchors.bottomMargin: 6; width: parent.width; horizontalAlignment: Text.AlignHCenter; text: modelData[1]; color: "white"; font.pixelSize: 23; font.bold: true }
                    MouseArea { id: touch; anchors.fill: parent; enabled: !plane.drives; onClicked: plane.asked(index + 1) }
                }
            }
        }
    }
}
