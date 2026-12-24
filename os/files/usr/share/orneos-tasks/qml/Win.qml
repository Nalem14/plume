// A window of Tâches: its card, what it was asked with (d), gone from memory once closed.
import QtQuick
import "components"

ODialog {
    id: w
    property var d: ({})
    readonly property bool narrow_: width < 440
    tint: theme.c.famOrganize
    onClosed: { win.takeFocus(); gone.start() }
    Timer { id: gone; interval: 400; onTriggered: w.destroy() }
}
