// « Importer un bot › Depuis le cloud »: the .ornisbot files of Ornis/Bots in the Drive, where « Exporter › Dans le
// cloud » writes them. One click fetches a copy and fills the « Nouveau bot » window (picked).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: picker
    signal picked(string localPath)
    property var rows: []
    property string problem: ""
    property bool loading: false
    property string fetching: ""
    title: app.t.bots_cloud_title
    width: Math.min(480, parent ? parent.width - 48 : 480)

    function openList() { rows = []; problem = ""; loading = true; fetching = ""; bots.listCloudBots(); open() }

    Connections {
        target: bots
        function onCloudBotsListed(found, why) { picker.rows = found; picker.problem = why; picker.loading = false }
        function onCloudBotReady(path) {
            if (!picker.fetching) return
            picker.fetching = ""
            picker.close()
            picker.picked(path)
        }
        function onToast(_) { picker.fetching = "" }
    }

    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        text: app.t.bots_cloud_sub
        wrapMode: Text.Wrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted
    }
    Repeater {
        model: picker.rows
        AbstractButton {
            id: row
            required property var modelData
            Layout.fillWidth: true
            implicitHeight: 40
            hoverEnabled: true
            enabled: picker.fetching === ""
            onClicked: { picker.fetching = modelData.path; bots.fetchCloudBot(modelData.path) }
            Accessible.name: modelData.name
            background: Rectangle { radius: 8; color: row.hovered ? theme.c.hover : "transparent" }
            contentItem: RowLayout {
                spacing: 10
                Icon { Layout.leftMargin: 8; name: "cloud"; size: 16; color: theme.c.muted }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: row.modelData.name
                    elide: Text.ElideMiddle
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: theme.c.text
                }
                Text {
                    textFormat: Text.PlainText
                    Layout.rightMargin: 8
                    text: picker.fetching === row.modelData.path ? "…"
                        : app.sizeText(row.modelData.size)
                    font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: theme.c.muted
                }
            }
        }
    }
    Text {
        textFormat: Text.PlainText
        visible: !picker.loading && picker.rows.length === 0
        Layout.fillWidth: true
        Layout.topMargin: 8; Layout.bottomMargin: 8
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        text: picker.problem === "offline" ? app.t.failed_offline : picker.problem ? app.t.bots_cloud_failed : app.t.bots_cloud_empty
        font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: app.t.cancel; onClicked: picker.close() }
    ]
}
