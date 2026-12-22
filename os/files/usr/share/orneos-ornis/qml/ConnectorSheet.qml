// A service's card (Settings › Connecteurs, a tile or a connection): what it is, what Ornis may do there in plain
// words (read, create and edit, send, delete: each one ticked by the person, nothing else), connecting it (its page
// in the browser, or a key typed here that goes straight to the cloud's vault), and each account: its state,
// its permissions changed at once, pause, name, its recent activity, connect again, disconnect (the tokens erased).
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import "components"

Popup {
    id: sheet
    property var panel
    property string cid: ""
    property int focused: 0                 // the account opened from « Vos connexions »
    property bool adding: false             // « Ajouter un autre compte »
    property var chosen: ({})               // permission id → ticked, for a new connection
    property var values: ({})               // key fields typed
    property string label: ""
    property string confirmOff: ""          // the account whose « Déconnecter » waits for its second click
    readonly property var c: theme.c
    readonly property var t: app.t
    readonly property var card: cid && panel ? panel.cardOf(cid) : null
    readonly property var mine: cid && panel ? panel.accountsOf(cid) : []
    readonly property var head: card || (mine.length ? { id: cid, name: mine[0].name, tagline: mine[0].tagline } : { name: "" })
    readonly property bool connecting: connectors.busy === "connect:" + cid || connectors.busy === "flow"
    readonly property bool showForm: !!card && (mine.length === 0 || adding)

    function show(id, account) {
        cid = id
        focused = account || 0
        adding = false
        confirmOff = ""
        label = ""
        values = ({})
        const perms = {}
        for (const p of (panel.cardOf(id) || {}).permissions || [])
            perms[p.id] = !!p["default"] || p.id === "read"
        chosen = perms
        open()
        const mine = panel.accountsOf(id)
        connectors.loadJournal(focused || (mine.length ? mine[0].id : -1))
    }
    function focusAccount(account) {
        focused = account
        adding = false
        connectors.loadJournal(account)
    }
    function risky(id) { return id === "send" || id === "delete" }
    function riskLook(id) {
        return ({ read: ["eye", c.famCommunicate], write: ["edit", c.famDocs], send: ["send", c.saffronInk],
                  delete: ["trash", c.danger] })[id] || ["info", c.muted]
    }
    function ready() {
        if (!card)
            return false
        for (const f of (card.fields || []).concat(card.oauth_fields || []))
            if (f.required && !String(values[f.key] || "").trim())
                return false
        return Object.keys(chosen).some(k => chosen[k])
    }
    function connect() {
        const fields = Object.assign({}, values)
        if (label.trim())
            fields.label = label.trim()
        connectors.connect(cid, Object.keys(chosen).filter(k => chosen[k]), fields)
    }
    function when(ts) {
        if (!ts)
            return t.cx_never
        const d = new Date(ts * 1000)
        const today = new Date()
        const same = d.toDateString() === today.toDateString()
        return same ? d.toLocaleTimeString(Qt.locale(app.lang), "HH:mm")
                    : d.toLocaleDateString(Qt.locale(app.lang), "d MMM") + " " + d.toLocaleTimeString(Qt.locale(app.lang), "HH:mm")
    }

    parent: Overlay.overlay
    anchors.centerIn: parent
    modal: true
    focus: true
    padding: 0
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    width: Math.min(600, parent ? parent.width - 32 : 600)
    height: Math.min(720, parent ? parent.height - 32 : 720, headBox.implicitHeight + body.implicitHeight + 2)
    onClosed: confirmOff = ""
    Overlay.modal: Rectangle { color: sheet.c.scrim }
    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 150; easing.type: Easing.OutCubic }
            NumberAnimation { property: "scale"; from: 0.97; to: 1; duration: 150; easing.type: Easing.OutCubic }
        }
    }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 100 } }
    background: Item {
        RectangularShadow { anchors.fill: bg; radius: bg.radius; blur: 44; offset.y: 18; color: sheet.c.shadow }
        Rectangle { id: bg; anchors.fill: parent; radius: 16; color: sheet.c.bg; border.width: 1; border.color: sheet.c.overlayLine }
    }

    contentItem: ColumnLayout {
        spacing: 0
        Accessible.role: Accessible.Dialog
        Accessible.name: sheet.head.name

        // ---- the head: the service, in its colour ---------------------------------------------------------------
        Rectangle {
            id: headBox
            Layout.fillWidth: true
            implicitHeight: headCol.implicitHeight + 40
            topLeftRadius: 16; topRightRadius: 16
            gradient: Gradient {
                GradientStop { position: 0; color: Qt.alpha((sheet.card && sheet.card.color) || sheet.c.action, theme.dark ? 0.22 : 0.10) }
                GradientStop { position: 1; color: sheet.c.overlay }
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: sheet.c.hairline }
            ColumnLayout {
                id: headCol
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                anchors.margins: 20; anchors.topMargin: 20
                spacing: 10
                RowLayout {
                    spacing: 14
                    ConnectorLogo { cid: sheet.cid; name: sheet.head.name; brand: (sheet.card && sheet.card.color) || ""; size: 56 }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: sheet.head.name
                            elide: Text.ElideRight
                            font.family: "Schibsted Grotesk"; font.pixelSize: 22; font.weight: Font.DemiBold
                            color: sheet.c.text
                            Accessible.role: Accessible.Heading
                        }
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            visible: text !== ""
                            text: sheet.card && sheet.card.vendor && sheet.card.vendor !== sheet.card.name ? sheet.card.vendor : ""
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13
                            color: sheet.c.muted
                        }
                    }
                    OButton { Layout.alignment: Qt.AlignTop; kind: "quiet"; iconName: "close"; tip: sheet.t.close; height_: 32; onClicked: sheet.close() }
                }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    visible: text !== ""
                    text: sheet.head.tagline || ""
                    wrapMode: Text.Wrap
                    lineHeight: 1.25
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                    color: sheet.c.text
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: 6
                    Tag { visible: !!(sheet.card && sheet.card.official_mcp); iconName: "shieldCheck"; text: sheet.t.cx_official; accent: true }
                    Tag { visible: !!(sheet.card && sheet.card.auth === "key"); iconName: "key"; text: sheet.t.cx_with_key }
                    Tag {
                        visible: !!(sheet.card && sheet.card.actions)
                        iconName: "bolt"
                        text: sheet.card && sheet.card.actions
                              ? sheet.t.cx_actions_n.replace("%1", (sheet.card.actions.read || 0) + (sheet.card.actions.write || 0)
                                                                 + (sheet.card.actions.send || 0) + (sheet.card.actions["delete"] || 0)) : ""
                    }
                    Tag { iconName: "lock"; text: sheet.t.cx_vault }
                }
            }
        }

        // ---- the body -----------------------------------------------------------------------------------------------
        ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            ColumnLayout {
                id: body
                x: 20
                width: scroll.availableWidth - 40
                spacing: 14

                Item { implicitHeight: 4 }

                // not available yet (its application at the provider is not declared, or the engine restarts)
                Note {
                    visible: !!sheet.card && !sheet.card.available && sheet.mine.length === 0
                    iconName: "clock"
                    text: sheet.card && sheet.card.reason === "runtime" ? sheet.t.cx_runtime_down : sheet.t.cx_soon
                }

                // ---- connecting -------------------------------------------------------------------------------------
                ColumnLayout {
                    visible: sheet.showForm && !!sheet.card && sheet.card.available
                    Layout.fillWidth: true
                    spacing: 10
                    SectionTitle { text: sheet.mine.length ? sheet.t.cx_add_other : sheet.t.cx_what_ornis }
                    PermissionList {
                        Layout.fillWidth: true
                        perms: sheet.card ? sheet.card.permissions || [] : []
                        isOn: id => !!sheet.chosen[id]
                        onFlipped: (id, on) => { const p = Object.assign({}, sheet.chosen); p[id] = on; sheet.chosen = p }
                    }
                    // a key (or a site address with it): typed here, checked by the service, kept in the vault
                    Repeater {
                        model: sheet.card ? (sheet.card.fields || []).concat(sheet.card.oauth_fields || []) : []
                        Field {
                            required property var modelData
                            spec: modelData
                            value: sheet.values[modelData.key] || ""
                            onEdited: v => { const o = Object.assign({}, sheet.values); o[modelData.key] = v; sheet.values = o }
                        }
                    }
                    Text {
                        textFormat: Text.PlainText
                        visible: !!(sheet.card && sheet.card.help)
                        Layout.fillWidth: true
                        text: sheet.card ? sheet.card.help || "" : ""
                        wrapMode: Text.Wrap
                        font.family: "Schibsted Grotesk"; font.pixelSize: 12
                        color: sheet.c.muted
                    }
                    OButton {
                        visible: !!(sheet.card && sheet.card.help_url)
                        kind: "quiet"; iconName: "openExternal"; text: sheet.t.cx_where_key
                        onClicked: Qt.openUrlExternally(sheet.card.help_url)
                    }
                    OTextField {
                        visible: sheet.mine.length > 0 || (sheet.card && sheet.card.auth === "key")
                        Layout.fillWidth: true
                        placeholderText: sheet.t.cx_label_opt
                        text: sheet.label
                        onTextEdited: sheet.label = text
                    }
                    OButton {
                        Layout.fillWidth: true
                        Layout.topMargin: 4
                        kind: "primary"
                        height_: 44
                        enabled: sheet.ready() && !sheet.connecting
                        iconName: sheet.connecting ? "" : (sheet.card && sheet.card.auth === "key" ? "key" : "openExternal")
                        text: sheet.connecting ? (connectors.busy === "flow" ? sheet.t.cx_waiting : sheet.t.cx_checking)
                                               : sheet.t.cx_connect_to.replace("%1", sheet.head.name)
                        onClicked: sheet.connect()
                    }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: connectors.busy === "flow" ? sheet.t.cx_waiting_lead
                              : sheet.card && sheet.card.auth === "key" ? sheet.t.cx_key_safe : sheet.t.cx_browser_lead
                        wrapMode: Text.Wrap
                        horizontalAlignment: Text.AlignHCenter
                        font.family: "Schibsted Grotesk"; font.pixelSize: 12
                        color: sheet.c.muted
                    }
                    OButton {
                        visible: connectors.busy === "flow"
                        Layout.alignment: Qt.AlignHCenter
                        kind: "quiet"; text: sheet.t.cancel
                        onClicked: connectors.stopFollowing()
                    }
                    OButton {
                        visible: sheet.adding
                        Layout.alignment: Qt.AlignHCenter
                        kind: "quiet"; text: sheet.t.cancel
                        onClicked: sheet.adding = false
                    }
                }

                // ---- its accounts ---------------------------------------------------------------------------------
                Repeater {
                    model: sheet.showForm ? [] : sheet.mine
                    Surface {
                        id: acc
                        required property var modelData
                        required property int index
                        readonly property bool busy: connectors.busy === "account:" + modelData.id
                        property bool replacing: false
                        property var keyValues: ({})
                        Layout.fillWidth: true
                        implicitHeight: accCol.implicitHeight + 32
                        ColumnLayout {
                            id: accCol
                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                            anchors.margins: 16
                            spacing: 12
                            RowLayout {
                                spacing: 10
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 0
                                    OTextField {
                                        id: rename
                                        Layout.fillWidth: true
                                        plain: true
                                        text: acc.modelData.label || acc.modelData.name
                                        font.pixelSize: 16; font.weight: Font.DemiBold
                                        Accessible.name: sheet.t.cx_rename
                                        onEditingFinished: {
                                            const v = text.trim()
                                            if (v && v !== (acc.modelData.label || acc.modelData.name))
                                                connectors.update(acc.modelData.id, { label: v })
                                        }
                                    }
                                    Text {
                                        textFormat: Text.PlainText
                                        Layout.fillWidth: true
                                        text: sheet.t.cx_since.replace("%1", sheet.when(acc.modelData.created))
                                              + (acc.modelData.used ? "  ·  " + sheet.t.cx_last_used.replace("%1", sheet.when(acc.modelData.used)) : "")
                                              + (acc.modelData.calls ? "  ·  " + sheet.t.cx_calls.replace("%1", acc.modelData.calls) : "")
                                        elide: Text.ElideRight
                                        font.family: "Schibsted Grotesk"; font.pixelSize: 12
                                        color: sheet.c.muted
                                    }
                                }
                                Text {
                                    textFormat: Text.PlainText
                                    visible: acc.busy
                                    text: "…"
                                    font.pixelSize: 16; color: sheet.c.muted
                                }
                            }
                            Note {
                                visible: acc.modelData.status === "reauth"
                                iconName: "warning"
                                warn: true
                                text: sheet.t.cx_reauth_lead
                                action: sheet.t.cx_reconnect
                                onAct: connectors.reconnect(acc.modelData.id)
                            }
                            Note {
                                visible: acc.modelData.status === "paused"
                                iconName: "pauseBars"
                                text: sheet.t.cx_paused_lead
                            }
                            SectionTitle { text: sheet.t.cx_what_ornis }
                            PermissionList {
                                Layout.fillWidth: true
                                perms: acc.modelData.permissions || []
                                isOn: id => (acc.modelData.perms || []).indexOf(id) >= 0
                                enabledAll: !acc.busy
                                onFlipped: (id, on) => {
                                    let list = (acc.modelData.perms || []).filter(p => p !== id)
                                    if (on)
                                        list.push(id)
                                    if (!list.length)
                                        return                // at least reading: else disconnect it
                                    connectors.update(acc.modelData.id, { permissions: list })
                                }
                            }
                            OSwitch {
                                text: sheet.t.cx_pause
                                checked: !!acc.modelData.paused
                                enabled: !acc.busy
                                onToggled: connectors.update(acc.modelData.id, { paused: checked })
                            }
                            // a key that changed at the service: replaced here, the account and its journal kept
                            ColumnLayout {
                                visible: acc.replacing
                                Layout.fillWidth: true
                                spacing: 8
                                Repeater {
                                    model: acc.replacing && sheet.card ? sheet.card.fields || [] : []
                                    Field {
                                        required property var modelData
                                        spec: modelData
                                        value: acc.keyValues[modelData.key] || ""
                                        onEdited: v => { const o = Object.assign({}, acc.keyValues); o[modelData.key] = v; acc.keyValues = o }
                                    }
                                }
                                RowLayout {
                                    spacing: 8
                                    OButton {
                                        kind: "primary"; iconName: "key"; text: sheet.t.cx_replace_key
                                        enabled: !acc.busy && Object.keys(acc.keyValues).some(k => String(acc.keyValues[k]).trim())
                                        onClicked: { connectors.replaceKey(acc.modelData.id, acc.keyValues); acc.replacing = false; acc.keyValues = ({}) }
                                    }
                                    OButton { kind: "quiet"; text: sheet.t.cancel; onClicked: { acc.replacing = false; acc.keyValues = ({}) } }
                                }
                            }

                            // what Ornis did lately with this account
                            ColumnLayout {
                                id: recent
                                Layout.fillWidth: true
                                spacing: 4
                                readonly property var rows: (connectors.journal || []).filter(e => e.account === acc.modelData.id).slice(0, 6)
                                RowLayout {
                                    SectionTitle { Layout.fillWidth: true; text: sheet.t.cx_recent }
                                    OButton {
                                        kind: "quiet"; text: sheet.t.cx_see_all; height_: 28
                                        visible: recent.rows.length > 0
                                        onClicked: journalLink.openFor(acc.modelData.id)
                                    }
                                }
                                Text {
                                    textFormat: Text.PlainText
                                    visible: recent.rows.length === 0
                                    Layout.fillWidth: true
                                    text: sheet.focused && sheet.focused !== acc.modelData.id && sheet.mine.length > 1
                                          ? sheet.t.cx_recent_other : sheet.t.cx_recent_none
                                    wrapMode: Text.Wrap
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 12
                                    color: sheet.c.muted
                                    TapHandler { onTapped: sheet.focusAccount(acc.modelData.id) }
                                }
                                Repeater {
                                    model: recent.rows
                                    ConnectorJournalRow { required property var modelData; Layout.fillWidth: true; entry: modelData; compact: true; panel: sheet.panel }
                                }
                            }

                            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: sheet.c.hairline }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8
                                OButton {
                                    visible: !!(sheet.card && sheet.card.auth === "key") && !acc.replacing
                                    iconName: "key"; text: sheet.t.cx_replace_key
                                    onClicked: acc.replacing = true
                                }
                                OButton {
                                    visible: !!(sheet.card && sheet.card.auth !== "key") && acc.modelData.status !== "reauth"
                                    kind: "quiet"; iconName: "refresh"; text: sheet.t.cx_reconnect
                                    enabled: !acc.busy
                                    onClicked: connectors.reconnect(acc.modelData.id)
                                }
                                Item { Layout.fillWidth: true }
                                OButton {
                                    kind: sheet.confirmOff === String(acc.modelData.id) ? "danger" : "secondary"
                                    danger: true
                                    iconName: "trash"
                                    enabled: !acc.busy
                                    text: sheet.confirmOff === String(acc.modelData.id) ? sheet.t.cx_disconnect_sure : sheet.t.cx_disconnect
                                    onClicked: {
                                        if (sheet.confirmOff === String(acc.modelData.id)) {
                                            sheet.confirmOff = ""
                                            connectors.disconnect(acc.modelData.id)
                                        } else {
                                            sheet.confirmOff = String(acc.modelData.id)
                                            disarm.restart()
                                        }
                                    }
                                }
                            }
                            Text {
                                textFormat: Text.PlainText
                                visible: sheet.confirmOff === String(acc.modelData.id)
                                Layout.fillWidth: true
                                text: sheet.t.cx_disconnect_lead
                                wrapMode: Text.Wrap
                                font.family: "Schibsted Grotesk"; font.pixelSize: 12
                                color: sheet.c.danger
                            }
                        }
                    }
                }
                OButton {
                    visible: !sheet.showForm && sheet.mine.length > 0 && !!sheet.card && sheet.card.available
                    Layout.alignment: Qt.AlignHCenter
                    kind: "quiet"; iconName: "plus"; text: sheet.t.cx_add_other
                    onClicked: sheet.adding = true
                }
                RowLayout {
                    Layout.fillWidth: true
                    Layout.topMargin: 4
                    Layout.bottomMargin: 18
                    spacing: 8
                    Icon { layer.enabled: true; layer.smooth: true; layer.textureSize: Qt.size(width * 2, height * 2); name: "shield"; size: 15; color: sheet.c.faint }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: sheet.t.cx_promise
                        wrapMode: Text.Wrap
                        font.family: "Schibsted Grotesk"; font.pixelSize: 11
                        color: sheet.c.faint
                    }
                }
            }
        }
    }
    Timer { id: disarm; interval: 5000; onTriggered: sheet.confirmOff = "" }
    ConnectorJournal { id: journalLink; panel: sheet.panel }

    // ---- pieces --------------------------------------------------------------------------------------------------------
    component SectionTitle: Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
        font.capitalization: Font.AllUppercase; font.letterSpacing: 0.4
        color: sheet.c.muted
    }
    component Tag: Rectangle {
        id: tag
        property string iconName
        property string text
        property bool accent
        implicitWidth: tagRow.implicitWidth + 16
        implicitHeight: 24
        radius: 6
        color: accent ? sheet.c.tint : Qt.alpha(sheet.c.card, 0.7)
        border.width: 1; border.color: accent ? sheet.c.accentLine : sheet.c.line
        Row {
            id: tagRow
            anchors.centerIn: parent
            spacing: 5
            Icon { layer.enabled: true; layer.smooth: true; layer.textureSize: Qt.size(width * 2, height * 2); anchors.verticalCenter: parent.verticalCenter; name: tag.iconName; size: 13; color: tag.accent ? sheet.c.tintText : sheet.c.muted }
            Text {
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                text: tag.text
                font.family: "Schibsted Grotesk"; font.pixelSize: 11; font.weight: Font.DemiBold
                color: tag.accent ? sheet.c.tintText : sheet.c.muted
            }
        }
    }
    component Note: Rectangle {
        id: note
        property string iconName: "info"
        property string text
        property bool warn
        property string action
        signal act()
        Layout.fillWidth: true
        implicitHeight: noteRow.implicitHeight + 22
        radius: 10
        color: warn ? sheet.c.saffronTint : sheet.c.hover
        RowLayout {
            id: noteRow
            anchors.fill: parent; anchors.margins: 11
            spacing: 10
            Icon { layer.enabled: true; layer.smooth: true; layer.textureSize: Qt.size(width * 2, height * 2); Layout.alignment: Qt.AlignTop; name: note.iconName; size: 18; color: note.warn ? sheet.c.saffronInk : sheet.c.accent }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: note.text
                wrapMode: Text.Wrap
                lineHeight: 1.2
                font.family: "Schibsted Grotesk"; font.pixelSize: 13
                color: sheet.c.text
            }
            OButton { visible: note.action !== ""; kind: "primary"; text: note.action; onClicked: note.act() }
        }
    }
    // the four permissions, each with its risk's colour and what it means
    component PermissionList: Rectangle {
        id: plist
        property var perms: []
        property var isOn: id => false
        property bool enabledAll: true
        signal flipped(string id, bool on)
        implicitHeight: plCol.implicitHeight
        radius: 12
        color: sheet.c.card
        border.width: 1; border.color: sheet.c.line
        ColumnLayout {
            id: plCol
            width: parent.width
            spacing: 0
            Repeater {
                model: plist.perms
                AbstractButton {
                    id: prow
                    required property var modelData
                    required property int index
                    readonly property bool on: plist.isOn(modelData.id)
                    readonly property var look: sheet.riskLook(modelData.id)
                    Layout.fillWidth: true
                    implicitHeight: Math.max(56, prowText.implicitHeight + 22)
                    enabled: plist.enabledAll
                    hoverEnabled: true
                    focusPolicy: Qt.NoFocus
                    onClicked: plist.flipped(modelData.id, !on)
                    background: Rectangle {
                        color: prow.hovered ? sheet.c.hover : "transparent"
                        radius: 12
                        Rectangle { visible: prow.index > 0; width: parent.width; height: 1; color: sheet.c.hairline }
                    }
                    contentItem: RowLayout {
                        anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 10
                        spacing: 12
                        Rectangle {
                            implicitWidth: 30; implicitHeight: 30; radius: 8
                            color: Qt.alpha(prow.look[1], theme.dark ? 0.22 : 0.12)
                            Icon { layer.enabled: true; layer.smooth: true; layer.textureSize: Qt.size(width * 2, height * 2); anchors.centerIn: parent; name: prow.look[0]; size: 16; color: prow.look[1] }
                        }
                        ColumnLayout {
                            id: prowText
                            Layout.fillWidth: true
                            spacing: 1
                            Text {
                                textFormat: Text.PlainText
                                Layout.fillWidth: true
                                text: prow.modelData.label
                                wrapMode: Text.Wrap
                                font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Medium
                                color: sheet.c.text
                            }
                            Text {
                                textFormat: Text.PlainText
                                Layout.fillWidth: true
                                text: prow.modelData.detail || ""
                                wrapMode: Text.Wrap
                                font.family: "Schibsted Grotesk"; font.pixelSize: 12
                                color: sheet.risky(prow.modelData.id) && prow.on ? sheet.c.saffronInk : sheet.c.muted
                            }
                        }
                        OSwitch {
                            checked: prow.on
                            enabled: plist.enabledAll
                            onToggled: plist.flipped(prow.modelData.id, checked)
                            Accessible.name: prow.modelData.label
                        }
                    }
                }
            }
        }
    }
    // a field of a key (secret hidden, with an eye), a site address, a choice
    component Field: ColumnLayout {
        id: field
        property var spec: ({})
        property string value
        signal edited(string v)
        property bool reveal: false
        Layout.fillWidth: true
        spacing: 4
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: (field.spec.label || field.spec.key) + (field.spec.required ? " *" : "")
            wrapMode: Text.Wrap
            font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
            color: sheet.c.text
        }
        RowLayout {
            visible: field.spec.kind !== "choice"
            spacing: 6
            OTextField {
                Layout.fillWidth: true
                text: field.value
                echoMode: field.spec.kind === "secret" && !field.reveal ? TextInput.Password : TextInput.Normal
                inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
                onTextEdited: field.edited(text)
                Accessible.name: field.spec.label || field.spec.key
            }
            OButton {
                visible: field.spec.kind === "secret"
                iconName: field.reveal ? "eyeOff" : "eye"
                tip: field.reveal ? sheet.t.cx_hide : sheet.t.cx_show
                onClicked: field.reveal = !field.reveal
            }
        }
        OComboBox {
            visible: field.spec.kind === "choice"
            Layout.fillWidth: true
            model: (field.spec.choices && field.spec.choices.options)
                   ? field.spec.choices.options.map(o => ({ text: String(o.label), value: String(o.value) })) : []
            Component.onCompleted: if (field.spec.kind === "choice" && field.spec["default"] !== undefined && field.spec["default"] !== null) {
                select(String(field.spec["default"]))
                field.edited(String(field.spec["default"]))
            }
            onActivated: index => field.edited(String(model[index].value))
        }
        Text {
            textFormat: Text.PlainText
            visible: !!field.spec.help
            Layout.fillWidth: true
            text: String(field.spec.help || "").replace(/<[^>]+>/g, "").slice(0, 400)
            wrapMode: Text.Wrap
            font.family: "Schibsted Grotesk"; font.pixelSize: 12
            color: sheet.c.muted
        }
    }
}
