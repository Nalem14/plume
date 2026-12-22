// Ornis modal card: title, content, then the footer buttons (right-aligned, primary last). With a tint (the
// app's family), a short band fades along its top edge, as on the cards of the app.
// guard: true, where one writes: a click beside or Escape, once something was typed, asks first (in the footer)
// instead of losing it. What counts is state(): by default the text of its fields, or what the dialog says.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts

Popup {
    id: dialog
    property string title
    property color tint: "transparent"
    default property alias content: body.data
    property alias footer: footerRow.data
    readonly property var c: theme.c

    parent: Overlay.overlay
    anchors.centerIn: parent
    modal: true
    focus: true
    padding: 0
    closePolicy: guard ? Popup.NoAutoClose : Popup.CloseOnEscape | Popup.CloseOnPressOutside
    property bool guard: false
    property bool asking: false          // « Modifications non enregistrées »: shown instead of the buttons
    property string asOpened
    function typed() {
        const found = []
        const walk = item => {
            for (const child of item.children) {
                if (child.cursorPosition !== undefined && child.readOnly === false && String(child.text) !== "")
                    found.push(String(child.text))
                else
                    walk(child)
            }
        }
        walk(body)
        return found.length ? JSON.stringify(found) : ""
    }
    function state() { return typed() }
    function remember() { asOpened = state(); asking = false }
    function leave() {
        const now = state()
        if (now === "" || now === asOpened) close()
        else asking = true
    }
    onOpened: if (guard) remember()
    onClosed: asking = false
    width: Math.min(560, parent ? parent.width - 48 : 560)
    height: Math.min(implicitHeight, parent ? parent.height - 48 : implicitHeight)

    Overlay.modal: Rectangle { color: dialog.c.scrim }
    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 140; easing.type: Easing.OutCubic }
            NumberAnimation { property: "scale"; from: 0.98; to: 1; duration: 140; easing.type: Easing.OutCubic }
        }
    }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 100 } }

    background: Item {
        // guard: the clicks beside (Overlay.pressed also says those inside)
        MouseArea {
            enabled: dialog.guard && dialog.opened
            x: -dialog.x; y: -dialog.y
            width: dialog.parent ? dialog.parent.width : 0; height: dialog.parent ? dialog.parent.height : 0
            onPressed: dialog.leave()
        }
        MouseArea { anchors.fill: parent; enabled: dialog.guard }        // the card itself, between its fields
        RectangularShadow { anchors.fill: card; radius: card.radius; blur: 40; offset.y: 16; color: dialog.c.shadow }
        Rectangle { id: card; anchors.fill: parent; radius: 12; color: dialog.c.overlay; border.width: 1; border.color: dialog.c.overlayLine }
        Rectangle {
            visible: dialog.tint.a > 0
            x: 18; width: Math.min(card.width - 36, 240); height: 3; radius: 1.5
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: dialog.tint }
                GradientStop { position: 1; color: Qt.alpha(dialog.tint, 0) }
            }
        }
    }

    contentItem: ColumnLayout {
        spacing: 0
        focus: true
        // guard: Escape, when no field, list or menu inside took it
        Keys.onEscapePressed: event => {
            if (!dialog.guard) { event.accepted = false; return }
            dialog.asking ? dialog.asking = false : dialog.leave()
        }
        Text { textFormat: Text.PlainText;
            visible: dialog.title !== ""
            Layout.fillWidth: true
            Layout.margins: 22; Layout.bottomMargin: 6
            text: dialog.title
            font.family: "Schibsted Grotesk"; font.pixelSize: 18; font.weight: Font.DemiBold
            color: dialog.c.text
            wrapMode: Text.WordWrap
        }
        ScrollView {
            id: scroller
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: body.implicitHeight + 32
            contentWidth: availableWidth
            // the margins too: without them, scrolled to the end, the last line stays cut under the edge
            contentHeight: body.implicitHeight + 32
            clip: true
            // a long dialog shows that it scrolls
            ScrollBar.vertical.policy: body.implicitHeight + 32 > scroller.height + 1 ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
            ColumnLayout {
                id: body
                width: scroller.availableWidth - 44
                x: 22; y: 12
                spacing: 12
            }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: dialog.c.hairline; visible: footerRow.children.length > 0 }
        RowLayout {
            visible: dialog.asking
            Layout.fillWidth: true
            Layout.margins: 14; Layout.leftMargin: 22; Layout.rightMargin: 16
            spacing: 8
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: dialog.asking ? app.t.leave_text : ""
                wrapMode: Text.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold
                color: dialog.c.text
                Accessible.role: Accessible.AlertMessage
                Accessible.name: text
            }
            OButton { text: dialog.asking ? app.t.leave_discard : ""; onClicked: dialog.close() }
            OButton { kind: "primary"; text: dialog.asking ? app.t.leave_stay : ""; onClicked: dialog.asking = false }
        }
        RowLayout {
            id: footerRow
            visible: children.length > 0 && !dialog.asking
            Layout.fillWidth: true
            Layout.margins: 14; Layout.leftMargin: 22; Layout.rightMargin: 16
            spacing: 8
        }
    }
}
