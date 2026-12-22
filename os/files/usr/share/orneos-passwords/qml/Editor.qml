// Creating or changing an entry, in place of its details. A new one starts with a strong password already
// suggested (shown, with its strength), like macOS; the dice offer the other styles.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Rectangle {
    id: editor
    readonly property var c: theme.c
    property string entryId            // "" for a new entry
    property var draft: ({})
    property bool active: false
    property var start: ({})
    property var extra: []             // custom fields being edited [{label, type, value}]
    property string otp: ""
    property var otpNow: ({})
    property bool capturing: false
    property bool discarded: false     // the changes were given up: leaving no longer asks
    signal finished(string id)
    color: c.bg

    readonly property var current: ({
        label: label.text, url: url.text, username: username.text, password: password.text, notes: notes.text,
        folder: place.value, tags: tagPicker.value, otp: otp, fields: extra
    })
    readonly property bool dirty: active && !discarded && JSON.stringify(current) !== JSON.stringify(start)
    readonly property var reused: vault.reusedBy(password.text, entryId)

    function load() {
        if (!active)
            return
        const d = entryId ? vault.detail(entryId) : ({})
        label.text = d.label || draft.label || ""
        url.text = d.url || draft.url || ""
        username.text = d.username || draft.username || ""
        password.text = entryId ? (d.password || "") : (draft.password || vault.generate("strong", 20, true))
        password.shown = !entryId
        notes.text = d.notes || ""
        otp = d.otp || draft.otp || ""
        extra = (d.fields || []).map(f => ({ label: f.label, type: f.type, value: f.value }))
        // a new one goes where one is: the open folder, the open tag
        const here = entryId || vault.query !== "" ? "" : vault.category
        place.value = d.folder || (here.indexOf("folder:") === 0 ? here.slice(7) : "")
        tagPicker.value = entryId ? (d.tags || []).map(t => t.id) : here.indexOf("tag:") === 0 ? [here.slice(4)] : []
        capturing = false
        discarded = false
        if (!entryId && otp && !label.text) {
            const found = vault.codeFor(otp)
            label.text = found.issuer || ""
            username.text = username.text || found.account || ""
        }
        loaded = entryId
        start = current
        Qt.callLater(focusFirst)
        again.restart()
    }
    function focusFirst() { (entryId ? password : (label.text ? username : label)).forceActiveFocus() }
    // asked from a menu (« Modifier »): as it closes, it gives the keyboard back to the list
    Timer { id: again; interval: 180; onTriggered: if (editor.active && !editor.dirty) editor.focusFirst() }
    property string loaded: ""
    onActiveChanged: load()
    onEntryIdChanged: if (!(active && loaded && vault.real(loaded) === entryId)) load()     // sent meanwhile: the typing stays

    function save() {
        if (!password.text && !username.text && !label.text && !url.text)
            return
        // only what was touched: the rest may have changed elsewhere since the editor opened
        const changed = Object.keys(current).filter(k => JSON.stringify(current[k]) !== JSON.stringify(start[k]))
        const id = vault.save(Object.assign({ id: entryId, changed: changed }, current))
        discarded = true
        editor.finished(id)
    }
    function cancel() {
        discarded = true
        editor.finished(entryId)
    }
    function confirmLeave(then) {
        if (!dirty)
            return true
        leave.ask(app.t.discard_title, app.t.discard_text,
                  [{ id: "cancel", text: app.t.keep_editing }, { id: "yes", text: app.t.discard, kind: "danger" }],
                  () => { editor.discarded = true; then() })
        return false
    }
    ChoiceDialog { id: leave }
    function closeAll() { leave.close(); suggestMenu.close(); place.closeAll(); tagPicker.closeAll() }

    Timer {
        interval: 1000; repeat: true; running: editor.active && editor.otp !== ""
        triggeredOnStart: true
        onTriggered: editor.otpNow = vault.codeFor(editor.otp)
    }

    Shortcut { sequence: "Ctrl+S"; enabled: editor.active; onActivated: editor.save() }
    Shortcut { sequence: "Escape"; enabled: editor.active; onActivated: editor.dirty ? editor.confirmLeave(() => editor.finished(editor.entryId)) : editor.cancel() }

    component FormRow: RowLayout {
        property string title
        property bool last: false
        default property alias field: holder.data
        Layout.fillWidth: true
        Layout.leftMargin: 16; Layout.rightMargin: 12
        Layout.topMargin: 8; Layout.bottomMargin: 8
        spacing: 12
        Text {
            textFormat: Text.PlainText
            Layout.preferredWidth: 128
            Layout.alignment: Qt.AlignTop
            Layout.topMargin: 10
            text: parent.title
            font.family: "Schibsted Grotesk"; font.pixelSize: 14
            color: editor.c.muted
            elide: Text.ElideRight
        }
        ColumnLayout { id: holder; Layout.fillWidth: true; spacing: 8 }
    }
    component Line: Rectangle { Layout.fillWidth: true; Layout.leftMargin: 16; Layout.rightMargin: 16; implicitHeight: 1; color: editor.c.hairline }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        ScrollView {
            id: scroller
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true

            ColumnLayout {
                x: Math.max(24, (scroller.availableWidth - width) / 2)
                width: Math.min(640, scroller.availableWidth - 48)
                spacing: 14

                Item { Layout.preferredHeight: 10 }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 16
                    SiteIcon {
                        size: 60
                        source: vault.iconOf(url.text)
                        initial: (label.text || url.text || "?").replace(/^https?:\/\/(www\.)?/, "").charAt(0).toUpperCase()
                        tile: "#002FA7"
                    }
                    OTextField {
                        id: label
                        Layout.fillWidth: true
                        plain: true
                        font.pixelSize: 23; font.weight: Font.DemiBold
                        placeholderText: editor.entryId ? app.t.label : app.t.new_entry_title
                    }
                }

                Card {
                    FormRow {
                        title: app.t.website
                        OTextField { id: url; Layout.fillWidth: true; placeholderText: app.t.site_example; inputMethodHints: Qt.ImhUrlCharactersOnly }
                    }
                    Line {}
                    FormRow {
                        title: app.t.username
                        OTextField { id: username; Layout.fillWidth: true; placeholderText: app.t.username_ph; inputMethodHints: Qt.ImhNoAutoUppercase }
                    }
                    Line {}
                    FormRow {
                        title: app.t.password
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 4
                            OTextField {
                                id: password
                                property bool shown: false
                                Layout.fillWidth: true
                                echoMode: shown ? TextInput.Normal : TextInput.Password
                                font.family: shown && text ? "JetBrains Mono" : "Schibsted Grotesk"
                                inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
                            }
                            OButton {
                                kind: "quiet"; implicitWidth: 34; iconName: password.shown ? "eyeOff" : "eye"
                                tip: password.shown ? app.t.hide : app.t.show
                                onClicked: password.shown = !password.shown
                            }
                            OButton {
                                id: dice
                                kind: "quiet"; implicitWidth: 34; iconName: "dice"
                                tip: app.t.suggest
                                onClicked: suggestMenu.open()
                                OMenu {
                                    id: suggestMenu
                                    y: dice.height + 6
                                    x: dice.width - width
                                    implicitWidth: 300
                                    heading: app.t.suggest
                                    OMenuItem { text: app.t.style_strong; iconName: "shieldCheck"; onTriggered: { password.text = vault.generate("strong", 20, true); password.shown = true } }
                                    OMenuItem { text: app.t.style_random; iconName: "dice"; onTriggered: { password.text = vault.generate("random", 24, true); password.shown = true } }
                                    OMenuItem { text: app.t.style_nosymbols; iconName: "key"; onTriggered: { password.text = vault.generate("random", 20, false); password.shown = true } }
                                    OMenuItem { text: app.t.style_words; iconName: "note"; onTriggered: { password.text = vault.generate("words", 5, false); password.shown = true } }
                                }
                            }
                        }
                        StrengthMeter {
                            score: vault.strength(password.text, label.text, username.text, url.text)
                            empty: password.text === ""
                        }
                        Text {
                            textFormat: Text.PlainText
                            visible: editor.reused.length > 0
                            Layout.fillWidth: true
                            text: app.t.reused_warning.replace("%1", editor.reused.join(", "))
                            wrapMode: Text.WordWrap
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13
                            color: editor.c.saffronInk
                        }
                    }
                    Line {}
                    FormRow {
                        title: app.t.code
                        // a code set: shown live, to check it is the one the site asks for
                        RowLayout {
                            visible: editor.otp !== ""
                            spacing: 10
                            Text {
                                textFormat: Text.PlainText
                                text: (editor.otpNow.code || "").replace(/^(\d{3})(\d{3,})$/, "$1 $2")
                                font.family: "JetBrains Mono"; font.pixelSize: 20; font.weight: Font.Medium
                                color: editor.c.text
                            }
                            CodeRing { remaining: editor.otpNow.remaining || 0; period: editor.otpNow.period || 30 }
                            Item { Layout.fillWidth: true }
                            OButton { kind: "quiet"; text: app.t.remove; onClicked: editor.otp = "" }
                        }
                        Text {
                            textFormat: Text.PlainText
                            visible: editor.otp !== ""
                            Layout.fillWidth: true
                            text: app.t.otp_check
                            wrapMode: Text.WordWrap
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13
                            color: editor.c.muted
                        }
                        OButton {
                            visible: editor.otp === "" && !editor.capturing
                            iconName: "qr"; text: app.t.otp_setup
                            onClicked: editor.capturing = true
                        }
                        CodeCapture {
                            visible: editor.otp === "" && editor.capturing
                            Layout.fillWidth: true
                            onCaptured: uri => { editor.otp = uri; editor.capturing = false }
                        }
                    }
                    Line {}
                    FormRow {
                        title: app.t.folder
                        FolderPicker { id: place; Layout.fillWidth: true }
                    }
                    Line {}
                    FormRow {
                        title: app.t.tags
                        TagPicker { id: tagPicker; Layout.fillWidth: true; Layout.topMargin: 5 }
                    }
                }

                Card {
                    FormRow {
                        title: app.t.notes
                        OTextArea {
                            id: notes
                            Layout.fillWidth: true
                            Layout.minimumHeight: 90
                            placeholderText: app.t.notes_ph
                        }
                    }
                    Repeater {
                        model: editor.extra.length       // not the fields themselves: typing would make the lines again
                        ColumnLayout {
                            id: extraRow
                            required property int index
                            readonly property var modelData: editor.extra[index] || ({})
                            function put(change) { const x = editor.extra.slice(); x[index] = Object.assign({}, x[index], change); editor.extra = x }
                            Layout.fillWidth: true
                            spacing: 0
                            Line {}
                            RowLayout {
                                Layout.fillWidth: true
                                Layout.leftMargin: 16; Layout.rightMargin: 12; Layout.topMargin: 8; Layout.bottomMargin: 8
                                spacing: 8
                                OTextField {
                                    Layout.preferredWidth: 128
                                    text: modelData.label
                                    placeholderText: app.t.field_name
                                    onTextEdited: extraRow.put({ label: text })
                                }
                                OTextField {
                                    Layout.fillWidth: true
                                    text: modelData.value
                                    echoMode: modelData.type === "secret" && !activeFocus ? TextInput.Password : TextInput.Normal
                                    placeholderText: modelData.type === "file" ? "/Documents/contrat.pdf" : modelData.type === "url" ? "https://" : app.t.field_value
                                    onTextEdited: extraRow.put({ value: text })
                                }
                                OButton {
                                    id: kindButton
                                    readonly property var kinds: ({ text: ["note", app.t.field_text], secret: ["lock", app.t.field_hidden], email: ["mail", app.t.field_email], url: ["globe", app.t.field_url], file: ["clip", app.t.field_file] })
                                    kind: "quiet"; implicitWidth: 34
                                    iconName: (kinds[extraRow.modelData.type] || kinds.text)[0]
                                    tip: app.t.field_kind + " : " + (kinds[extraRow.modelData.type] || kinds.text)[1]
                                    onClicked: kindMenu.open()
                                    OMenu {
                                        id: kindMenu
                                        y: kindButton.height + 4
                                        x: kindButton.width - width
                                        implicitWidth: 220
                                        Repeater {
                                            model: ["text", "secret", "email", "url", "file"]
                                            OMenuItem {
                                                required property string modelData
                                                text: kindButton.kinds[modelData][1]; iconName: kindButton.kinds[modelData][0]
                                                onTriggered: extraRow.put({ type: modelData })
                                            }
                                        }
                                    }
                                }
                                OButton {
                                    kind: "quiet"; implicitWidth: 34; iconName: "close"; tip: app.t.remove
                                    onClicked: { const x = editor.extra.slice(); x.splice(index, 1); editor.extra = x }
                                }
                            }
                        }
                    }
                    Line {}
                    OButton {
                        Layout.margins: 8
                        kind: "quiet"; iconName: "plus"
                        text: app.t.field_add
                        onClicked: editor.extra = editor.extra.concat([{ label: "", type: "text", value: "" }])
                    }
                }
                Item { Layout.preferredHeight: 20 }
            }
        }

        // the footer stays in view
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 60
            color: editor.c.chrome
            Rectangle { width: parent.width; height: 1; color: editor.c.line }
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 18; anchors.rightMargin: 16
                spacing: 8
                OButton {
                    visible: editor.entryId !== ""
                    kind: "quiet"; iconName: "trash"; danger: true
                    text: app.t.delete_entry
                    onClicked: { editor.discarded = true; vault.trash(editor.entryId); editor.finished("") }
                }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    visible: !vault.online
                    text: app.t.offline_editing
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13
                    color: editor.c.saffronInk
                }
                Item { Layout.fillWidth: vault.online }
                OButton { text: app.t.cancel; onClicked: editor.dirty ? editor.confirmLeave(() => editor.finished(editor.entryId)) : editor.cancel() }
                OButton {
                    kind: "primary"; iconName: "check"
                    text: editor.entryId ? app.t.save : app.t.add
                    enabled: password.text !== "" || username.text !== "" || label.text !== "" || url.text !== ""
                    onClicked: editor.save()
                }
            }
        }
    }
}
