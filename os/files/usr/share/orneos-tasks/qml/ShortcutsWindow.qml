// Every key of Tâches.
import QtQuick
import QtQuick.Layouts
import "components"

Win {
    title: app.words.shortcuts
    width: Math.min(760, parent ? parent.width - 32 : 760)
    KeysList { Layout.fillWidth: true; Layout.preferredHeight: implicitHeight }
}
