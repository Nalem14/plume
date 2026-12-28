// Choosing someone: a name or an address typed, the people known below. Entrée takes the first one, or the address typed.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "words.js" as W

Popup {
    id: pick
    readonly property var c: theme.c
    property var without: []                 // addresses already there
    signal picked(string email, string name)
    readonly property var hits: field.text.trim() ? people.suggest(field.text).filter(p => without.indexOf(p.email.toLowerCase()) < 0).slice(0, 8) : []
    function take(email, name) { picked(email.toLowerCase(), name || ""); field.text = ""; field.forceActiveFocus() }
    width: 320; padding: 10
    margins: 8
    focus: true
    onOpened: { field.text = ""; field.forceActiveFocus() }
    background: Rectangle { radius: 12; color: pick.c.overlay; border.width: 1; border.color: pick.c.overlayLine }
    contentItem: ColumnLayout {
        spacing: 4
        OTextField {
            id: field
            objectName: "peoplePick"
            Layout.fillWidth: true
            iconName: "people"
            placeholderText: W.t("invitePh")
            Accessible.name: placeholderText
            onAccepted: {
                const typed = text.trim().match(/^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]{2,}$/)
                if (pick.hits.length) pick.take(pick.hits[0].email, pick.hits[0].name)
                else if (typed) pick.take(typed[0], "")
                else if (!text.trim()) pick.close()
            }
        }
        Repeater {
            model: pick.hits
            AbstractButton {
                id: hit
                required property var modelData
                Layout.fillWidth: true
                implicitHeight: 44
                hoverEnabled: true
                Accessible.name: (modelData.name || "") + " " + modelData.email
                onClicked: pick.take(modelData.email, modelData.name)
                background: Rectangle { radius: 8; color: hit.hovered || hit.visualFocus ? pick.c.hover : "transparent" }
                contentItem: RowLayout {
                    spacing: 10
                    Face { Layout.leftMargin: 6; name: hit.modelData.name || ""; email: hit.modelData.email; size: 28 }
                    Column {
                        Layout.fillWidth: true
                        Text { textFormat: Text.PlainText; width: parent.width; elide: Text.ElideRight; text: hit.modelData.name || hit.modelData.email; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: pick.c.text }
                        Text { textFormat: Text.PlainText; width: parent.width; elide: Text.ElideRight; visible: !!hit.modelData.name; text: hit.modelData.email; font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: pick.c.muted }
                    }
                }
            }
        }
        Text {
            textFormat: Text.PlainText
            Layout.margins: 6
            visible: field.text.trim().length > 1 && pick.hits.length === 0 && field.text.indexOf("@") < 0
            text: W.t("nobodyFound")
            font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: pick.c.muted
        }
    }
}
