// One short line at the bottom of the window (sync problems, sending, imports), with an optional action
// ("Undo"), and a second one that refuses. Gone after a few seconds, later for a long text; the pointer on it keeps it there while one reads.
// A line that can still be undone is never replaced by a plain one: the plain one comes above it. Ctrl+Z does
// what « Annuler » says, unless a text is being written (or undoKeys: false, a view that has its own Ctrl+Z).
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import "keys.js" as KeyNames

Item {
    id: toast
    readonly property var c: theme.c
    property bool undoKeys: true
    // the last line shown (tests, and callers that look)
    property string message
    property string actionText
    readonly property var action: withAction.fn
    readonly property bool shown: withAction.shown || plain.shown

    function show(text, label, fn, seconds, other, otherFn) {
        text = String(text || "")
        message = text
        actionText = label || ""
        const line = label ? withAction : plain
        line.say(text, label || "", fn || null, seconds || Math.min(12, Math.max(5, text.length / 14)), label && other || "", otherFn || null)
    }
    // « Enregistrement… » leaves when what it announced is there: only if it is still the line shown
    function drop(text) { if (plain.shown && plain.text === text) plain.close() }
    function hide() { withAction.close(); plain.close() }

    anchors.horizontalCenter: parent.horizontalCenter
    anchors.bottom: parent.bottom
    anchors.bottomMargin: 24
    width: Math.min(660, parent.width - 32)
    height: Math.max(withAction.height, plain.height)
    z: 50

    // a text being written has its own Ctrl+Z
    readonly property Item writing: {
        const it = toast.Window.activeFocusItem
        return it && it.cursorPosition !== undefined ? it : null
    }
    Shortcut {
        enabled: toast.visible && toast.undoKeys && withAction.undoes && !toast.writing
        sequences: [StandardKey.Undo]
        onActivated: withAction.run()
    }

    component Line: Item {
        id: line
        property string text
        property string label
        property var fn: null
        property string other
        property var otherFn: null
        property bool shown: false
        property real lift: 0
        readonly property bool undoes: shown && label !== "" && label === app.t.undo
        function say(what, label_, fn_, seconds, other_, otherFn_) {
            text = what; label = label_; fn = fn_; other = other_; otherFn = otherFn_
            timer.interval = seconds * 1000
            shown = true
            if (!(over.hovered && label === "")) timer.restart()
        }
        function close() { shown = false; timer.stop() }
        function run(second) { const f = second === true ? otherFn : fn; close(); if (f) f() }

        anchors.horizontalCenter: parent.horizontalCenter
        width: row.implicitWidth + 40
        height: Math.max(46, words.implicitHeight + 24)
        y: toast.height - height - lift + (shown ? 0 : 84)
        visible: shown || opacity > 0
        opacity: shown ? 1 : 0
        Behavior on y { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
        Behavior on opacity { NumberAnimation { duration: 160 } }
        Accessible.role: Accessible.AlertMessage
        Accessible.name: text
        onShownChanged: if (shown) Accessible.announce(text)

        Timer { id: timer; onTriggered: line.shown = false }

        RectangularShadow { anchors.fill: card; radius: card.radius; blur: 24; offset.y: 8; color: toast.c.shadow }
        Rectangle {
            id: card
            anchors.fill: parent
            radius: 8
            color: theme.dark ? "#E8ECF3" : "#0F2440"
            MouseArea { anchors.fill: parent; onClicked: line.close() }
            // read at one's pace; what can be undone keeps its own time, the change leaves then
            HoverHandler {
                id: over
                onHoveredChanged: if (line.shown && line.label === "") { if (hovered) timer.stop(); else { timer.interval = 2500; timer.restart() } }
            }
            Row {
                id: row
                anchors.centerIn: parent
                spacing: 16
                Text {
                    id: words
                    textFormat: Text.PlainText
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.ceil(Math.min(implicitWidth, toast.width - 40 - (act.visible ? act.width + row.spacing : 0) - (no.visible ? no.width + row.spacing : 0)))
                    text: line.text
                    wrapMode: Text.Wrap
                    maximumLineCount: 3
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                    color: theme.dark ? "#0A1424" : "#FFFFFF"
                }
                AbstractButton {
                    id: act
                    visible: line.label !== ""
                    anchors.verticalCenter: parent.verticalCenter
                    implicitWidth: actRow.implicitWidth + 16; implicitHeight: 30
                    hoverEnabled: true
                    focusPolicy: Qt.TabFocus
                    Accessible.name: line.label
                    onClicked: line.run()
                    background: Rectangle {
                        radius: 6; color: act.hovered ? (theme.dark ? "#C9D3EC" : "#1E3A66") : "transparent"
                        border.width: act.visualFocus ? 2 : 0; border.color: toast.c.saffron
                    }
                    contentItem: Item {
                        implicitWidth: actRow.implicitWidth; implicitHeight: actRow.implicitHeight
                        Row {
                            id: actRow
                            anchors.centerIn: parent
                            spacing: 8
                            Text {
                                textFormat: Text.PlainText
                                anchors.verticalCenter: parent.verticalCenter
                                text: line.label
                                font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold
                                color: theme.dark ? "#002FA7" : "#F0A202"
                            }
                            Text {
                                textFormat: Text.PlainText
                                anchors.verticalCenter: parent.verticalCenter
                                visible: line.undoes && !toast.writing
                                text: KeyNames.keys("Ctrl+Z")
                                font.family: "JetBrains Mono"; font.pixelSize: 11
                                color: theme.dark ? "#3D4C66" : "#C9D3EC"
                            }
                        }
                    }
                }
                AbstractButton {
                    id: no
                    visible: line.other !== ""
                    anchors.verticalCenter: parent.verticalCenter
                    implicitWidth: noText.implicitWidth + 16; implicitHeight: 30
                    hoverEnabled: true
                    focusPolicy: Qt.TabFocus
                    Accessible.name: line.other
                    onClicked: line.run(true)
                    background: Rectangle {
                        radius: 6; color: no.hovered ? (theme.dark ? "#C9D3EC" : "#1E3A66") : "transparent"
                        border.width: no.visualFocus ? 2 : 0; border.color: toast.c.saffron
                    }
                    contentItem: Text {
                        id: noText
                        textFormat: Text.PlainText
                        text: line.other
                        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        font.family: "Schibsted Grotesk"; font.pixelSize: 14
                        color: theme.dark ? "#3D4C66" : "#C9D3EC"
                    }
                }
            }
        }
    }
    Line { id: withAction }
    Line { id: plain; lift: withAction.shown ? withAction.height + 8 : 0 }
}
