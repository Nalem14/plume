// Plume's settings (the gear of the column, Ctrl+,), as in the Ornis app: the sections on the left, one page each.
// Those of the module shown: Courrier (its mailboxes, reading, writing, privacy), Agenda; then the account, with
// Plume's start and updates. Narrow, the sections become a row of tabs above the page. Every choice applies at once.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import "../components"
import "../calendar"
import "../mail"

Popup {
    id: dialog
    readonly property var c: theme.c
    readonly property bool narrow: width < 680
    // the module shown (in the suite, the one open; in an app of Orneos OS, the app's)
    readonly property bool mailShown: plume.module === "mail"
    readonly property bool calendarShown: plume.module === "calendar"
    readonly property var tabs: (mailShown ? [
        { key: "boxes", icon: "inbox", text: plume.t.settings_tab_boxes },
        { key: "reading", icon: "mail", text: plume.t.settings_tab_reading },
        { key: "writing", icon: "edit", text: plume.t.settings_tab_writing },
        { key: "rules", icon: "filter", text: plume.t.settings_tab_rules },
        { key: "ornis", icon: "ornis", text: OrnisMail.t("setOrnisNav") },
        { key: "privacy", icon: "shield", text: plume.t.settings_tab_privacy }
    ] : calendarShown ? [
        { key: "calendar", icon: "calendar", text: plume.t.calendar }
    ] : []).concat((plume.keepRunning || updater.enabled) ? [{ key: "general", icon: "settings", text: plume.t.settings_tab_general }] : [],
                   [{ key: "notifications", icon: "bell", text: plume.t.settings_tab_notify },
                    { key: "account", icon: "user", text: plume.t.settings_tab_account },
                    { key: "about", icon: "info", text: plume.t.settings_tab_about }])
    property string tabKey: ""                 // kept from one opening to the next
    readonly property int tab: Math.max(0, tabs.findIndex(t => t.key === tabKey))
    readonly property string shown: tabs[tab].key

    function openAt(section) {
        if (section === "boxes" || section === "add_box")
            tabKey = "boxes"
        else if (tabs.some(t => t.key === section))     // « general »: the start, the updates; « about »
            tabKey = section
        open()
        if (section === "add_box")
            addBox.openFor()
    }
    // asked from here, not from a line: a list read again meanwhile makes its lines anew, and the answer of a line that is
    // gone does nothing
    function ask(title, text, button, go) {
        confirm.ask(title, text, [{ id: "cancel", text: plume.t.cancel }, { id: "go", text: button, kind: "danger" }], go)
    }
    function dropBox(box) { ask(plume.t.box_remove_title.replace("%1", box.address), plume.t.box_remove_text, plume.t.box_remove, () => mail.removeBox(box.key)) }
    function dropRule(rule) { ask(plume.t.rule_delete_title.replace("%1", rule.name), plume.t.rule_delete_text, plume.t.delete, () => mailrules.deleteFilter(rule.id)) }
    function dropQuick(box, action) {
        ask(plume.t.quick_delete_title.replace("%1", action.name), box === "orneos" ? plume.t.quick_delete_text : plume.t.quick_delete_here,
            plume.t.delete, () => mailrules.deleteQuick(box, action.id))
    }
    // the filters and the quick actions as the web left them
    onShownChanged: if (opened && shown === "rules") mailrules.refresh(true)
    onOpened: if (shown === "rules") mailrules.refresh(true)
    function go(index) { tabKey = tabs[(index + tabs.length) % tabs.length].key }
    onTabChanged: Qt.callLater(() => {                // narrow: the chosen tab scrolled into the row
        const b = tabRow.children[tab]
        if (!dialog.narrow || !b)
            return
        if (b.x < tabStrip.contentX)
            tabStrip.contentX = b.x
        else if (b.x + b.width > tabStrip.contentX + tabStrip.width)
            tabStrip.contentX = Math.min(tabStrip.contentWidth - tabStrip.width, b.x + b.width - tabStrip.width)
    })

    parent: Overlay.overlay
    anchors.centerIn: parent
    modal: true
    focus: true
    padding: 0
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    width: Math.min(tabs.length > 1 ? 880 : 640, parent ? parent.width - 48 : 880)
    height: Math.min(640, parent ? parent.height - 48 : 640)

    Overlay.modal: Rectangle { color: dialog.c.scrim }
    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 140; easing.type: Easing.OutCubic }
            NumberAnimation { property: "scale"; from: 0.98; to: 1; duration: 140; easing.type: Easing.OutCubic }
        }
    }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 100 } }
    background: Item {
        RectangularShadow { anchors.fill: card; radius: card.radius; blur: 40; offset.y: 16; color: dialog.c.shadow }
        Rectangle { id: card; anchors.fill: parent; radius: 14; color: dialog.c.overlay; border.width: 1; border.color: dialog.c.overlayLine }
    }

    // keyboard: Ctrl+Tab / Ctrl+Shift+Tab or the arrows on the list go from section to section
    Shortcut { sequence: "Ctrl+Tab"; enabled: dialog.opened; onActivated: dialog.go(dialog.tab + 1) }
    Shortcut { sequence: "Ctrl+Shift+Tab"; enabled: dialog.opened; onActivated: dialog.go(dialog.tab - 1) }

    // a heading between groups
    component Heading: Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        Layout.topMargin: 14
        font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
        font.capitalization: Font.AllUppercase; font.letterSpacing: 0.4
        color: dialog.c.muted
    }
    // a line under a heading, saying what the group is for
    component Lead: Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        lineHeight: 1.2
        font.family: "Schibsted Grotesk"; font.pixelSize: 13
        color: dialog.c.muted
    }
    // options that go together, on a card
    component Group: Rectangle {
        default property alias rows: groupBody.data
        Layout.fillWidth: true
        implicitHeight: groupBody.implicitHeight + 28
        radius: 10
        color: dialog.c.card
        border.width: 1; border.color: dialog.c.hairline
        ColumnLayout {
            id: groupBody
            x: 16; y: 14
            width: parent.width - 32
            spacing: 14
        }
    }
    // the label of a row and its line on why
    component Label_: ColumnLayout {
        property string label
        property string hint
        Layout.fillWidth: true
        spacing: 2
        Text {
            textFormat: Text.PlainText
            visible: parent.label !== ""
            Layout.fillWidth: true
            text: parent.label
            wrapMode: Text.Wrap
            font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Medium
            color: dialog.c.text
        }
        Text {
            textFormat: Text.PlainText
            visible: parent.hint !== ""
            Layout.fillWidth: true
            text: parent.hint
            wrapMode: Text.Wrap
            font.family: "Schibsted Grotesk"; font.pixelSize: 12
            color: dialog.c.muted
        }
    }
    // one option: what it does, a line on why, the switch on the right
    component Option: RowLayout {
        id: option
        property string label
        property string hint
        property bool checked
        signal toggled(bool value)
        Layout.fillWidth: true
        spacing: 16
        Label_ { label: option.label; hint: option.hint }
        OSwitch {
            checked: option.checked
            Accessible.name: option.label
            onToggled: option.toggled(checked)
        }
    }
    // one choice among a few: what it sets, the list on the right
    component Choice: RowLayout {
        id: choice
        property string label
        property string hint
        property var options: []            // [{text, value}]
        property var value
        signal picked(var value)
        Layout.fillWidth: true
        spacing: 16
        Label_ { label: choice.label; hint: choice.hint }
        OComboBox {
            Layout.preferredWidth: 220
            model: choice.options
            Accessible.name: choice.label
            onModelChanged: select(choice.value)
            Component.onCompleted: select(choice.value)
            onActivated: choice.picked(currentValue)
        }
    }
    component Line_: Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: dialog.c.hairline }
    // a mailbox: its mark, its address and what it is, its buttons
    component BoxRow: RowLayout {
        id: boxRow
        property string address
        property string detail
        property bool warn
        property string icon: "inbox"
        property color mark: dialog.c.hover
        property color markInk: dialog.c.text
        default property alias buttons: boxButtons.data
        Layout.fillWidth: true
        spacing: 12
        Rectangle {
            implicitWidth: 34; implicitHeight: 34; radius: 8
            color: boxRow.mark
            Icon { anchors.centerIn: parent; name: boxRow.icon; size: 18; color: boxRow.markInk }
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0
            Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: boxRow.address; elide: Text.ElideMiddle; font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Medium; color: dialog.c.text }
            Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: boxRow.detail; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: boxRow.warn ? dialog.c.danger : dialog.c.muted }
        }
        RowLayout { id: boxButtons; spacing: 4 }
    }

    // a section of the list on the left (or a tab of the row, narrow)
    component TabButton: AbstractButton {
        id: tb
        required property int index
        required property var modelData
        readonly property bool current: dialog.tab === index
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        implicitHeight: 36
        implicitWidth: tbRow.implicitWidth + 24
        onClicked: dialog.tabKey = modelData.key
        Keys.onDownPressed: dialog.go(Math.min(dialog.tabs.length - 1, dialog.tab + 1))
        Keys.onUpPressed: dialog.go(Math.max(0, dialog.tab - 1))
        Accessible.role: Accessible.PageTab
        Accessible.name: modelData.text
        Accessible.selected: current
        background: Rectangle {
            radius: 8
            color: tb.current ? dialog.c.tint : tb.hovered ? dialog.c.hover : "transparent"
            border.width: tb.visualFocus ? 2 : 0; border.color: dialog.c.saffron
        }
        contentItem: Item {
            RowLayout {
                id: tbRow
                anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12
                spacing: 10
                Icon { name: tb.modelData.icon; size: 17; color: tb.current ? dialog.c.tintText : dialog.c.muted }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: tb.modelData.text
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                    font.weight: tb.current ? Font.DemiBold : Font.Normal
                    color: tb.current ? dialog.c.tintText : dialog.c.text
                }
            }
        }
    }
    // a page: its content scrolls under a fixed title; only the one shown is made
    component Page: Loader {
        id: pageLoader
        property string key
        default property Component body
        active: dialog.opened && dialog.shown === key
        visible: active
        Layout.fillWidth: true
        Layout.fillHeight: true
        sourceComponent: ScrollView {
            id: page
            contentWidth: availableWidth
            contentHeight: pageBody.implicitHeight + 36
            clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            ColumnLayout {
                id: pageBody
                x: dialog.narrow ? 20 : 28; y: 4
                width: Math.min(page.availableWidth - 2 * x, 620)
                spacing: 12
                Loader { Layout.fillWidth: true; sourceComponent: pageLoader.body }
            }
        }
    }

    contentItem: RowLayout {
        spacing: 0
        Accessible.role: Accessible.Dialog
        Accessible.name: plume.t.settings
        // ---- the sections ------------------------------------------------------------------------------------
        Rectangle {
            visible: !dialog.narrow && dialog.tabs.length > 1
            Layout.fillHeight: true
            Layout.preferredWidth: 232
            radius: 14
            color: dialog.c.chrome
            Rectangle { anchors.right: parent.right; width: 14; height: parent.height; color: parent.color }   // square on the page side
            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: dialog.c.hairline }
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 12; anchors.topMargin: 18
                spacing: 2
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    Layout.leftMargin: 10; Layout.bottomMargin: 12
                    text: plume.t.settings
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 18; font.weight: Font.DemiBold
                    color: dialog.c.text
                }
                Repeater {
                    model: dialog.tabs
                    TabButton { Layout.fillWidth: true }
                }
                Item { Layout.fillHeight: true }
            }
        }
        // ---- the page ----------------------------------------------------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: dialog.narrow ? 20 : 28; Layout.rightMargin: 12
                Layout.topMargin: 14; Layout.bottomMargin: 6
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: dialog.narrow || dialog.tabs.length === 1 ? plume.t.settings : dialog.tabs[dialog.tab].text
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 20; font.weight: Font.DemiBold
                    color: dialog.c.text
                    Accessible.role: Accessible.Heading
                }
                OButton { kind: "quiet"; iconName: "close"; tip: plume.t.close; height_: 32; onClicked: dialog.close() }
            }
            Flickable {                                   // narrow: the sections as a row of tabs
                id: tabStrip
                visible: dialog.narrow && dialog.tabs.length > 1
                Layout.fillWidth: true
                Layout.preferredHeight: 44
                Layout.leftMargin: 14; Layout.rightMargin: 14
                contentWidth: tabRow.implicitWidth
                flickableDirection: Flickable.HorizontalFlick
                boundsBehavior: Flickable.StopAtBounds
                clip: true
                Row {
                    id: tabRow
                    spacing: 4
                    Repeater { model: dialog.narrow ? dialog.tabs : []; TabButton {} }
                }
            }
            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: dialog.c.hairline; visible: tabStrip.visible }
            Item { Layout.preferredHeight: 6 }

            // ---- Courrier: the mailboxes Plume reads -----------------------------------------------------------
            Page {
                key: "boxes"
                ColumnLayout {
                    spacing: 12
                    Group {
                        // the Orneos mailbox, always first
                        BoxRow {
                            address: mail.account.address || plume.profile.email || ""
                            detail: plume.t.box_orneos
                            icon: "mail"; mark: dialog.c.tint; markInk: dialog.c.accent
                            OButton {
                                // its name only shows above its folders once there are other mailboxes
                                visible: mail.boxes.length > 0
                                kind: "quiet"; height_: 30; implicitWidth: 30; iconName: "edit"; iconSize: 15
                                tip: plume.t.box_rename
                                onClicked: renamePrompt.ask(plume.t.box_rename_title, plume.t.box_rename_text, "", mail.boxLabel("orneos"),
                                                            plume.t.box_rename_go, value => mail.renameBox("orneos", value))
                            }
                        }
                        Repeater {
                            model: mail.boxes
                            BoxRow {
                                id: boxRow
                                required property var modelData
                                readonly property string status: modelData.status
                                address: modelData.address
                                detail: status === "auth" ? (modelData.oauth ? plume.t.box_status_oauth : plume.t.box_status_auth)
                                    : status === "offline" ? plume.t.box_status_offline
                                    : status === "connecting" ? plume.t.box_status_connecting
                                    : modelData.imapHost
                                warn: status === "auth"
                                icon: status === "ready" ? "inbox" : "lock"
                                mark: status === "ready" ? dialog.c.hover : dialog.c.saffronTint
                                markInk: status === "ready" ? dialog.c.text : dialog.c.saffronInk
                                OButton {
                                    visible: boxRow.status === "auth"
                                    height_: 30; text: boxRow.modelData.oauth ? plume.t.box_reconnect : plume.t.box_password
                                    onClicked: boxRow.modelData.oauth ? addBox.openReconnect(boxRow.modelData) : addBox.openPassword(boxRow.modelData)
                                }
                                OButton {
                                    kind: "quiet"; height_: 30; implicitWidth: 30; iconName: "edit"; iconSize: 15
                                    tip: plume.t.box_rename
                                    onClicked: renamePrompt.ask(plume.t.box_rename_title, plume.t.box_rename_text, "", mail.boxLabel(boxRow.modelData.key),
                                                                plume.t.box_rename_go, value => mail.renameBox(boxRow.modelData.key, value))
                                }
                                OButton {
                                    visible: !boxRow.modelData.oauth
                                    kind: "quiet"; height_: 30; implicitWidth: 30; iconName: "settings"; iconSize: 15
                                    tip: plume.t.box_servers
                                    onClicked: addBox.openServers(boxRow.modelData)
                                }
                                OButton {
                                    kind: "quiet"; height_: 30; implicitWidth: 30; iconName: "trash"; iconSize: 15; danger: true
                                    tip: plume.t.box_remove
                                    onClicked: dialog.dropBox(boxRow.modelData)
                                }
                            }
                        }
                    }
                    OButton {
                        enabled: mail.state === "ready"
                        iconName: "plus"; text: plume.t.box_add
                        onClicked: addBox.openFor()
                    }
                    Lead { text: plume.t.box_add_hint }
                    Heading { text: plume.t.sent_copy }
                    Group {
                        Option {
                            objectName: "sentCopy"
                            label: mail.boxes.length ? mail.boxLabel("orneos") : plume.t.sent_copy_on
                            hint: plume.t.sent_copy_hint
                            checked: mail.account.saveSent !== false
                            onToggled: value => mail.setSaveSent("orneos", value)
                        }
                        Repeater {
                            model: mail.boxes
                            Option {
                                required property var modelData
                                label: mail.boxLabel(modelData.key)
                                hint: modelData.oauth ? plume.t.sent_copy_kept : ""
                                checked: modelData.saveSent
                                onToggled: value => mail.setSaveSent(modelData.key, value)
                            }
                        }
                    }
                }
            }

            // ---- Courrier: the filters of the server, the quick actions (mailrules.py) ------------------------------
            Page {
                key: "rules"
                ColumnLayout {
                    spacing: 12
                    Heading { text: plume.t.rules; Layout.topMargin: 0 }
                    Lead { text: plume.t.rules_hint + (mail.boxes.length ? " " + plume.t.rules_here : "") }
                    Group {
                        Label_ { visible: mailrules.state === "loading" || (mailrules.state === "ready" && !mailrules.filters.length); hint: mailrules.state === "loading" ? plume.t.rules_loading : plume.t.rules_none }
                        RowLayout {
                            visible: mailrules.state === "failed"
                            Layout.fillWidth: true
                            spacing: 12
                            Label_ { label: plume.t.rules_unread }
                            OButton { height_: 30; iconName: "refresh"; text: plume.t.rules_retry; onClicked: mailrules.refresh(true) }
                        }
                        Repeater {
                            model: mailrules.filters
                            RowLayout {
                                id: rule
                                required property var modelData
                                required property int index
                                objectName: "ruleRow"
                                Layout.fillWidth: true
                                spacing: 10
                                OSwitch {
                                    checked: rule.modelData.enable !== false
                                    Accessible.name: plume.t.rule_active.replace("%1", rule.modelData.name)
                                    onToggled: mailrules.enableFilter(rule.modelData.id, checked)
                                }
                                Label_ { Layout.leftMargin: 4; opacity: rule.modelData.enable !== false ? 1 : 0.6; label: rule.modelData.name || plume.t.rule_new; hint: rule.modelData.summary }
                                OButton { visible: rule.index > 0; kind: "quiet"; height_: 30; implicitWidth: 30; iconName: "arrowUp"; iconSize: 14; tip: plume.t.rule_up; onClicked: mailrules.raiseFilter(rule.modelData.id) }
                                OButton { kind: "quiet"; height_: 30; implicitWidth: 30; iconName: "edit"; iconSize: 15; tip: plume.t.rule_edit; onClicked: ruleEditor.openFor(rule.modelData) }
                                OButton {
                                    kind: "quiet"; height_: 30; implicitWidth: 30; iconName: "trash"; iconSize: 15; danger: true; tip: plume.t.delete
                                    onClicked: dialog.dropRule(rule.modelData)
                                }
                            }
                        }
                    }
                    OButton { objectName: "ruleAdd"; enabled: mailrules.state === "ready"; iconName: "plus"; text: plume.t.rule_new; onClicked: ruleEditor.openFor(null) }

                    Heading { text: plume.t.quick }
                    Lead { text: plume.t.quick_intro + (mail.boxes.length ? " " + plume.t.quick_here : "") }
                    Group {
                        id: quickGroup
                        readonly property var entries: {
                            let out = []
                            for (const key of ["orneos"].concat(Array.from(mail.boxes).map(b => b.key)))
                                out = out.concat(Array.from(mailrules.quick[key] || []).map(a => ({ box: key, action: a })))
                            return out
                        }
                        Label_ { visible: !quickGroup.entries.length; hint: plume.t.quick_none }
                        Repeater {
                            model: quickGroup.entries
                            RowLayout {
                                id: quickRow
                                required property var modelData
                                readonly property var action: modelData.action
                                objectName: "quickRow"
                                Layout.fillWidth: true
                                spacing: 10
                                Icon { name: "bolt"; size: 17; color: dialog.c.accent }
                                Label_ { label: quickRow.action.name; hint: quickRow.action.summary + (mail.boxes.length ? "  ·  " + mail.boxLabel(quickRow.modelData.box) : "") }
                                OButton { kind: "quiet"; height_: 30; implicitWidth: 30; iconName: "edit"; iconSize: 15; tip: plume.t.quick_edit; onClicked: quickEditor.openFor(quickRow.modelData.box, quickRow.action) }
                                OButton {
                                    kind: "quiet"; height_: 30; implicitWidth: 30; iconName: "trash"; iconSize: 15; danger: true; tip: plume.t.delete
                                    onClicked: dialog.dropQuick(quickRow.modelData.box, quickRow.action)
                                }
                            }
                        }
                    }
                    OButton { objectName: "quickNew"; iconName: "plus"; text: plume.t.quick_new; onClicked: quickEditor.openFor("orneos", null) }
                }
            }

            // ---- Courrier: reading -------------------------------------------------------------------------
            Page {
                key: "reading"
                ColumnLayout {
                    spacing: 12
                    Heading { text: plume.t.settings_new_mail; Layout.topMargin: 0 }
                    Group {
                        Option {
                            label: plume.t.pref_notify
                            hint: plume.t.pref_notify_hint
                            checked: mail.notifyNew
                            onToggled: value => mail.notifyNew = value
                        }
                    }
                    Heading { text: plume.t.settings_list }
                    Group {
                        Option {
                            label: plume.t.pref_threads
                            hint: plume.t.pref_threads_hint
                            checked: mail.conversations
                            onToggled: value => mail.conversations = value
                        }
                        Line_ {}
                        Option {
                            visible: mail.conversations
                            label: plume.t.pref_thread_oldest
                            hint: plume.t.pref_thread_oldest_hint
                            checked: !!plume.prefs.mail_thread_oldest
                            onToggled: value => { plume.setPref("mail_thread_oldest", value); mail.redraw() }
                        }
                        Line_ { visible: mail.conversations }
                        Choice {
                            label: plume.t.pref_read_delay
                            hint: plume.t.pref_read_delay_hint
                            options: [0, 2, 5].map(v => ({ text: plume.t["read_delay_" + v], value: v }))
                            value: plume.prefs.mail_read_delay || 0
                            onPicked: value => plume.setPref("mail_read_delay", value)
                        }
                        Line_ {}
                        Option {
                            label: plume.t.pref_advance
                            hint: plume.t.pref_advance_hint
                            checked: !!plume.prefs.mail_advance
                            onToggled: value => plume.setPref("mail_advance", value)
                        }
                    }
                }
            }

            // ---- Courrier: writing -------------------------------------------------------------------------
            Page {
                key: "writing"
                ColumnLayout {
                    spacing: 12
                    Heading { text: plume.t.settings_sending; Layout.topMargin: 0 }
                    Group {
                        Option {
                            label: plume.t.pref_attach_check
                            hint: plume.t.pref_attach_check_hint
                            checked: plume.prefs.mail_attach_check !== false
                            onToggled: value => plume.setPref("mail_attach_check", value)
                        }
                        Option {
                            label: plume.t.pref_smart_from
                            hint: plume.t.pref_smart_from_hint
                            checked: plume.prefs.mail_smart_from !== false
                            onToggled: value => plume.setPref("mail_smart_from", value)
                        }
                        Option {
                            label: plume.t.pref_spell
                            hint: plume.t.pref_spell_hint
                            checked: plume.prefs.mail_spell !== false
                            onToggled: value => plume.setPref("mail_spell", value)
                        }
                    }
                    Heading { text: plume.t.settings_signatures }
                    Group {
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 16
                            Label_ { hint: plume.t.signatures_lead }
                            OButton { enabled: mail.state === "ready"; iconName: "signature"; text: plume.t.signatures; onClicked: signatures.openFor("") }
                        }
                    }
                    Heading { text: plume.t.templates }
                    Group {
                        Label_ { hint: mail.templates.length ? plume.t.templates_lead : plume.t.templates_none + " " + plume.t.templates_lead }
                        Repeater {
                            model: mail.templates
                            RowLayout {
                                id: templateRow
                                required property var modelData
                                Layout.fillWidth: true
                                spacing: 10
                                Icon { name: "quote"; size: 16; color: dialog.c.muted }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 0
                                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: templateRow.modelData.name; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Medium; color: dialog.c.text }
                                    Text {
                                        textFormat: Text.PlainText
                                        visible: !!templateRow.modelData.subject
                                        Layout.fillWidth: true
                                        text: templateRow.modelData.subject || ""
                                        elide: Text.ElideRight
                                        font.family: "Schibsted Grotesk"; font.pixelSize: 12
                                        color: dialog.c.muted
                                    }
                                }
                                OButton {
                                    kind: "quiet"; height_: 28; implicitWidth: 28; iconName: "trash"; iconSize: 14; danger: true
                                    tip: plume.t.template_delete.replace("%1", templateRow.modelData.name)
                                    onClicked: {
                                        const name = templateRow.modelData.name
                                        confirm.ask(plume.t.template_delete_title.replace("%1", name), plume.t.template_delete_text,
                                                    [{ id: "cancel", text: plume.t.cancel }, { id: "go", text: plume.t.delete, kind: "danger" }],
                                                    () => mail.deleteTemplate(name))
                                    }
                                }
                            }
                        }
                    }
                    Heading { text: plume.t.settings_away }
                    Group {
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 16
                            Label_ { hint: plume.t.autoreply_lead }
                            OButton { iconName: "reply"; text: plume.t.autoreply; onClicked: mail.openAutoreply() }
                        }
                    }
                }
            }

            // ---- Courrier: Ornis (its aids, how I write to each) ----------------------------------------------
            Page {
                key: "ornis"
                ColumnLayout {
                    spacing: 12
                    Heading { text: OrnisMail.t("setOrnis"); Layout.topMargin: 0 }
                    Group {
                        Repeater {
                            model: OrnisMail.aidList
                            ColumnLayout {
                                required property var modelData
                                required property int index
                                Layout.fillWidth: true
                                spacing: 14
                                Line_ { visible: index > 0 }
                                Option {
                                    objectName: "set_" + modelData[0]
                                    label: OrnisMail.t("aid_" + modelData[0])
                                    hint: OrnisMail.t("aid_" + modelData[0] + "_d")
                                    checked: OrnisMail.aid(modelData[0])
                                    onToggled: value => OrnisMail.setAid(modelData[0], value)
                                }
                            }
                        }
                    }
                    Lead { text: OrnisMail.t("aidsPrivacy") }
                    // people Ornis never reads by itself: an address, or a whole domain
                    Heading { text: OrnisMail.t("neverRead") }
                    Lead { text: OrnisMail.t("neverHint") }
                    Group {
                        id: never
                        property string wrong
                        function add() {
                            const more = OrnisMail.rules.parseNever(neverField.text)
                            wrong = more.length ? "" : OrnisMail.t("neverBad")
                            if (more.length) { OrnisMail.setNever(OrnisMail.never.concat(more)); neverField.text = "" }
                            neverField.forceActiveFocus()
                        }
                        Repeater {
                            model: OrnisMail.never
                            RowLayout {
                                required property string modelData
                                Layout.fillWidth: true
                                spacing: 10
                                Icon { name: "eyeOff"; size: 16; color: dialog.c.muted }
                                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: modelData.charAt(0) === "@" ? OrnisMail.t("neverDomain", { d: modelData.slice(1) }) : modelData; elide: Text.ElideMiddle; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: dialog.c.text }
                                OButton { kind: "quiet"; height_: 28; implicitWidth: 28; iconName: "close"; iconSize: 11; tip: OrnisMail.t("neverRemove"); onClicked: OrnisMail.setNever(OrnisMail.never.filter(x => x !== modelData)) }
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8
                            OTextField { id: neverField; objectName: "neverField"; Layout.fillWidth: true; placeholderText: OrnisMail.t("neverPh"); onAccepted: never.add(); onTextChanged: never.wrong = "" }
                            OButton { text: OrnisMail.t("neverAdd"); enabled: neverField.text.trim() !== ""; onClicked: never.add() }
                        }
                        Text { textFormat: Text.PlainText; visible: never.wrong !== ""; Layout.fillWidth: true; text: never.wrong; wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: dialog.c.danger; Accessible.role: Accessible.AlertMessage; Accessible.name: text }
                    }
                    // « Je lis cette langue », « Je connais ce compte »: to take back
                    Heading { visible: learned.visible; text: OrnisMail.t("learned") }
                    Lead { visible: learned.visible; text: OrnisMail.t("learnedHint") }
                    Group {
                        id: learned
                        objectName: "ornisLearned"
                        readonly property int ribs: OrnisMail.ribs.length
                        visible: OrnisMail.reads.length > 0 || ribs > 0
                        Repeater {
                            model: OrnisMail.reads.concat(learned.ribs ? [""] : [])
                            RowLayout {
                                required property string modelData
                                Layout.fillWidth: true
                                spacing: 10
                                Icon { name: modelData ? "globe" : "check"; size: 16; color: dialog.c.muted }
                                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: modelData ? OrnisMail.t("learnedLang", { l: OrnisMail.langName(modelData) }) : OrnisMail.n("learnedRib", learned.ribs); elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: dialog.c.text }
                                OButton { objectName: "learnedLess"; kind: "quiet"; height_: 28; implicitWidth: 28; iconName: "close"; iconSize: 11; tip: OrnisMail.t("neverRemove"); onClicked: modelData ? OrnisMail.readsLang(modelData, false) : mailornis.forgetRibs() }
                            }
                        }
                    }
                    Heading { visible: tones.shown; text: OrnisMail.t("tones") }
                    Lead { visible: tones.shown; text: OrnisMail.t(tones.list.length ? "tonesHint" : "tonesNone") }
                    Group {
                        id: tones
                        readonly property var list: OrnisMail.plain(mailornis.toneList) || []
                        readonly property bool shown: OrnisMail.aid("tone") || list.length > 0
                        visible: list.length > 0
                        Repeater {
                            model: tones.list
                            AbstractButton {
                                id: tone
                                objectName: "toneRow"
                                required property var modelData
                                readonly property string who: modelData.key === "*" ? OrnisMail.t("toneYours") : OrnisMail.rules.labelOf(modelData.card.label, modelData.key) || modelData.key.split(",").join(", ")
                                readonly property var names: OrnisMail.toneNames(modelData.key, modelData.card.label || "", modelData.card)
                                Layout.fillWidth: true
                                Layout.margins: -6
                                implicitHeight: Math.max(48, contentItem.implicitHeight + 14)
                                hoverEnabled: true
                                Accessible.name: who
                                onClicked: toneSheet.show_(modelData.box, modelData.key, who)
                                background: Rectangle { radius: 8; color: tone.hovered ? dialog.c.hover : "transparent"; border.width: tone.visualFocus ? 2 : 0; border.color: dialog.c.saffron }
                                contentItem: RowLayout {
                                    spacing: 10
                                    Icon { Layout.leftMargin: 6; name: tone.modelData.key.indexOf(",") > 0 ? "people" : "user"; size: 17; color: dialog.c.accent }
                                    Label_ {
                                        label: tone.who
                                        hint: [tone.modelData.card.address, OrnisMail.toneShown(tone.modelData.card.greeting, tone.names), OrnisMail.toneShown(tone.modelData.card.closing, tone.names)]
                                              .map(x => String(x || "").replace(/\s+/g, " ").replace(/,\s*$/, "")).filter(x => x).join(" · ") + (tone.modelData.here ? "  ·  " + plume.t.ornis_tone_here : "")
                                    }
                                    Icon { Layout.rightMargin: 6; name: "chevronRight"; size: 14; color: dialog.c.faint }
                                }
                            }
                        }
                    }
                    OButton {
                        visible: tones.list.length > 0
                        kind: "quiet"; danger: true; iconName: "trash"; text: OrnisMail.t("tonesForget")
                        onClicked: confirm.ask(OrnisMail.t("tonesForget"), OrnisMail.t("tonesForgetText"),
                                              [{ id: "cancel", text: plume.t.cancel }, { id: "go", text: OrnisMail.t("tonesForget"), kind: "danger" }], () => mailornis.forgetTones())
                    }
                }
            }

            // ---- Courrier: privacy --------------------------------------------------------------------------
            Page {
                key: "privacy"
                ColumnLayout {
                    spacing: 12
                    Heading { text: plume.t.settings_safety; Layout.topMargin: 0 }
                    Group {
                        Option {
                            label: plume.t.pref_confirm
                            hint: plume.t.pref_confirm_hint
                            checked: !!plume.prefs.mail_confirm
                            onToggled: value => plume.setPref("mail_confirm", value)
                        }
                    }
                    // the senders whose pictures load on their own: one can be taken off
                    Heading { text: plume.t.trusted_senders }
                    Group {
                        Option {
                            label: plume.t.pref_images_always
                            hint: plume.t.pref_images_always_hint
                            checked: !!plume.prefs.mail_images_always
                            onToggled: value => { plume.setPref("mail_images_always", value); mail.redraw() }
                        }
                        Label_ { hint: mail.trustedSenders.length ? plume.t.trusted_senders_hint : plume.t.trusted_none }
                        Repeater {
                            model: mail.trustedSenders
                            RowLayout {
                                required property string modelData
                                Layout.fillWidth: true
                                spacing: 10
                                Icon { name: "image"; size: 16; color: dialog.c.muted }
                                Text {
                                    textFormat: Text.PlainText
                                    Layout.fillWidth: true
                                    text: parent.modelData
                                    elide: Text.ElideMiddle
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                                    color: dialog.c.text
                                }
                                OButton {
                                    kind: "quiet"; height_: 28; implicitWidth: 28; iconName: "close"; iconSize: 12
                                    tip: plume.t.trusted_remove
                                    onClicked: mail.untrust(parent.modelData)
                                }
                            }
                        }
                    }
                }
            }

            // ---- Agenda: the settings of the account, the same as in the browser (AgendaSettings.qml) -----------
            Page {
                key: "calendar"
                AgendaSettings { onWanted: what => { dialog.close(); plume.calendarRequested(what, "") } }
            }

            // ---- Notifications: what tells you while you look elsewhere (alerts.py, shared with Meet) -----------
            Page {
                key: "notifications"
                ColumnLayout {
                    spacing: 12
                    Lead { text: plume.t.notify_lead; Layout.topMargin: 0 }
                    Heading { text: plume.t.notify_messages }
                    Group {
                        Choice {
                            visible: plume.modules.indexOf("meet") >= 0
                            label: plume.t.notify_meet
                            hint: plume.t.notify_meet_hint
                            value: plume.notifyPrefs.meet
                            options: [{ text: plume.t.notify_meet_all, value: "all" }, { text: plume.t.notify_meet_direct, value: "direct" },
                                      { text: plume.t.notify_meet_none, value: "none" }]
                            onPicked: value => plume.setNotify("meet", value)
                        }
                        Line_ { visible: plume.modules.indexOf("meet") >= 0 }
                        Option {
                            label: plume.t.pref_notify
                            hint: plume.t.pref_notify_hint
                            checked: mail.notifyNew
                            onToggled: value => mail.notifyNew = value
                        }
                    }
                    Heading { text: plume.t.notify_sound }
                    Group {
                        Choice {
                                label: plume.t.notify_sound_label
                                hint: plume.t.notify_sound_hint
                                value: plume.notifyPrefs.sound
                                options: [{ text: plume.t.notify_sound_plume, value: "plume" }, { text: plume.t.notify_sound_soft, value: "soft" },
                                          { text: plume.t.notify_sound_none, value: "none" }]
                                onPicked: value => { plume.setNotify("sound", value); if (value !== "none") plume.testSound(value === "soft" ? "soft" : "message") }
                        }
                        RowLayout {
                            spacing: 8
                            OButton { height_: 30; iconName: "play"; text: plume.t.notify_try_message; onClicked: plume.testSound(plume.notifyPrefs.sound === "soft" ? "soft" : "message") }
                            OButton { height_: 30; iconName: "play"; text: plume.t.notify_try_mail; onClicked: plume.testSound(plume.notifyPrefs.sound === "soft" ? "soft" : "mail") }
                        }
                    }
                    Heading { text: plume.t.notify_quiet }
                    Group {
                        Option {
                            label: plume.t.notify_quiet_label
                            hint: plume.t.notify_quiet_hint
                            checked: plume.notifyPrefs.quiet
                            onToggled: value => plume.setNotify("quiet", value)
                        }
                        RowLayout {
                            visible: plume.notifyPrefs.quiet
                            Layout.fillWidth: true
                            spacing: 8
                            Text { textFormat: Text.PlainText; text: plume.t.notify_quiet_from; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: dialog.c.text }
                            TimeField { value: plume.notifyPrefs.quiet_from; onValueChanged: if (value !== plume.notifyPrefs.quiet_from) plume.setNotify("quiet_from", value) }
                            Text { textFormat: Text.PlainText; text: plume.t.notify_quiet_to; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: dialog.c.text }
                            TimeField { value: plume.notifyPrefs.quiet_to; onValueChanged: if (value !== plume.notifyPrefs.quiet_to) plume.setNotify("quiet_to", value) }
                            Item { Layout.fillWidth: true }
                        }
                        Line_ { visible: plume.notifyPrefs.quiet }
                        Option {
                            visible: plume.notifyPrefs.quiet
                            label: plume.t.notify_quiet_weekend
                            checked: plume.notifyPrefs.quiet_weekend
                            onToggled: value => plume.setNotify("quiet_weekend", value)
                        }
                    }
                }
            }

            // ---- the account, and Plume itself ------------------------------------------------------------------
            Page {
                key: "account"
                ColumnLayout {
                    spacing: 12
                    Heading { text: plume.t.account; Layout.topMargin: 0 }
                    Group {
                        BoxRow {
                            address: plume.profile.name || plume.profile.email || ""
                            detail: plume.profile.name ? plume.profile.email || "" : ""
                            icon: "user"; mark: dialog.c.tint; markInk: dialog.c.accent
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 8
                            OButton { iconName: "user"; text: plume.t.account_manage; onClicked: plume.openAccount() }
                            OButton { visible: !signin.canSignOut; kind: "quiet"; iconName: "refresh"; text: plume.t.reconnect; onClicked: plume.openConnect() }
                            // Plume signed this computer in (no Orneos Connect): it signs it out too
                            OButton {
                                visible: signin.canSignOut
                                kind: "quiet"; iconName: "lock"; text: plume.t.sign_out
                                onClicked: confirm.ask(plume.t.sign_out_title, plume.t.sign_out_text,
                                                       [{ id: "cancel", text: plume.t.cancel }, { id: "yes", text: plume.t.sign_out, kind: "danger" }],
                                                       () => { dialog.close(); signin.signOut() })
                            }
                        }
                    }
                    // « Votre formule » (plume_core/promo.py › account, written by orneos.eu in the account's language):
                    // the plan, the space used, the way up and the subscription on the account page
                    Heading { visible: !!promo.account; text: promo.account ? promo.account.title || "" : "" }
                    Group {
                        visible: !!promo.account
                        Label_ {
                            label: promo.account ? promo.account.plan || "" : ""
                            hint: promo.account && promo.account.offered_until ? promo.account.offered_until : ""
                        }
                        Repeater {
                            model: promo.account ? [promo.account.drive, promo.account.mail].filter(u => !!u) : []
                            delegate: ColumnLayout {
                                id: gauge
                                required property var modelData
                                Layout.fillWidth: true
                                spacing: 5
                                RowLayout {
                                    Layout.fillWidth: true
                                    Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: gauge.modelData.label; font.pixelSize: 13; color: dialog.c.text }
                                    Text { textFormat: Text.PlainText; text: gauge.modelData.text; font.pixelSize: 12; color: dialog.c.muted }
                                }
                                Rectangle {
                                    Layout.fillWidth: true
                                    implicitHeight: 6; radius: 3
                                    color: dialog.c.hairline
                                    Rectangle {
                                        width: Math.max(gauge.modelData.pct > 0 ? 6 : 0, parent.width * gauge.modelData.pct / 100)
                                        height: parent.height; radius: 3
                                        color: gauge.modelData.pct >= 90 ? dialog.c.danger : gauge.modelData.pct >= 80 ? dialog.c.saffron : dialog.c.accent
                                    }
                                }
                            }
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 8
                            OButton {
                                objectName: "planUpgrade"
                                visible: !!(promo.account && promo.account.cta && promo.account.url)
                                kind: "primary"; iconName: "sparkle"
                                text: promo.account && promo.account.cta ? promo.account.cta : ""
                                onClicked: promo.openUrl(promo.account.url)
                            }
                            OButton {
                                visible: !!(promo.account && promo.account.manage_url)
                                kind: "quiet"; iconName: "link"
                                text: promo.account ? promo.account.manage || "" : ""
                                onClicked: promo.openUrl(promo.account.manage_url)
                            }
                        }
                    }
                }
            }

            // ---- Plume itself: its start with the session, its updates ------------------------------------------
            Page {
                key: "general"
                ColumnLayout {
                    spacing: 12
                    // Windows, macOS, Linux without Orneos OS: Plume in the tray can open with the session (the
                    // tray's entry too); on Orneos OS, the system's apps already do
                    Heading { visible: plume.keepRunning; text: plume.t.settings_startup; Layout.topMargin: 0 }
                    Group {
                        visible: plume.keepRunning
                        Option {
                            label: plume.t.tray_autostart
                            hint: plume.t.pref_autostart_hint
                            checked: plume.autostart
                            onToggled: value => plume.setAutostart(value)
                        }
                    }
                    // Windows, macOS, AppImage: Plume updates itself (updater.py); the packages of the system follow theirs
                    Heading { visible: updater.enabled; text: plume.t.updates; Layout.topMargin: plume.keepRunning ? 14 : 0 }
                    Group {
                        visible: updater.enabled
                        Label_ { label: plume.t.update_current.replace("%1", updater.current); hint: plume.t.update_auto }
                        // « Rechercher les mises à jour »: what it finds, then the download, then « Mettre à jour »
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12
                            OButton {
                                objectName: "checkUpdates"
                                visible: updater.state !== "ready"
                                kind: "secondary"; iconName: "refresh"
                                text: plume.t.update_check
                                enabled: updater.status !== "checking" && updater.state !== "downloading"
                                onClicked: updater.checkNow()
                            }
                            OButton {
                                visible: updater.state === "ready"
                                kind: "primary"; iconName: "download"
                                text: updater.replaces ? plume.t.update_now : plume.t.update_install
                                onClicked: { dialog.close(); updater.installNow() }
                            }
                            BusyIndicator {
                                visible: updater.status === "checking" || updater.state === "downloading"
                                running: visible
                                implicitWidth: 20; implicitHeight: 20
                            }
                            Text {
                                Layout.fillWidth: true
                                textFormat: Text.PlainText
                                wrapMode: Text.Wrap
                                font.pixelSize: 13
                                text: updater.state === "ready" ? plume.t.update_ready.replace("%1", updater.version)
                                    : updater.state === "downloading" ? plume.t.update_downloading_pct.replace("%1", updater.version).replace("%2", Math.round(updater.progress * 100))
                                    : updater.status === "checking" ? plume.t.update_checking
                                    : updater.status === "uptodate" ? plume.t.update_uptodate
                                    : updater.status === "failed" ? plume.t.update_failed : ""
                                color: updater.status === "failed" ? dialog.c.danger : updater.state === "ready" || updater.status === "uptodate" ? dialog.c.okInk : dialog.c.muted
                            }
                        }
                        Line_ {}
                        Option {
                            label: plume.t.update_unstable
                            checked: updater.channel === "unstable"
                            onToggled: value => updater.setChannel(value ? "unstable" : "stable")
                        }
                    }
                }
            }

            // ---- about: the version (and this computer, for support), Orneos's pages, the free software inside ---
            Page {
                key: "about"
                ColumnLayout {
                    spacing: 12
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 16
                        Rectangle {
                            width: 56; height: 56; radius: 14
                            color: dialog.c.famCommunicate
                            Icon { anchors.centerIn: parent; name: "plume"; size: 32; color: "#FFFFFF" }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text {
                                textFormat: Text.PlainText
                                text: "Plume " + plume.version
                                font.family: "Schibsted Grotesk"; font.pixelSize: 22; font.weight: Font.Bold
                                color: dialog.c.text
                            }
                            Text {
                                Layout.fillWidth: true
                                textFormat: Text.PlainText; wrapMode: Text.Wrap
                                text: plume.t.about_tagline
                                font.pixelSize: 13; color: dialog.c.muted
                            }
                            Text {
                                Layout.fillWidth: true
                                textFormat: Text.PlainText; wrapMode: Text.Wrap
                                text: plume.t.about_eu
                                font.pixelSize: 13; color: dialog.c.muted
                            }
                        }
                    }
                    Heading { text: plume.t.about_links }
                    Group {
                        Flow {
                            Layout.fillWidth: true
                            spacing: 8
                            OButton { kind: "secondary"; iconName: "gift"; text: plume.t.about_news; onClicked: plume.openSite("news") }
                            OButton { kind: "secondary"; iconName: "book"; text: plume.t.about_help; onClicked: plume.openSite("help") }
                            OButton { kind: "secondary"; iconName: "globe"; text: plume.t.about_sovereignty; onClicked: plume.openSite("sovereignty") }
                            OButton { kind: "quiet"; iconName: "info"; text: plume.t.about_legal; onClicked: plume.openSite("legal") }
                        }
                    }
                    Heading { text: plume.t.about_system }
                    Group {
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12
                            Label_ { Layout.fillWidth: true; label: plume.aboutInfo; hint: plume.t.about_system_hint }
                            OButton { kind: "quiet"; iconName: "copy"; text: plume.t.copy; onClicked: plume.copyText(plume.aboutInfo) }
                        }
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.topMargin: 6
                        textFormat: Text.PlainText; wrapMode: Text.Wrap
                        text: plume.t.about_free
                        font.pixelSize: 12; color: dialog.c.faint
                    }
                }
            }
        }
    }

    AddBoxDialog { id: addBox }
    SignatureEditor { id: signatures }
    ChoiceDialog { id: confirm }
    PromptDialog { id: renamePrompt }
    ToneSheet { id: toneSheet }
    FilterEditor { id: ruleEditor }
    QuickEditor { id: quickEditor }
}
