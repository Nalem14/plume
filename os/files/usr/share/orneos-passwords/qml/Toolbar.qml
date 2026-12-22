// Above the list and the entry: where one is, large; offline, when the vault dates from; then the actions
// (generator, lock, a new entry). The account and the settings live at the foot of the side column.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Rectangle {
    id: bar
    readonly property var c: theme.c
    signal newRequested()
    signal settingsRequested()
    signal generatorRequested()

    implicitHeight: 64
    color: "transparent"

    signal opened(string category)
    // sent in a blink, usually: the line only shows when it lasts
    readonly property bool sending: vault.online && vault.syncing && vault.pending > 0
    property bool slow: false
    onSendingChanged: { slow = false; if (sending) slowly.restart(); else slowly.stop() }
    Timer { id: slowly; interval: 700; onTriggered: bar.slow = true }

    readonly property string heading: {
        if (vault.query !== "")
            return app.t.results
        const cat = vault.category
        if (cat.indexOf("folder:") === 0) {
            const f = vault.folders.find(x => "folder:" + x.id === cat)
            return f ? f.label : app.t.cat_all
        }
        if (cat.indexOf("tag:") === 0) {
            const g = vault.tags.find(x => "tag:" + x.id === cat)
            return g ? g.label : app.t.cat_all
        }
        return app.t["cat_" + cat] || app.t.cat_all
    }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 18
        anchors.rightMargin: 14
        spacing: 10

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0
            // in a subfolder: the folders above it, each one a click away
            Row {
                id: trail
                visible: vault.query === "" && vault.crumbs.length > 1
                Layout.fillWidth: true
                clip: true
                spacing: 4
                Repeater {
                    model: vault.crumbs.slice(0, -1)
                    AbstractButton {
                        id: crumb
                        required property var modelData
                        hoverEnabled: true
                        onClicked: bar.opened("folder:" + modelData.id)
                        Accessible.name: modelData.label
                        contentItem: Text {
                            text: crumb.modelData.label + "  ›"
                            textFormat: Text.PlainText
                            width: Math.min(implicitWidth, 160); elide: Text.ElideMiddle
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13
                            color: crumb.hovered || crumb.visualFocus ? bar.c.accent : bar.c.muted
                        }
                    }
                }
            }
            Text {
                Layout.fillWidth: true
                text: bar.heading
                textFormat: Text.PlainText
                elide: Text.ElideRight
                font.family: "Schibsted Grotesk"; font.pixelSize: trail.visible ? 21 : 24; font.weight: Font.Bold; font.letterSpacing: -0.4
                color: bar.c.text
                Accessible.role: Accessible.Heading
            }
        }

        // a refresh asked by hand, or changes still going up after a moment
        Row {
            visible: vault.refreshing || (bar.sending && bar.slow)
            spacing: 6
            Icon {
                anchors.verticalCenter: parent.verticalCenter
                name: "refresh"; size: 14; color: bar.c.muted
                RotationAnimation on rotation { running: parent.visible; from: 0; to: 360; duration: 1100; loops: Animation.Infinite }
            }
            Text {
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                text: vault.refreshing ? app.t.refreshing : app.plural("sending", vault.pending)
                font.family: "JetBrains Mono"; font.pixelSize: 12
                color: bar.c.muted
            }
        }

        // offline, with what waits to go up (a click tries again)
        AbstractButton {
            id: status
            visible: !vault.online
            implicitHeight: 22
            implicitWidth: statusRow.implicitWidth + 12
            hoverEnabled: true
            onClicked: vault.refresh()
            Accessible.name: statusText.text
            background: Rectangle {
                radius: 5
                color: !vault.online ? bar.c.saffronTint : (status.hovered ? bar.c.hover : "transparent")
            }
            contentItem: Row {
                id: statusRow
                spacing: 5
                anchors.centerIn: parent
                Icon {
                    id: statusIcon
                    anchors.verticalCenter: parent.verticalCenter
                    name: !vault.online ? "offline" : "cloud"
                    size: 13
                    color: !vault.online ? bar.c.saffronInk : bar.c.muted
                }
                Text {
                    id: statusText
                    textFormat: Text.PlainText
                    anchors.verticalCenter: parent.verticalCenter
                    text: (vault.pending > 0 ? app.t.offline_pending.replace("%1", vault.pending) : app.t.offline)
                          + (vault.syncedAt ? " · " + app.t.synced_at.replace("%1", app.ago(vault.syncedAt)) : "")
                    font.family: "JetBrains Mono"; font.pixelSize: 12
                    color: !vault.online ? bar.c.saffronInk : bar.c.muted
                }
            }
        }

        OButton {
            kind: "quiet"; implicitWidth: 34
            iconName: "refresh"; enabled: !vault.refreshing
            tip: app.t.refresh + "  (F5)"
            onClicked: vault.refresh()
        }
        OButton {
            kind: "quiet"; implicitWidth: 34
            iconName: "dice"
            tip: app.t.generator + "  (Ctrl+G)"
            onClicked: bar.generatorRequested()
        }
        OButton {
            visible: lock.available
            kind: "quiet"; implicitWidth: 34
            iconName: "lock"
            tip: app.t.lock_now + "  (Ctrl+L)"
            onClicked: lock.lock()
        }
        OButton {
            kind: "primary"
            iconName: "plus"
            text: app.t.new_entry
            tip: app.t.new_entry + "  (Ctrl+N)"
            onClicked: bar.newRequested()
        }
    }
}
