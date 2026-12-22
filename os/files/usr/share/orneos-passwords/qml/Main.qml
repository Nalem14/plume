// The window of Mots de passe: the view (PasswordsView.qml), its size kept.
import QtQuick
import QtQuick.Controls
import QtQuick.Window

ApplicationWindow {
    id: window
    // the tooltips are one shared text: plain, like every other (a name or a subject with HTML would load its pictures)
    Item { Component.onCompleted: ToolTip.toolTip.contentItem.textFormat = Text.PlainText }
    width: app.windowSize.width
    height: app.windowSize.height
    minimumWidth: 820
    minimumHeight: 540
    visible: true
    title: app.t.app_name
    color: theme.c.chrome
    font.family: "Schibsted Grotesk"
    font.pixelSize: 14

    property bool leaving: false
    onClosing: close => {
        if (!leaving && !view.canLeave(() => { window.leaving = true; window.close() })) {
            close.accepted = false
            return
        }
        leaving = false
        app.saveWindow(width, height)
        app.windowClosed()
    }

    PasswordsView {
        id: view
        objectName: "view"
        anchors.fill: parent
        onRaiseWanted: {
            if (!window.visible) window.show()
            if (window.visibility === Window.Minimized) window.showNormal()
            window.raise()
            window.requestActivate()
        }
    }
}
