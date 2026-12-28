// The place of an event: my address (Réglages), then the places already used, as one types. ↓ ↑ then Entrée, or a click.
import QtQuick
import QtQuick.Controls
import "../components"
import "words.js" as W

OTextField {
    id: field
    property int picked: -1
    property bool hushed: false              // just chosen, or closed with Échap
    readonly property var hits: activeFocus && !hushed ? agenda.web.places(text) : []
    function take(place) { text = place; hushed = true }
    onTextEdited: { hushed = false; picked = -1 }
    onActiveFocusChanged: { if (activeFocus) hushed = false; picked = -1 }
    onHitsChanged: picked = -1
    Keys.onDownPressed: event => { if (hits.length) picked = Math.min(hits.length - 1, picked + 1); else event.accepted = false }
    Keys.onUpPressed: event => { if (hits.length) picked = Math.max(-1, picked - 1); else event.accepted = false }
    Keys.onReturnPressed: event => { if (picked >= 0 && hits.length) take(hits[picked]); else event.accepted = false }
    Keys.onEscapePressed: event => { if (hits.length) hushed = true; else event.accepted = false }
    Popup {
        y: field.height + 4
        width: field.width
        visible: field.hits.length > 0
        padding: 4
        closePolicy: Popup.NoAutoClose
        background: Rectangle { radius: 10; color: theme.c.overlay; border.width: 1; border.color: theme.c.overlayLine }
        contentItem: Column {
            Repeater {
                model: field.hits
                AbstractButton {
                    id: hit
                    required property string modelData
                    required property int index
                    width: field.width - 8; height: 34
                    focusPolicy: Qt.NoFocus
                    hoverEnabled: true
                    Accessible.name: modelData
                    onClicked: field.take(modelData)
                    background: Rectangle { radius: 6; color: hit.hovered || hit.index === field.picked ? theme.c.hover : "transparent" }
                    contentItem: Row {
                        spacing: 10; leftPadding: 8
                        Icon { anchors.verticalCenter: parent.verticalCenter; name: hit.modelData === agenda.web.prefs.place ? "home" : "pin"; size: 15; color: theme.c.muted }
                        Txt { anchors.verticalCenter: parent.verticalCenter; width: hit.width - 44; wrapMode: Text.NoWrap; elide: Text.ElideRight; text: hit.modelData }
                    }
                }
            }
        }
    }
}
