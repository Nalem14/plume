// The window of Notes: the view (NotesView.qml), its size kept. Opened by Meta+N alone, it stays hidden behind
// the quick note; closed while the quick note is open, it only hides.
import QtQuick
import QtQuick.Controls
import QtQuick.Window

ApplicationWindow {
    id: window
    // the tooltips are one shared text: plain, like every other (a name or a subject with HTML would load its pictures)
    Item { Component.onCompleted: ToolTip.toolTip.contentItem.textFormat = Text.PlainText }
    width: app.windowSize.width
    height: app.windowSize.height
    minimumWidth: 760
    minimumHeight: 500
    visible: !startQuick
    title: app.t.app_name
    color: theme.c.chrome
    font.family: "Schibsted Grotesk"
    font.pixelSize: 14

    onClosing: close => {
        view.flush()
        app.saveWindow(width, height)
        if (view.quickNoteOpen) {
            close.accepted = false
            window.hide()
        }
    }

    NotesView {
        id: view
        objectName: "view"
        anchors.fill: parent
        anchors.rightMargin: beside.visible && !beside.over ? beside.width : 0
        beside: ornisBeside.shown
        covered: beside.visible && beside.over ? beside.width : 0
        onRaiseWanted: {
            if (!window.visible) window.show()
            if (window.visibility === Window.Minimized) window.showNormal()
            window.raise()
            window.requestActivate()
        }
        onQuickClosed: if (!window.visible) Qt.quit()
    }

    // the one Ornis, beside the notes (Ctrl+J): its own panel (side.py), over the page on half a screen
    Item {
        id: beside
        objectName: "beside"
        property var panel: null          // (« view » is the id of the page above)
        readonly property bool over: window.width < 1100
        anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
        width: Math.round(Math.max(340, Math.min(460, window.width * 0.3)))
        visible: ornisBeside.shown
        onVisibleChanged: {
            if (panel || !visible) return
            panel = ornisBeside.mount(beside)
            if (!panel) return
            panel.anchors.fill = beside
            panel.closeRequested.connect(() => ornisBeside.show(false))
            panel.expandRequested.connect(() => ornisBeside.expand())
            if (panel.chatLeft) panel.chatLeft.connect(() => { if (beside.over) ornisBeside.show(false) })
            Qt.callLater(panel.focusInput)
        }
        Connections { target: lender; function onClosed() { ornisBeside.show(false) } }
    }
}
