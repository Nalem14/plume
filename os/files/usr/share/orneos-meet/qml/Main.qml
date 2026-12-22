// The window of Meet: the view (MeetView.qml), its size kept. Closing it keeps the app in the session (calls
// ring, messages notify); a call goes on behind, the dock's pin brings it back.
import QtQuick
import QtQuick.Controls
import QtQuick.Window

ApplicationWindow {
    id: window
    // the tooltips are one shared text: plain, like every other (a name or a subject with HTML would load its pictures)
    Item { Component.onCompleted: ToolTip.toolTip.contentItem.textFormat = Text.PlainText }
    width: app.windowSize.width
    height: app.windowSize.height
    minimumWidth: 720
    minimumHeight: 480
    visible: true
    title: calls.active ? calls.name + " · " + app.t.app_name : app.t.app_name
    color: theme.c.chrome
    font.family: "Schibsted Grotesk"
    font.pixelSize: 14

    onClosing: close => {
        if (window.visibility === Window.Windowed) app.saveWindow(width, height)
        close.accepted = false
        window.hide()
    }

    MeetView {
        id: view
        objectName: "view"
        anchors.fill: parent
        onRaiseWanted: {
            if (!window.visible) window.show()
            if (window.visibility === Window.Minimized) window.showNormal()
            window.raise()
            window.requestActivate()
        }
        onCloseWanted: window.close()
        property int before: Window.Windowed
        onFullScreenWanted: on => {
            if (on) { if (window.visibility !== Window.FullScreen) before = window.visibility; window.showFullScreen() }
            else if (before === Window.Maximized) window.showMaximized()
            else window.showNormal()
        }
    }
}
