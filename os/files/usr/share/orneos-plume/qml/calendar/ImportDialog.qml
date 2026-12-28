// Files brought in (.ics, jCal, xCal): what they hold, where it goes, what is there already, then all of it at once, without a
// word to anybody.
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"
import "../components/dates.js" as D
import "words.js" as W

ODialog {
    id: dialog
    property string state_: "pick"           // pick | read | ready | send
    property var got: ({ files: [], events: 0, tasks: 0, twins: 0, one: {} })
    property int dest: 0                     // a calendar, 0: a new one
    property bool chosen: false              // the calendar was asked for
    property bool replace: false
    property var step: ({ n: 0, k: 0 })
    readonly property string label: { const f = got.files.find(x => !x.bad); return f ? f.label : W.t("imported") }
    readonly property int total: got.events + got.tasks
    readonly property int count: total - (replace ? 0 : got.twins)
    readonly property var target: agenda.calendars.find(x => x.id === dest) || null
    signal finished(int n, int k, string day)
    width: Math.min(520, parent ? parent.width - 48 : 520)
    tint: theme.c.famOrganize
    title: W.t("importTitle")
    closePolicy: state_ === "send" ? Popup.NoAutoClose : Popup.CloseOnEscape | Popup.CloseOnPressOutside

    function show(paths, calendarId) {
        state_ = "pick"; replace = false; dest = calendarId || 0; chosen = !!calendarId
        got = { files: [], events: 0, tasks: 0, twins: 0, one: {} }
        open()
        if (paths && paths.length) load(paths, false)
    }
    function load(paths, more) { state_ = "read"; agenda.web.readFiles(Array.from(paths).map(String), more) }
    function whenOne(x) {
        if (x.allDay) return W.dl(x.start.slice(0, 10))
        const a = new Date(x.start), z = new Date(x.end)
        return W.dl(D.iso(a)) + ", " + W.span(D.minutes(a), D.minutes(z))
    }
    Connections {
        target: agenda.web
        function onDone(what, data) {
            if (what === "read" && dialog.visible) {
                dialog.got = data; dialog.state_ = "ready"
                if (!dialog.chosen) { dialog.dest = data.files.some(f => f.events + f.tasks > 25) ? 0 : agenda.web.newCalendar; dialog.chosen = true }
            } else if (what === "importing") dialog.step = data
            else if (what === "imported") { dialog.close(); dialog.finished(data.n, data.k, data.first) }
        }
        function onFailed(what, sentence) { if (what === "imported") { dialog.state_ = "ready"; problem.text = sentence } }
    }
    FileDialog { id: files; fileMode: FileDialog.OpenFiles; nameFilters: [W.t("app") + " (*.ics *.ical *.ifb *.json *.xml)"]; onAccepted: dialog.load(selectedFiles, true) }

    AbstractButton {
        id: drop
        visible: dialog.state_ === "pick" || dialog.state_ === "ready"
        Layout.fillWidth: true
        implicitHeight: 92
        hoverEnabled: true
        Accessible.name: words.text
        onClicked: files.open()
        background: Rectangle { radius: 12; color: drop.hovered || area.containsDrag ? theme.c.tint : theme.c.hover; border.width: drop.visualFocus || area.containsDrag ? 2 : 1; border.color: area.containsDrag ? theme.c.action : drop.visualFocus ? theme.c.saffron : theme.c.line }
        contentItem: ColumnLayout {
            spacing: 4
            Item { Layout.fillHeight: true }
            Icon { Layout.alignment: Qt.AlignHCenter; name: "upload"; size: 20; color: theme.c.accent }
            Txt { id: words; Layout.alignment: Qt.AlignHCenter; text: W.t(dialog.got.files.length ? "addFiles" : "importLead"); font.weight: Font.DemiBold }
            Txt { Layout.alignment: Qt.AlignHCenter; text: W.t("importKinds"); font.pixelSize: 12; color: theme.c.muted }
            Item { Layout.fillHeight: true }
        }
        DropArea { id: area; anchors.fill: parent; keys: ["text/uri-list"]; onDropped: e => { dialog.load(e.urls, true); e.accept() } }
    }
    Repeater {
        model: dialog.got.files
        RowLayout {
            required property var modelData
            Layout.fillWidth: true
            spacing: 12
            Icon { name: modelData.bad ? "warning" : "calendar"; size: 18; color: modelData.bad ? theme.c.danger : theme.c.muted }
            Column {
                Layout.fillWidth: true
                Txt { width: parent.width; text: modelData.bad ? modelData.name : modelData.label; wrapMode: Text.NoWrap; elide: Text.ElideRight; font.weight: Font.Medium }
                Txt { width: parent.width; font.pixelSize: 13; color: modelData.bad ? theme.c.danger : theme.c.muted
                      text: modelData.bad ? W.t("notReadable") : W.n("eventsN", modelData.events) + (modelData.tasks ? ", " + W.n("tasksN", modelData.tasks) : "") }
            }
        }
    }
    Rectangle {
        visible: dialog.state_ === "ready" && !!dialog.got.one.title
        Layout.fillWidth: true
        implicitHeight: one.implicitHeight + 24
        radius: 10
        color: theme.c.tint
        Column {
            id: one
            x: 14; y: 12; width: parent.width - 28
            spacing: 3
            Txt { width: parent.width; text: dialog.got.one.title || ""; font.weight: Font.Bold }
            Txt { width: parent.width; font.pixelSize: 13; text: dialog.got.one.title ? dialog.whenOne(dialog.got.one) : "" }
            Txt { width: parent.width; visible: text !== ""; font.pixelSize: 13; text: dialog.got.one.location || "" }
            Txt { width: parent.width; visible: !!dialog.got.one.organizer; font.pixelSize: 13; text: W.t("organisedBy", { n: dialog.got.one.organizerName || dialog.got.one.organizer || "" }) }
        }
    }
    Column {
        visible: dialog.state_ === "ready" && dialog.total > 0
        Layout.fillWidth: true
        SetRow {
            ruled: false; label: W.t("putIn")
            OComboBox {
                implicitWidth: 250; Accessible.name: W.t("putIn")
                model: agenda.calendars.filter(c => !c.readonly && !c.behalf).map(c => ({ text: c.label, value: c.id, color: c.color })).concat([{ text: W.t("newCalNamed", { n: dialog.label }), value: 0 }])
                currentIndex: Math.max(0, model.findIndex(x => x.value === dialog.dest))
                onActivated: i => dialog.dest = model[i].value
            }
        }
        SetRow {
            visible: dialog.got.twins > 0; label: W.n("dupN", dialog.got.twins)
            OComboBox { implicitWidth: 180; Accessible.name: W.t("dupW"); model: [{ text: W.t("dupSkip"), value: false }, { text: W.t("dupReplace"), value: true }]; currentIndex: dialog.replace ? 1 : 0; onActivated: i => dialog.replace = i === 1 }
        }
        Txt { visible: dialog.got.tasks > 0 && dialog.dest > 0; width: parent.width; font.pixelSize: 13; color: theme.c.muted; text: W.t("tasksElsewhere") }
        Txt { width: parent.width; topPadding: 8; font.pixelSize: 13; color: theme.c.muted; text: W.t("importQuiet") }
    }
    Txt { id: problem; visible: text !== ""; Layout.fillWidth: true; font.pixelSize: 13; color: theme.c.danger }
    ColumnLayout {
        visible: dialog.state_ === "read" || dialog.state_ === "send"
        Layout.fillWidth: true
        spacing: 10
        Txt { text: dialog.state_ === "read" ? W.t("reading") : W.t("importing", { n: dialog.step.n, k: dialog.step.k }); color: theme.c.muted }
        Rectangle {
            visible: dialog.state_ === "send"
            Layout.fillWidth: true; implicitHeight: 6; radius: 3; color: theme.c.hover
            Rectangle { height: 6; radius: 3; color: theme.c.action; width: dialog.step.k ? parent.width * dialog.step.n / dialog.step.k : 0 }
        }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: W.t("cancel"); enabled: dialog.state_ !== "send"; onClicked: dialog.close() },
        OButton {
            kind: "primary"
            enabled: dialog.state_ === "pick" || (dialog.state_ === "ready" && (dialog.total === 0 || dialog.count > 0))
            text: dialog.total ? W.n("importN", dialog.count) : W.t("chooseFile")
            onClicked: {
                if (!dialog.total) { files.open(); return }
                problem.text = ""; dialog.step = { n: 0, k: dialog.count }; dialog.state_ = "send"
                agenda.web.bringIn(dialog.dest, dialog.label, dialog.replace)
            }
        }
    ]
}
