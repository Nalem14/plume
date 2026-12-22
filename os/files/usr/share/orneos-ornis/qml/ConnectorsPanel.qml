// Settings › Connecteurs: the person's outside services (Gmail, Outlook, Notion, GitHub, Slack…) for Ornis, its Code
// mode, its bots and routines. The same catalogue as the cloud's Connectors page (connectors, ornis_core/
// connectors.py): your connections first, then Orneos's own services (each one can be turned off for Ornis), then
// the catalogue by category. A tile opens its card (ConnectorSheet): permissions in plain words, connect, the
// account's journal. The tokens stay in the cloud's vault; nothing of them is on this computer.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ColumnLayout {
    id: panel
    readonly property var c: theme.c
    readonly property var t: app.t
    readonly property var d: connectors.data || {}
    readonly property var accounts: d.accounts || []
    readonly property var catalogue: d.connectors || []
    property string query: ""
    property string category: ""
    spacing: 14

    // a word of the search in a service's name, vendor or line
    function matches(item) {
        const q = panel.query.trim().toLowerCase()
        if (!q)
            return true
        return [item.name, item.vendor, item.tagline, item.label, item.handle].join(" ").toLowerCase().indexOf(q) >= 0
    }
    function accountsOf(cid) { return panel.accounts.filter(a => a.connector === cid) }
    function cardOf(cid) {
        for (const c of panel.catalogue)
            if (c.id === cid)
                return c
        return null
    }
    function shown() {
        return panel.catalogue.filter(c => (!panel.category || c.category === panel.category) && panel.matches(c))
    }
    function categoriesUsed() {
        const used = {}
        for (const c of panel.catalogue)
            used[c.category] = true
        return (panel.d.categories || []).filter(k => used[k.id])
    }
    function openConnector(cid, account) { sheet.show(cid, account || 0) }
    function openJournal() { journalDialog.openFor(0) }

    Component.onCompleted: connectors.load()
    Connections {
        target: connectors
        function onConnected(account, name) {
            if (sheet.opened)
                sheet.focusAccount(account)
        }
    }

    // ---- the lead and the search --------------------------------------------------------------------------------
    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        text: panel.t.cx_lead
        wrapMode: Text.Wrap
        lineHeight: 1.25
        font.family: "Schibsted Grotesk"; font.pixelSize: 13
        color: panel.c.muted
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: 8
        OTextField {
            id: search
            Layout.fillWidth: true
            iconName: "search"
            placeholderText: panel.t.cx_search
            onTextChanged: panel.query = text
            Accessible.name: panel.t.cx_search
        }
        OButton { iconName: "history"; tip: panel.t.cx_journal; onClicked: panel.openJournal() }
        OButton { iconName: "openExternal"; tip: panel.t.cx_open_web; onClicked: connectors.openWeb() }
    }

    // ---- loading, offline ---------------------------------------------------------------------------------------
    Skeleton {
        visible: connectors.busy === "load" && !panel.catalogue.length && !panel.d._error
        Layout.fillWidth: true
        rows: 4; rowHeight: 56
        tone: panel.c.hairline
    }
    Surface {
        visible: !!panel.d._error
        Layout.fillWidth: true
        implicitHeight: offline.implicitHeight + 32
        RowLayout {
            id: offline
            anchors.fill: parent; anchors.margins: 16
            spacing: 12
            Icon { layer.enabled: true; layer.smooth: true; layer.textureSize: Qt.size(width * 2, height * 2); name: "offline"; size: 22; color: panel.c.muted }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: panel.d._error || ""
                wrapMode: Text.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 14
                color: panel.c.text
            }
            OButton { text: panel.t.retry; iconName: "refresh"; onClicked: connectors.load() }
        }
    }
    Rectangle {                              // the connectors' engine is restarting: the services with a key wait
        visible: panel.d.runtime === false
        Layout.fillWidth: true
        implicitHeight: downText.implicitHeight + 20
        radius: 8
        color: panel.c.saffronTint
        RowLayout {
            anchors.fill: parent; anchors.margins: 10
            spacing: 10
            Icon { layer.enabled: true; layer.smooth: true; layer.textureSize: Qt.size(width * 2, height * 2); name: "warning"; size: 18; color: panel.c.saffronInk }
            Text {
                id: downText
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: panel.t.cx_runtime_down
                wrapMode: Text.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 13
                color: panel.c.text
            }
        }
    }

    // ---- your connections ---------------------------------------------------------------------------------------
    Heading { text: panel.t.cx_yours; visible: panel.accounts.length > 0 }
    Surface {
        visible: panel.accounts.filter(a => panel.matches(a)).length > 0
        Layout.fillWidth: true
        implicitHeight: rows.implicitHeight
        ColumnLayout {
            id: rows
            width: parent.width
            spacing: 0
            Repeater {
                model: panel.accounts.filter(a => panel.matches(a))
                AbstractButton {
                    id: row
                    required property var modelData
                    required property int index
                    Layout.fillWidth: true
                    implicitHeight: 62
                    hoverEnabled: true
                    focusPolicy: Qt.StrongFocus
                    onClicked: panel.openConnector(modelData.connector, modelData.id)
                    Accessible.name: modelData.name + (modelData.label ? " · " + modelData.label : "")
                    background: Rectangle {
                        color: row.hovered ? panel.c.hover : "transparent"
                        radius: 12
                        Rectangle { visible: row.index > 0; width: parent.width - 32; x: 16; height: 1; color: panel.c.hairline }
                        border.width: row.visualFocus ? 2 : 0; border.color: panel.c.saffron
                    }
                    contentItem: RowLayout {
                        spacing: 12
                        anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 12
                        ConnectorLogo {
                            cid: row.modelData.connector; name: row.modelData.name; size: 34
                            brand: (panel.cardOf(row.modelData.connector) || {}).color || ""
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 1
                            Text {
                                textFormat: Text.PlainText
                                Layout.fillWidth: true
                                text: row.modelData.name + (row.modelData.label ? "  ·  " + row.modelData.label : "")
                                elide: Text.ElideRight
                                font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold
                                color: panel.c.text
                            }
                            Text {
                                textFormat: Text.PlainText
                                Layout.fillWidth: true
                                text: (row.modelData.permissions || []).filter(p => p.on).map(p => p.label).join(" · ")
                                elide: Text.ElideRight
                                font.family: "Schibsted Grotesk"; font.pixelSize: 12
                                color: panel.c.muted
                            }
                        }
                        StatePill { status: row.modelData.status }
                        Icon { layer.enabled: true; layer.smooth: true; layer.textureSize: Qt.size(width * 2, height * 2); name: "chevronRight"; size: 16; color: panel.c.faint }
                    }
                }
            }
        }
    }

    // ---- Orneos's own services ------------------------------------------------------------------------------------
    Heading { text: panel.t.cx_orneos; visible: !panel.query && (panel.d.internal || []).length > 0 }
    Text {
        textFormat: Text.PlainText
        visible: !panel.query && (panel.d.internal || []).length > 0
        Layout.fillWidth: true
        text: panel.t.cx_orneos_lead
        wrapMode: Text.Wrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 12
        color: panel.c.muted
    }
    GridLayout {
        visible: !panel.query
        Layout.fillWidth: true
        columns: panel.width > 520 ? 2 : 1
        columnSpacing: 8; rowSpacing: 8
        Repeater {
            model: panel.d.internal || []
            Surface {
                id: itile
                required property var modelData
                readonly property var look: ({
                    files: ["folder", panel.c.famDocs], notes: ["note", panel.c.famDocs], tables: ["table", panel.c.famDocs],
                    tasks: ["checklist", panel.c.famOrganize], kanban: ["kanban", panel.c.famOrganize],
                    calendar: ["calendar", panel.c.famOrganize], contacts: ["contacts", panel.c.famCommunicate],
                    mail: ["mail", panel.c.famCommunicate], search: ["search", panel.c.famTools]
                })[modelData.id] || ["apps", panel.c.action]
                Layout.fillWidth: true
                implicitHeight: 58
                raised: false
                color: panel.c.card
                opacity: modelData.on ? 1 : 0.62
                Rectangle { anchors.fill: parent; radius: 12; color: "transparent"; border.width: 1; border.color: panel.c.line }
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 8
                    spacing: 10
                    Rectangle {
                        implicitWidth: 34; implicitHeight: 34; radius: 9
                        color: Qt.alpha(itile.look[1], theme.dark ? 0.22 : 0.12)
                        Icon { layer.enabled: true; layer.smooth: true; layer.textureSize: Qt.size(width * 2, height * 2); anchors.centerIn: parent; name: itile.look[0]; size: 18; color: itile.look[1] }
                    }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: panel.t["cx_svc_" + itile.modelData.id] || itile.modelData.id
                        elide: Text.ElideRight
                        font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Medium
                        color: panel.c.text
                    }
                    OSwitch {
                        checked: itile.modelData.on
                        onToggled: connectors.setInternal(itile.modelData.id, checked)
                        Accessible.name: (panel.t["cx_svc_" + itile.modelData.id] || itile.modelData.id) + " — " + panel.t.cx_for_ornis
                    }
                }
            }
        }
    }

    // ---- the catalogue ----------------------------------------------------------------------------------------------
    Heading { text: panel.query ? panel.t.cx_results : panel.t.cx_catalogue; visible: panel.catalogue.length > 0 }
    Flow {
        visible: !panel.query && panel.catalogue.length > 0
        Layout.fillWidth: true
        spacing: 6
        Repeater {
            model: [{ id: "", label: panel.t.cx_all }].concat(panel.categoriesUsed())
            AbstractButton {
                id: chip
                required property var modelData
                readonly property bool selected: panel.category === modelData.id
                implicitHeight: 30
                implicitWidth: chipText.implicitWidth + 24
                hoverEnabled: true
                focusPolicy: Qt.StrongFocus
                onClicked: panel.category = modelData.id
                Accessible.name: modelData.label
                Accessible.checked: selected
                background: Rectangle {
                    radius: 15
                    color: chip.selected ? panel.c.text : chip.hovered ? panel.c.hover : panel.c.card
                    border.width: chip.selected ? 0 : 1; border.color: panel.c.line
                    Rectangle {
                        anchors.fill: parent; anchors.margins: -3; radius: 18; color: "transparent"
                        border.width: 2; border.color: panel.c.saffron; visible: chip.visualFocus
                    }
                }
                contentItem: Text {
                    id: chipText
                    textFormat: Text.PlainText
                    text: chip.modelData.label
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Medium
                    color: chip.selected ? panel.c.bg : panel.c.text
                }
            }
        }
    }
    GridLayout {
        id: grid
        Layout.fillWidth: true
        columns: Math.max(1, Math.floor((panel.width + 10) / 200))
        columnSpacing: 10; rowSpacing: 10
        Repeater {
            model: panel.shown()
            AbstractButton {
                id: tile
                required property var modelData
                readonly property var mine: panel.accountsOf(modelData.id)
                readonly property bool connected: mine.length > 0
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                implicitHeight: 132
                hoverEnabled: true
                focusPolicy: Qt.StrongFocus
                onClicked: panel.openConnector(modelData.id, 0)
                Accessible.name: modelData.name + " — " + modelData.tagline
                scale: tile.down ? 0.985 : 1
                Behavior on scale { NumberAnimation { duration: 90 } }
                background: Surface {
                    raised: tile.hovered
                    color: panel.c.card
                    Rectangle {
                        anchors.fill: parent; radius: 12; color: "transparent"
                        border.width: tile.visualFocus ? 2 : 1
                        border.color: tile.visualFocus ? panel.c.saffron : tile.connected ? Qt.alpha(panel.c.ok, 0.55) : panel.c.line
                    }
                    Rectangle {          // connected: a band of green along the top
                        visible: tile.connected
                        x: 12; width: parent.width - 24; height: 3; radius: 2
                        color: panel.c.ok
                    }
                }
                contentItem: ColumnLayout {
                    spacing: 8
                    anchors.fill: parent; anchors.margins: 12
                    opacity: tile.modelData.available || tile.connected ? 1 : 0.7
                    RowLayout {
                        spacing: 10
                        ConnectorLogo { cid: tile.modelData.id; name: tile.modelData.name; brand: tile.modelData.color || ""; size: 36 }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 0
                            Text {
                                textFormat: Text.PlainText
                                Layout.fillWidth: true
                                text: tile.modelData.name
                                elide: Text.ElideRight
                                font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold
                                color: panel.c.text
                            }
                            Text {
                                textFormat: Text.PlainText
                                Layout.fillWidth: true
                                text: tile.modelData.vendor || ""
                                visible: text !== "" && text !== tile.modelData.name
                                elide: Text.ElideRight
                                font.family: "Schibsted Grotesk"; font.pixelSize: 11
                                color: panel.c.muted
                            }
                        }
                    }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        text: tile.modelData.tagline || ""
                        wrapMode: Text.Wrap
                        maximumLineCount: 2
                        elide: Text.ElideRight
                        font.family: "Schibsted Grotesk"; font.pixelSize: 12
                        lineHeight: 1.15
                        color: panel.c.muted
                    }
                    RowLayout {
                        Layout.preferredHeight: 22
                        spacing: 6
                        StatePill {
                            status: tile.connected ? (tile.mine.some(a => a.status === "reauth") ? "reauth" : "ok")
                                  : tile.modelData.available ? "" : "soon"
                            count: tile.mine.length
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            textFormat: Text.PlainText
                            visible: !tile.connected && tile.modelData.available
                            text: panel.t.cx_connect + " →"
                            font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                            color: tile.hovered ? panel.c.accent : panel.c.muted
                        }
                    }
                }
            }
        }
    }
    Text {
        textFormat: Text.PlainText
        visible: panel.catalogue.length > 0 && panel.shown().length === 0
        Layout.fillWidth: true
        Layout.topMargin: 8
        text: panel.t.cx_none.replace("%1", panel.query)
        wrapMode: Text.Wrap
        horizontalAlignment: Text.AlignHCenter
        font.family: "Schibsted Grotesk"; font.pixelSize: 13
        color: panel.c.muted
    }
    RowLayout {                                   // what is not here: the registry and one's own MCP servers, on the web
        visible: panel.catalogue.length > 0
        Layout.fillWidth: true
        Layout.topMargin: 6
        spacing: 10
        Icon { layer.enabled: true; layer.smooth: true; layer.textureSize: Qt.size(width * 2, height * 2); name: "sparkle"; size: 16; color: panel.c.muted }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: panel.t.cx_more
            wrapMode: Text.Wrap
            font.family: "Schibsted Grotesk"; font.pixelSize: 12
            color: panel.c.muted
        }
        OButton { kind: "quiet"; text: panel.t.cx_open_web; iconName: "openExternal"; onClicked: connectors.openWeb() }
    }
    Item { implicitHeight: 8 }

    // ---- pieces -------------------------------------------------------------------------------------------------------
    component Heading: Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        Layout.topMargin: 8
        font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
        font.capitalization: Font.AllUppercase; font.letterSpacing: 0.4
        color: panel.c.muted
    }
    // an account's state, or a tile's (connected ×n, to connect again, coming soon)
    component StatePill: Rectangle {
        id: pill
        property string status
        property int count: 1
        readonly property var look: ({
            ok: [panel.c.okTint, panel.c.okInk, count > 1 ? panel.t.cx_connected_n.replace("%1", count) : panel.t.cx_state_ok],
            paused: [panel.c.hover, panel.c.muted, panel.t.cx_state_paused],
            reauth: [panel.c.saffronTint, panel.c.saffronInk, panel.t.cx_state_reauth],
            soon: [panel.c.hover, panel.c.muted, panel.t.cx_state_soon]
        })[status] || null
        visible: look !== null
        implicitWidth: pillRow.implicitWidth + 16
        implicitHeight: 22
        radius: 11
        color: look ? look[0] : "transparent"
        Row {
            id: pillRow
            anchors.centerIn: parent
            spacing: 5
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: 6; height: 6; radius: 3
                color: pill.look ? pill.look[1] : "transparent"
            }
            Text {
                textFormat: Text.PlainText
                text: pill.look ? pill.look[2] : ""
                font.family: "Schibsted Grotesk"; font.pixelSize: 11; font.weight: Font.DemiBold
                color: pill.look ? pill.look[1] : panel.c.text
            }
        }
    }

    ConnectorSheet { id: sheet; panel: panel }
    ConnectorJournal { id: journalDialog; panel: panel }
}
