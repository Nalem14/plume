// A time: type it ("9", "14h", "9h30", "14:15", "1430", "2:30 pm") or pick one every 15 minutes; ↑ ↓ move by 15.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects

TextField {
    id: field
    property string value: "09:00"
    readonly property var c: theme.c
    readonly property var steps: {
        const out = []
        for (let m = 0; m < 24 * 60; m += 15)
            out.push(String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0"))
        return out
    }

    function normalize(text) {
        const typed = String(text).trim().toLowerCase().replace(/\s*(uhr|heures?)$/, "h")
        const m = typed.match(/^(\d{1,2})(?:\s*[:h.,\s]\s*(\d{1,2})?)?\s*(?:min)?\s*([ap])?\.?m?\.?$/)
                  || typed.match(/^(\d{1,2})(\d{2})()$/)
        if (!m)
            return value
        let h = parseInt(m[1])
        const mi = parseInt(m[2] || "0")
        if (m[3] && h <= 12)
            h = h % 12 + (m[3] === "p" ? 12 : 0)
        if (h > 23 || mi > 59)              // « 25:00 » is no time: what was there stays
            return value
        return String(h).padStart(2, "0") + ":" + String(mi).padStart(2, "0")
    }

    implicitHeight: 38
    implicitWidth: 92
    text: value
    horizontalAlignment: Text.AlignHCenter
    font.family: "JetBrains Mono"; font.pixelSize: 14
    color: c.text
    selectByMouse: true
    // what is typed counts even when the field is still the one in use (Ctrl+Entrée in the event's editor)
    function commit() { value = normalize(text); text = value }
    function step(by) {
        commit()
        const parts = value.split(":"), at = parseInt(parts[0]) * 60 + parseInt(parts[1])
        const to = by > 0 ? Math.floor(at / 15) * 15 + 15 : Math.ceil(at / 15) * 15 - 15
        value = steps[(to / 15 + steps.length) % steps.length]
        list.reach()
        selectAll()
    }
    onActiveFocusChanged: if (activeFocus) { list.open(); selectAll() } else { commit(); list.close() }
    onAccepted: { commit(); list.close() }
    Keys.onUpPressed: step(-1)
    Keys.onDownPressed: step(1)
    onValueChanged: text = value

    background: Rectangle {
        radius: 6
        color: field.c.field
        border.width: field.activeFocus ? 2 : 1
        border.color: field.activeFocus ? field.c.action : field.c.line
    }

    Popup {
        id: list
        y: field.height + 4
        width: field.width
        height: 220
        padding: 4
        function reach() {
            const parts = field.value.split(":")
            view.positionViewAtIndex(Math.max(0, parseInt(parts[0]) * 4 + Math.floor(parseInt(parts[1]) / 15) - 2), ListView.Beginning)
        }
        onAboutToShow: Qt.callLater(reach)
        background: Item {
            RectangularShadow { anchors.fill: card; radius: 10; blur: 24; offset.y: 8; color: field.c.shadow }
            Rectangle { id: card; anchors.fill: parent; radius: 10; color: field.c.overlay; border.width: 1; border.color: field.c.overlayLine }
        }
        contentItem: ListView {
            id: view
            clip: true
            model: field.steps
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            delegate: AbstractButton {
                id: step
                required property string modelData
                width: view.width; height: 30
                hoverEnabled: true
                focusPolicy: Qt.NoFocus          // the field keeps the keyboard: losing it would close the list under the click
                onClicked: { field.value = modelData; field.text = modelData; list.close(); field.focus = false }
                background: Rectangle { radius: 6; color: step.modelData === field.value ? field.c.tint : step.hovered ? field.c.hover : "transparent" }
                contentItem: Text {
                    textFormat: Text.PlainText
                    text: step.modelData
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    font.family: "JetBrains Mono"; font.pixelSize: 13
                    color: field.c.text
                }
            }
        }
    }
}
