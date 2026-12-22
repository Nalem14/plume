// Manage one local Code cron task (or create one): plain schedule + advanced crontab, prompt/script, history.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    guard: true
    id: sheet
    property string taskId: ""
    property string botId: ""
    property bool advanced: false
    property string plainKind: "daily"
    property string hours: "8"            // one hour, or several: « 9, 13, 17 »
    property int minute: 0
    property int weekday: 1
    property int everyMin: 15
    property string scheduleError: ""
    readonly property bool isNew: taskId === ""
    title: botId ? (isNew ? app.t.bots_routine_add : app.t.bots_routines) : (isNew ? app.t.cron_new : app.t.cron_manage)
    tint: theme.c.famCommunicate

    function openFor(id) {
        taskId = id || ""
        advanced = false
        scheduleError = ""
        const t = taskId ? cron.get(taskId) : {}
        botId = taskId ? (t.bot || "") : (code.bot || "")
        titleField.text = t.title || ""
        descField.text = t.description || ""
        idField.text = t.id || ""
        idField.readOnly = !!taskId
        kindBox.select(t.kind === "script" ? "script" : "chat")
        promptField.text = t.prompt || ""
        commandField.text = t.command || ""
        contextBox.select(t.context === "thread" ? "thread" : "isolated")
        precheckField.text = t.precheck || ""
        scheduleField.text = t.schedule || "0 8 * * *"
        pausedSwitch.checked = !!t.paused
        plainKind = "daily"; hours = "8"; minute = 0; weekday = 1; everyMin = 15
        if (t.schedule) {
            const p = String(t.schedule).trim().split(/\s+/)
            if (p.length === 5) {
                const [mi, ho, dom, mon, dow] = p
                minute = parseInt(mi) || 0
                hours = /^\d/.test(ho) ? ho.split(",").join(", ") : "8"     // « every hour » has none: 8 if one is wanted
                // what the simple form cannot say exactly (« 9-17 », « 0,30 », « */2 »…) stays in the advanced
                // field: saved from here, it would have become something else (« 0 9,13,17 » read as 9 h, 09/11)
                const simpleHours = /^\d{1,2}(,\d{1,2})*$/.test(ho), simpleMin = /^\d{1,2}$/.test(mi)
                if (mi.indexOf("*/") === 0 && ho === "*" && dom === "*" && mon === "*" && dow === "*") {
                    plainKind = "every"; everyMin = parseInt(mi.slice(2)) || 15
                } else if (ho === "*" && dom === "*" && mon === "*" && dow === "*" && simpleMin) {
                    plainKind = "hourly"   // before daily: daily also has * * * on day/month/dow
                } else if (!simpleHours || !simpleMin) {
                    advanced = true
                } else if (dom === "*" && mon === "*" && dow === "*") {
                    plainKind = "daily"
                } else if (dom === "*" && mon === "*" && dow === "1-5") {
                    plainKind = "weekdays"
                } else if (dom === "*" && mon === "*" && /^[0-6]$/.test(dow)) {
                    plainKind = "weekly"; weekday = parseInt(dow)
                } else {
                    advanced = true
                }
            } else {
                advanced = true
            }
        }
        showPlain()
        if (!advanced) syncFromPlain()
        open()
        Qt.callLater(() => { if (plainBox) plainBox.select(sheet.plainKind); if (dowBox) dowBox.select(String(sheet.weekday)) })
    }

    function syncFromPlain() {
        if (advanced) return
        const expr = cron.plainSchedule(plainKind, hours, minute, weekday, everyMin)
        if (expr) scheduleField.text = expr
        scheduleError = ""
    }

    // what the simple fields hold now, also when none was left (« Enregistrer » on a Mac takes no focus, Entrée neither)
    function takePlain() {
        if (advanced) return
        const hs = [...new Set(hoursField.text.split(/[,;\s]+/).map(h => parseInt(h)).filter(h => h >= 0 && h <= 23))].sort((a, b) => a - b)
        hours = hs.length ? hs.join(", ") : "8"
        minute = Math.max(0, Math.min(59, parseInt(minuteField.text) || 0))
        const n = Math.max(15, parseInt(everyField.text) || 15)
        everyMin = 60 % n === 0 ? n : 15
        showPlain()
        syncFromPlain()
    }
    function showPlain() {                 // the fields as the schedule has them (a field typed in keeps no binding)
        hoursField.text = hours
        minuteField.text = String(minute).padStart(2, "0")
        everyField.text = String(everyMin)
    }
    function applyScheduleField() {
        const v = cron.validateSchedule(scheduleField.text)
        if (String(v).startsWith("!")) { scheduleError = v.slice(1); return false }
        scheduleField.text = v
        scheduleError = ""
        return true
    }

    ColumnLayout {
        Layout.fillWidth: true
        spacing: 12

        OTextField { id: titleField; Layout.fillWidth: true; placeholderText: app.t.cron_title_ph }
        OTextField { id: descField; Layout.fillWidth: true; placeholderText: app.t.cron_desc_ph }
        RowLayout {
            Layout.fillWidth: true
            OTextField {
                id: idField; Layout.fillWidth: true
                placeholderText: app.t.cron_id_ph
                readOnly: !sheet.isNew
            }
            OButton {
                kind: "quiet"; text: app.t.copy
                enabled: idField.text !== ""
                onClicked: app.copy(idField.text)
            }
        }

        Text {
            textFormat: Text.PlainText
            text: app.t.cron_kind
            font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
            color: theme.c.muted
        }
        OComboBox {
            id: kindBox
            Layout.fillWidth: true
            model: [
                { text: app.t.cron_kind_chat, value: "chat" },
                { text: app.t.cron_kind_script, value: "script" }
            ]
        }

        // the instruction grows with its text up to a limit, then scrolls inside (it was cut at 110 px, the rest unseen)
        ScrollView {
            id: promptScroll
            visible: kindBox.currentIndex === 0
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(280, Math.max(110, promptField.implicitHeight))
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            contentWidth: availableWidth
            OTextArea {
                id: promptField
                width: promptScroll.availableWidth
                height: Math.max(implicitHeight, promptScroll.availableHeight)
                placeholderText: app.t.cron_prompt_ph
            }
        }
        OTextField {
            id: commandField
            visible: kindBox.currentIndex === 1
            Layout.fillWidth: true
            placeholderText: app.t.cron_command_ph
        }

        // a bot's conversation routine: in a session of its own (default), or inside its thread
        ColumnLayout {
            visible: sheet.botId !== "" && kindBox.currentIndex === 0
            Layout.fillWidth: true
            spacing: 6
            Text {
                textFormat: Text.PlainText
                text: app.t.cron_context
                font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                color: theme.c.muted
            }
            OComboBox {
                id: contextBox
                Layout.fillWidth: true
                model: [
                    { text: app.t.cron_context_isolated, value: "isolated" },
                    { text: app.t.cron_context_thread, value: "thread" }
                ]
            }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: contextBox.currentIndex === 1 ? app.t.cron_context_thread_hint : app.t.cron_context_isolated_hint
                font.family: "Schibsted Grotesk"; font.pixelSize: 11
                color: theme.c.faint
            }
            Text {
                textFormat: Text.PlainText
                text: app.t.cron_precheck
                font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                color: theme.c.muted
            }
            OTextField {
                id: precheckField
                Layout.fillWidth: true
                placeholderText: app.t.cron_precheck_ph
                font.family: "JetBrains Mono"
            }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: app.t.cron_precheck_hint
                font.family: "Schibsted Grotesk"; font.pixelSize: 11
                color: theme.c.faint
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Text {
                textFormat: Text.PlainText
                text: app.t.cron_schedule
                font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                color: theme.c.muted
            }
            Item { Layout.fillWidth: true }
            OButton {
                kind: "quiet"; height_: 26
                text: sheet.advanced ? app.t.cron_schedule_simple : (sheet.botId ? app.t.bots_schedule_advanced : app.t.cron_schedule_advanced)
                onClicked: {
                    if (!sheet.advanced) { sheet.takePlain(); applyScheduleField() }
                    sheet.advanced = !sheet.advanced
                    if (!sheet.advanced) syncFromPlain()
                }
            }
        }

        ColumnLayout {
            visible: !sheet.advanced
            Layout.fillWidth: true
            spacing: 8
            OComboBox {
                id: plainBox
                Layout.fillWidth: true
                model: [
                    { text: app.t.cron_plain_daily, value: "daily" },
                    { text: app.t.cron_plain_weekdays, value: "weekdays" },
                    { text: app.t.cron_plain_weekly, value: "weekly" },
                    { text: app.t.cron_plain_hourly, value: "hourly" },
                    { text: app.t.cron_plain_every, value: "every" }
                ]
                onActivated: { sheet.plainKind = model[currentIndex].value; sheet.syncFromPlain() }
                Component.onCompleted: select(sheet.plainKind)
            }
            RowLayout {
                visible: sheet.plainKind !== "every"
                Layout.fillWidth: true
                Text { textFormat: Text.PlainText; text: app.t.cron_at; color: theme.c.muted; font.pixelSize: 13; font.family: "Schibsted Grotesk" }
                OTextField {
                    // hourly = every hour at :MM — only the minute matters
                    visible: sheet.plainKind !== "hourly"
                    id: hoursField
                    Layout.preferredWidth: 120
                    placeholderText: "9, 13, 17"
                    onEditingFinished: sheet.takePlain()
                }
                Text {
                    textFormat: Text.PlainText
                    visible: sheet.plainKind !== "hourly"
                    text: "h"; color: theme.c.muted; font.pixelSize: 13
                }
                OTextField {
                    id: minuteField
                    Layout.preferredWidth: 48
                    onEditingFinished: sheet.takePlain()
                }
                Text {
                    textFormat: Text.PlainText
                    visible: sheet.plainKind === "hourly"
                    text: "min"; color: theme.c.muted; font.pixelSize: 13; font.family: "Schibsted Grotesk"
                }
            }
            RowLayout {
                visible: sheet.plainKind === "every"
                Layout.fillWidth: true
                Text { textFormat: Text.PlainText; text: app.t.cron_every_min; color: theme.c.muted; font.pixelSize: 13; font.family: "Schibsted Grotesk" }
                OTextField {
                    id: everyField
                    Layout.preferredWidth: 56
                    onEditingFinished: sheet.takePlain()
                }
            }
            RowLayout {
                visible: sheet.plainKind === "weekly"
                Layout.fillWidth: true
                Text { textFormat: Text.PlainText; text: app.t.cron_weekday; color: theme.c.muted; font.pixelSize: 13; font.family: "Schibsted Grotesk" }
                OComboBox {
                    id: dowBox
                    Layout.fillWidth: true
                    model: [0,1,2,3,4,5,6].map(d => ({ text: app.t["cron_dow_" + d], value: String(d) }))
                    onActivated: { sheet.weekday = parseInt(model[currentIndex].value); sheet.syncFromPlain() }
                }
            }
            Text {                                      // « Tous les jours à 9 h, 13 h et 17 h · demain 9 h »
                textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: sheet.scheduleError || (cron.labelOf(scheduleField.text) + (cron.nextTimes(scheduleField.text).length
                                                          ? " · " + cron.nextTimes(scheduleField.text).join(" · ") : ""))
                font.family: "Schibsted Grotesk"; font.pixelSize: 12
                color: sheet.scheduleError ? theme.c.danger : theme.c.muted
            }
        }

        ColumnLayout {
            visible: sheet.advanced
            Layout.fillWidth: true
            spacing: 6
            OTextField {
                id: scheduleField
                Layout.fillWidth: true
                placeholderText: "0 8 * * 1-5"
                font.family: "JetBrains Mono"
                onEditingFinished: sheet.applyScheduleField()
            }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: sheet.scheduleError || (cron.labelOf(scheduleField.text) + (
                    cron.nextTimes(scheduleField.text).length
                        ? " · " + cron.nextTimes(scheduleField.text).join(" · ") : ""))
                font.family: "Schibsted Grotesk"; font.pixelSize: 12
                color: sheet.scheduleError ? theme.c.danger : theme.c.muted
            }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: app.t.cron_crontab_help
                font.family: "Schibsted Grotesk"; font.pixelSize: 11
                color: theme.c.faint
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Text { textFormat: Text.PlainText; text: app.t.cron_paused_label; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.text; Layout.fillWidth: true }
            OSwitch { id: pausedSwitch }
        }

        ColumnLayout {
            visible: !sheet.isNew && (cron.get(sheet.taskId).runs || []).length > 0
            Layout.fillWidth: true
            spacing: 6
            Text {
                textFormat: Text.PlainText
                text: app.t.cron_history
                font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                color: theme.c.muted
            }
            Repeater {
                model: (cron.get(sheet.taskId).runs || []).slice(0, 8)
                delegate: RowLayout {
                    required property var modelData
                    Layout.fillWidth: true
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: (modelData.when || "") + " · " + (app.t["cron_status_" + modelData.status] || modelData.status || "")
                              + (modelData.summary ? " — " + modelData.summary : "")
                        elide: Text.ElideRight
                        font.family: "Schibsted Grotesk"; font.pixelSize: 12
                        color: theme.c.muted
                    }
                    OButton {
                        visible: !!modelData.session
                        kind: "quiet"; text: app.t.open; height_: 24
                        onClicked: { cron.openRun(cron.get(sheet.taskId).folder, modelData.session); sheet.close() }
                    }
                }
            }
        }
    }

    footer: [
        OButton {
            visible: !sheet.isNew
            kind: "quiet"; text: app.t.cron_delete
            onClicked: { cron.remove(sheet.taskId); sheet.close() }
        },
        Item { Layout.fillWidth: true },
        OButton { kind: "secondary"; text: app.t.cancel; onClicked: sheet.close() },
        OButton {
            kind: "primary"; text: app.t.save
            onClicked: {
                sheet.takePlain()
                if (!sheet.applyScheduleField()) return
                const existing = sheet.taskId ? cron.get(sheet.taskId) : {}
                const err = cron.save({
                    id: idField.text.trim(),
                    title: titleField.text.trim(),
                    description: descField.text.trim(),
                    kind: (kindBox.model[kindBox.currentIndex] && kindBox.model[kindBox.currentIndex].value) || "chat",
                    prompt: promptField.text,
                    command: commandField.text,
                    schedule: scheduleField.text.trim(),
                    paused: pausedSwitch.checked,
                    folder: existing.folder || code.folder,
                    // open bot chat: new routines attach to that bot (Sessions crons stay folder-only)
                    bot: sheet.botId,
                    context: sheet.botId ? ((contextBox.model[contextBox.currentIndex] || {}).value || "isolated") : "",
                    precheck: sheet.botId ? precheckField.text.trim() : ""
                })
                if (err) { sheet.scheduleError = err; return }
                sheet.close()
            }
        }
    ]
}
