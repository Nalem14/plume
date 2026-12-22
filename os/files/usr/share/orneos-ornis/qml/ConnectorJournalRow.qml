// One line of the Connectors journal: when, what (the action's title, never its content), the service and who asked
// (Ornis, Ornis Code, a bot, a routine), its risk's mark and how it ended.
import QtQuick
import QtQuick.Layouts
import "components"

Rectangle {
    id: row
    property var entry: ({})
    property var panel
    property bool compact: false
    readonly property var c: theme.c
    readonly property var t: app.t
    readonly property var look: ({ read: ["eye", c.famCommunicate], write: ["edit", c.famDocs], send: ["send", c.saffronInk],
                                   delete: ["trash", c.danger] })[entry.risk] || ["info", c.muted]
    readonly property var outcome: ({
        ok: [c.okTint, c.okInk, t.cx_out_ok], error: [c.dangerTint, c.danger, t.cx_out_error],
        expired: [c.dangerTint, c.danger, t.cx_out_expired], refused: [c.saffronTint, c.saffronInk, t.cx_out_refused],
        denied: [c.saffronTint, c.saffronInk, t.cx_out_denied]
    })[entry.outcome] || [c.hover, c.muted, entry.outcome || ""]
    readonly property string service: {
        const card = panel ? panel.cardOf(entry.connector) : null
        if (card)
            return card.name
        const acc = panel ? panel.accounts.filter(a => a.id === entry.account)[0] : null
        return acc ? acc.name : String(entry.connector || "")
    }
    implicitHeight: compact ? 38 : 52
    radius: 8
    color: hover.hovered ? c.hover : "transparent"
    HoverHandler { id: hover }

    RowLayout {
        anchors.fill: parent; anchors.leftMargin: row.compact ? 0 : 8; anchors.rightMargin: 8
        spacing: 10
        Text {
            textFormat: Text.PlainText
            Layout.preferredWidth: row.compact ? implicitWidth : 46
            Layout.minimumWidth: 40
            text: {
                const d = new Date((row.entry.at || 0) * 1000)
                return row.compact && d.toDateString() !== new Date().toDateString()
                    ? d.toLocaleDateString(Qt.locale(app.lang), "d MMM") + " " + d.toLocaleTimeString(Qt.locale(app.lang), "HH:mm")
                    : d.toLocaleTimeString(Qt.locale(app.lang), "HH:mm")
            }
            font.family: "JetBrains Mono"; font.pixelSize: 11
            color: row.c.muted
        }
        Rectangle {
            implicitWidth: row.compact ? 22 : 26; implicitHeight: implicitWidth; radius: 6
            color: Qt.alpha(row.look[1], theme.dark ? 0.22 : 0.12)
            Icon { layer.enabled: true; layer.smooth: true; layer.textureSize: Qt.size(width * 2, height * 2); anchors.centerIn: parent; name: row.look[0]; size: row.compact ? 12 : 14; color: row.look[1] }
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: row.entry.title || row.entry.action || ""
                elide: Text.ElideRight
                font.family: "Schibsted Grotesk"; font.pixelSize: row.compact ? 13 : 14; font.weight: Font.Medium
                color: row.c.text
            }
            Text {
                textFormat: Text.PlainText
                visible: !row.compact
                Layout.fillWidth: true
                text: row.service + (row.entry.source ? "  ·  " + row.entry.source : "")
                elide: Text.ElideRight
                font.family: "Schibsted Grotesk"; font.pixelSize: 12
                color: row.c.muted
            }
        }
        Rectangle {
            implicitWidth: outText.implicitWidth + 14; implicitHeight: 20; radius: 10
            color: row.outcome[0]
            Text {
                id: outText
                textFormat: Text.PlainText
                anchors.centerIn: parent
                text: row.outcome[2]
                font.family: "Schibsted Grotesk"; font.pixelSize: 11; font.weight: Font.DemiBold
                color: row.outcome[1]
            }
        }
    }
}
