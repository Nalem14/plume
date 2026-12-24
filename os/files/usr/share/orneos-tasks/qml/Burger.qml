// The lists, when the window is too narrow to keep them beside the page.
import QtQuick

IconBtn { visible: win.narrow; size: 38; iconName: "sidebar"; tip: app.words.lists; onClicked: win.drawer = true }
