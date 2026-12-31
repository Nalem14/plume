// The rail of Plume (Windows, macOS, Linux outside Orneos OS): quiet, in the window colour. Only the open module
// takes its family's colour (its glyph and the band on its edge, as on the widgets); the counts stay saffron.
// The brand is spent in one place: docs/REFONTE-ORNIS.md.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: rail
    readonly property var c: theme.c
    objectName: "rail"
    implicitWidth: 76
    color: c.railBg                     // a step darker than the columns of the modules, as the web's rail
    signal appsRequested()
    signal linkDropped(string targetModule, var items)
    // {module: its family's colour}, from the one list of apps (design/apps/catalogue.json), as the Apps panel
    readonly property var families: {
        const out = { ornis: c.famCommunicate }
        for (const a of apps.all) if (a.module) out[a.module] = c["fam" + a.family.charAt(0).toUpperCase() + a.family.slice(1)]
        return out
    }
    // a module of the grid in front (the Photothèque): the Apps button holds its place, in its colour
    readonly property var gridModule: (suite.grid || []).find(g => g.key === plume.module) || null

    // a low window: the buttons draw closer rather than slip under « Applications »
    readonly property int count: 3 + ["meet", "notes", "tasks", "passwords", "ornis"].filter(m => plume.modules.indexOf(m) >= 0).length
    readonly property real room: (height - 14 - 38 - 14 - 48 - 12) / count
    readonly property int gap: room >= 66 ? 6 : 2
    readonly property int buttonHeight: Math.max(44, Math.min(58, Math.floor(room - gap)))

    Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: rail.c.hairline }

    component RailButton: AbstractButton {
        id: rb
        property string module
        property string iconName
        property int badge: 0
        property bool live: false        // Meet: a call goes on (a green dot that breathes)
        readonly property bool active: plume.module === module
        readonly property color tint: rail.families[module] || rail.c.action
        width: 62; height: rail.buttonHeight
        anchors.horizontalCenter: parent.horizontalCenter
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: text
        onClicked: plume.setModule(module)
        background: Rectangle {
            radius: 9
            color: rbDrop.containsDrag ? rail.c.tint : rb.active ? rail.c.card : rb.hovered ? rail.c.hover : "transparent"
            border.width: rbDrop.containsDrag ? 1.5 : 0
            border.color: rb.tint
            Behavior on color { ColorAnimation { duration: 120 } }
            Band {
                visible: rb.active
                x: -7
                anchors { top: parent.top; bottom: parent.bottom; topMargin: rail.buttonHeight * 0.2; bottomMargin: rail.buttonHeight * 0.2 }
                radius: 1.5
                color: rb.tint
            }
        }
        DropArea {
            id: rbDrop
            anchors.fill: parent
            keys: ["application/x-orneos-link"]
            enabled: ["mail", "calendar", "tasks", "notes", "meet"].indexOf(rb.module) >= 0
            onDropped: drop => {
                if (drop.formats.indexOf("application/x-orneos-link") < 0) return
                let items = []
                try { items = JSON.parse(drop.getDataAsString("application/x-orneos-link")) } catch (e) {}
                if (items.length) {
                    drop.acceptProposedAction()
                    rail.linkDropped(rb.module, items)
                }
            }
        }
        contentItem: Item {
            Icon {
                id: glyph
                anchors.horizontalCenter: parent.horizontalCenter
                y: Math.round((rail.buttonHeight - 40) / 2)
                name: rb.iconName
                size: 22
                hovered: rb.hovered
                color: rb.active ? rb.tint : rail.c.muted
            }
            Rectangle {                  // a call goes on: green, it breathes (the count waits)
                visible: rb.live
                x: glyph.x + 17; y: glyph.y - 4
                width: 11; height: 11; radius: 5.5
                color: "#2F9E7E"
                border.width: 2; border.color: rail.c.chrome
                SequentialAnimation on opacity { running: rb.live; loops: Animation.Infinite
                    NumberAnimation { to: 0.4; duration: 900 } NumberAnimation { to: 1; duration: 900 } }
            }
            Rectangle {                  // saffron count, like the dock
                visible: rb.badge > 0 && !rb.live
                x: glyph.x + 15; y: glyph.y - 7
                height: 18; radius: 9
                width: Math.max(18, count.implicitWidth + 9)
                color: rail.c.saffron
                Text {
                    id: count
                    textFormat: Text.PlainText
                    anchors.centerIn: parent
                    text: rb.badge > 99 ? "99+" : rb.badge
                    font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Medium
                    color: rail.c.saffronText
                }
            }
            Text {
                textFormat: Text.PlainText
                anchors.horizontalCenter: parent.horizontalCenter
                y: glyph.y + 26
                width: rb.width - 4
                horizontalAlignment: Text.AlignHCenter
                fontSizeMode: Text.HorizontalFit      // a long name (German) shrinks rather than spill out
                minimumPixelSize: 10
                text: rb.text
                font.family: "Schibsted Grotesk"; font.pixelSize: 11
                font.weight: rb.active ? Font.DemiBold : Font.Medium
                color: rb.active ? rail.c.text : rail.c.muted
            }
            Rectangle {
                anchors.fill: parent; anchors.margins: -2
                radius: 9; color: "transparent"
                border.width: 2; border.color: rail.c.saffron
                visible: rb.visualFocus
            }
        }
    }

    Column {
        anchors.top: parent.top
        anchors.topMargin: 14
        width: parent.width
        spacing: rail.gap

        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            width: 38; height: 38; radius: 10
            color: rail.c.famCommunicate
            Icon { anchors.centerIn: parent; name: "plume"; size: 22; color: "#FFFFFF" }
        }
        Item { width: 1; height: rail.gap === 6 ? 12 : 4 }
        RailButton { module: "mail"; iconName: "mail-app"; text: plume.t.mail; badge: mail.state === "ready" ? mail.inboxUnseen : plume.unread }
        RailButton { module: "calendar"; iconName: "agenda"; text: plume.t.calendar; badge: agenda.pending }
        RailButton { module: "contacts"; iconName: "contacts"; text: plume.t.contacts }
        RailButton { visible: plume.modules.indexOf(module) >= 0; module: "meet"; iconName: "meet"; text: plume.t.meet; badge: suite.badges.meet || 0
                     live: !!suite.call.active
                     ToolTip.visible: live && hovered; ToolTip.delay: 300
                     ToolTip.text: (suite.call.label + " · " + suite.call.name).replace(/&/g, "&amp;").replace(/</g, "&lt;")
                     Accessible.description: live ? suite.call.label + " · " + suite.call.name : "" }
        RailButton { visible: plume.modules.indexOf(module) >= 0; module: "notes"; iconName: "notes-app"; text: plume.t.notes }
        RailButton { visible: plume.modules.indexOf(module) >= 0; module: "tasks"; iconName: "checklist"; text: plume.t.tasks; badge: suite.badges.tasks || 0 }
        RailButton { visible: plume.modules.indexOf(module) >= 0; module: "passwords"; iconName: "key"; text: plume.t.passwords_rail; Accessible.name: plume.t.passwords }
        RailButton { visible: plume.modules.indexOf(module) >= 0; module: "ornis"; iconName: "ornis"; text: plume.t.ornis; badge: suite.badges.ornis || 0 }
    }

    // the other apps of the cloud, in the browser (signed in)
    AbstractButton {
        id: appsButton
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 14
        anchors.horizontalCenter: parent.horizontalCenter
        width: 48; height: 48
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: rail.gridModule ? plume.t.apps + " · " + rail.gridModule.name : plume.t.apps
        ToolTip.visible: hovered
        ToolTip.delay: 600
        ToolTip.text: rail.gridModule ? plume.t.apps + " · " + rail.gridModule.name : plume.t.apps
        onClicked: rail.appsRequested()
        background: Rectangle {
            radius: 9
            color: rail.gridModule ? rail.c.card : appsButton.hovered ? rail.c.hover : "transparent"
            border.width: appsButton.visualFocus ? 2 : 0
            border.color: rail.c.saffron
            Band {
                visible: !!rail.gridModule
                x: -14
                anchors { top: parent.top; bottom: parent.bottom; topMargin: 10; bottomMargin: 10 }
                radius: 1.5
                color: rail.families[plume.module] || rail.c.action
            }
        }
        contentItem: Item {
            Icon { anchors.centerIn: parent; name: rail.gridModule ? rail.gridModule.glyph : "apps"; size: 22
                   color: rail.gridModule ? (rail.families[plume.module] || rail.c.action) : appsButton.hovered ? rail.c.text : rail.c.muted }
        }
    }
}
