// The dialogs of `meet.together` (meet_core/together.py), opened from anywhere by together.want(kind, data): a new document
// or whiteboard shared here, the chat at a date, our absence and the words of someone away, our position, the attachments
// folder, the list of the people of a call.
import QtCore as Std
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "components"

Item {
    id: all
    readonly property var c: theme.c
    readonly property var icons: ({ docx: "document", xlsx: "sheet", pptx: "slides", md: "list", whiteboard: "whiteboard" })
    signal extendWanted()
    signal told(string text, string action, var run)
    signal problem(string text)

    function iso(d) { return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0") }
    function ago(days) { const d = new Date(); d.setDate(d.getDate() - days); return iso(d) }

    Connections {
        target: meet.together
        function onWanted(kind, data) {
            if (kind === "document") document.start(data)
            else if (kind === "drive" || kind === "note") pickers.start(kind, data)
            else if (kind === "date") date.start(data)
            else if (kind === "absence") absence.start()
            else if (kind === "away") { words.away = data; words.open() }
            else if (kind === "location") location.open()
            else if (kind === "folder") { meet.together.openFolder(meet.together.settings.folder || "/"); folder.open() }
            else if (kind === "people") { people.token = data.token; people.open() }
            else if (kind === "extend") all.extendWanted()
        }
        function onMade(name, url) { document.close(); all.told(app.t.tg_made.replace("%1", name), app.t.tg_open, () => app.openUrl(url)) }
        function onFailed(text) { all.problem(text) }
        function onSaid(text) { app.toast(text) }
        function onSaved() { absence.close() }
        function onMineChanged() { absence.fill() }
        function onChanged() { document.ready() }
    }

    PickerDialogs { id: pickers }

    // ---- a new document
    ODialog {
        id: document
        objectName: "documentDialog"
        property string only: ""
        property int thread: 0
        property string ext: ""
        property string proposed: ""
        readonly property var kinds: only ? meet.together.kinds.filter(k => k.ext === only) : meet.together.kinds
        title: only ? app.t.tg_board : app.t.tg_title
        tint: all.c.famCommunicate
        closePolicy: meet.together.busy ? Popup.NoAutoClose : Popup.CloseOnEscape | Popup.CloseOnPressOutside
        function start(data) { only = data.only || ""; thread = data.thread || 0; ext = ""; proposed = ""; docName.text = ""; meet.together.loadKinds(); ready(); open() }
        function ready() { if (!ext && kinds.length) choose(kinds[0].ext) }
        function choose(e) {
            const typed = docName.text !== proposed
            ext = e
            proposed = meet.together.suggested(e)
            if (!typed) { docName.text = proposed; docName.selectAll(); docName.forceActiveFocus() }
        }
        Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: app.t.tg_lead; wrapMode: Text.Wrap; font.pixelSize: 13; color: all.c.muted }
        LoadingBar { Layout.fillWidth: true; running: meet.together.busy || !meet.together.kinds.length }
        GridLayout {
            visible: document.kinds.length > 1
            Layout.fillWidth: true
            columns: Math.max(2, Math.min(document.kinds.length, Math.floor(document.width / 104)))
            uniformCellWidths: true
            columnSpacing: 8; rowSpacing: 8
            Repeater {
                model: document.kinds
                AbstractButton {
                    id: tile
                    required property var modelData
                    readonly property bool on: document.ext === modelData.ext
                    Layout.fillWidth: true
                    implicitHeight: 82
                    hoverEnabled: true
                    Accessible.role: Accessible.RadioButton
                    Accessible.name: modelData.text
                    Accessible.checked: on
                    onClicked: document.choose(modelData.ext)
                    background: Rectangle { radius: 12; color: tile.on ? all.c.tint : tile.hovered ? all.c.hover : all.c.card
                                            border.width: tile.on || tile.visualFocus ? 2 : 1; border.color: tile.on || tile.visualFocus ? all.c.famCommunicate : all.c.hairline }
                    contentItem: Item {
                        Column {
                            anchors.centerIn: parent
                            width: parent.width
                            spacing: 8
                            Icon { anchors.horizontalCenter: parent.horizontalCenter; name: all.icons[tile.modelData.ext] || "document"; size: 24; color: all.c.famCommunicate }
                            Text { width: parent.width; horizontalAlignment: Text.AlignHCenter; textFormat: Text.PlainText; text: tile.modelData.text
                                   font.pixelSize: 12; font.weight: Font.DemiBold; color: all.c.text; elide: Text.ElideRight }
                        }
                    }
                }
            }
        }
        OTextField { id: docName; Layout.fillWidth: true; maximumLength: 120; placeholderText: app.t.tg_name; onAccepted: makeIt.clicked() }
        footer: [
            OButton { text: app.t.cancel; enabled: !meet.together.busy; onClicked: document.close() },
            OButton { id: makeIt; objectName: "makeDocument"; kind: "primary"; text: app.t.tg_go; enabled: !!document.ext && docName.text.trim() !== "" && !meet.together.busy
                      onClicked: if (enabled) meet.together.create(document.ext, docName.text, document.thread) }
        ]
    }

    // ---- the chat at a date
    ODialog {
        id: date
        objectName: "dateDialog"
        title: app.t.tg_date_title
        tint: all.c.famCommunicate
        width: Math.min(400, parent ? parent.width - 48 : 400)
        function start(data) { day.latest = all.iso(new Date()); day.reset(data.from ? all.iso(new Date(data.from * 1000)) : all.ago(1)); open() }
        function go(iso) { close(); meet.together.goTo(iso) }
        Flow {
            Layout.fillWidth: true
            spacing: 6
            Repeater {
                model: [[app.t.tg_yesterday, 1], [app.t.tg_week, 7], [app.t.tg_month, 30], [app.t.tg_first, -1]]
                OButton { required property var modelData; height_: 30; text: modelData[0]; onClicked: date.go(modelData[1] < 0 ? "" : all.ago(modelData[1])) }
            }
        }
        DayPicker { id: day; Layout.fillWidth: true; onPicked: iso => date.go(iso) }
        footer: [OButton { text: app.t.cancel; onClicked: date.close() }]
    }

    // ---- our absence
    ODialog {
        id: absence
        objectName: "absenceDialog"
        guard: true
        title: app.t.tg_absence_title
        tint: all.c.famCommunicate
        readonly property var mine: meet.together.mine
        property string from: ""
        property string to: ""
        property string side: ""            // the date being chosen: "from", "to"
        property string other: ""
        property string otherName: ""
        function state() { return JSON.stringify([from, to, short_.text, long_.text, other]) }
        function start() { side = ""; meet.together.loadMine(); open() }
        function fill() {
            if (!mine.loaded) return
            from = mine.from; to = mine.to; short_.text = mine.short; long_.text = mine.message; other = mine.other; otherName = mine.otherName; who.text = ""
            remember()
        }
        function words(day) { return day ? new Date(day + "T12:00").toLocaleDateString(Qt.locale(app.lang), "ddd d MMM yyyy") : "" }
        Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: app.t.tg_absence_lead; wrapMode: Text.Wrap; font.pixelSize: 13; color: all.c.muted }
        LoadingBar { Layout.fillWidth: true; running: !absence.mine.loaded }
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Text { textFormat: Text.PlainText; text: app.t.tg_absence_from; font.pixelSize: 14; color: all.c.text }
            OButton { Layout.fillWidth: true; kind: absence.side === "from" ? "primary" : "secondary"; text: absence.words(absence.from); onClicked: { absence.side = absence.side === "from" ? "" : "from"; if (absence.side) day2.reset(absence.from) } }
            Text { textFormat: Text.PlainText; text: app.t.tg_absence_to; font.pixelSize: 14; color: all.c.text }
            OButton { Layout.fillWidth: true; kind: absence.side === "to" ? "primary" : "secondary"; text: absence.words(absence.to); onClicked: { absence.side = absence.side === "to" ? "" : "to"; if (absence.side) day2.reset(absence.to) } }
        }
        DayPicker {
            id: day2
            visible: absence.side !== ""
            Layout.fillWidth: true
            earliest: absence.side === "to" ? absence.from : ""
            // the first day chosen, the last one follows
            onPicked: iso => {
                if (absence.side === "from") { absence.from = iso; if (absence.to < iso) absence.to = iso; absence.side = "to"; reset(absence.to) }
                else { absence.to = iso; absence.side = "" }
            }
        }
        OTextField { id: short_; Layout.fillWidth: true; maximumLength: 100; placeholderText: app.t.tg_absence_short + " · " + app.t.tg_absence_short_ph }
        OTextArea { id: long_; Layout.fillWidth: true; Layout.preferredHeight: 96; wrapMode: TextEdit.Wrap; placeholderText: app.t.tg_absence_long_ph }
        // who to write to instead: one account of the cloud
        AbstractButton {
            id: otherChip
            visible: absence.other !== ""
            implicitHeight: 32
            implicitWidth: otherRow.implicitWidth + 20
            Accessible.name: absence.otherName
            onClicked: { absence.other = ""; absence.otherName = "" }
            background: Rectangle { radius: 16; color: all.c.tint }
            contentItem: Item { Row { id: otherRow; anchors.centerIn: parent; spacing: 6
                Text { anchors.verticalCenter: parent.verticalCenter; textFormat: Text.PlainText; text: absence.otherName; font.pixelSize: 13; font.weight: Font.DemiBold; color: all.c.tintText }
                Icon { anchors.verticalCenter: parent.verticalCenter; name: "close"; size: 12; color: all.c.tintText } } }
        }
        OTextField {
            id: who
            visible: absence.other === ""
            Layout.fillWidth: true
            iconName: "search"
            placeholderText: app.t.tg_absence_who
            onTextChanged: whoTimer.restart()
            Timer { id: whoTimer; interval: 250; onTriggered: if (absence.visible && who.text.trim()) meet.searchPeople(who.text) }
        }
        Repeater {
            model: who.visible && who.text.trim() ? meet.people.filter(p => p.source === "users").slice(0, 4) : []
            OButton { required property var modelData; Layout.fillWidth: true; kind: "quiet"; height_: 34; iconName: "contacts"; text: modelData.name
                      onClicked: { absence.other = modelData.id; absence.otherName = modelData.name; who.text = "" } }
        }
        footer: [
            OButton { visible: !!absence.mine.set; kind: "quiet"; text: app.t.tg_absence_clear; onClicked: meet.together.clearMine() },
            Item { Layout.fillWidth: true },
            OButton { text: app.t.cancel; onClicked: absence.close() },
            OButton { kind: "primary"; objectName: "saveAbsence"; text: app.t.save
                      enabled: !!absence.mine.loaded && short_.text.trim() !== "" && long_.text.trim() !== "" && absence.to >= absence.from
                      onClicked: meet.together.saveMine(absence.from, absence.to, short_.text, long_.text, absence.other) }
        ]
    }
    // the words of someone away
    ODialog {
        id: words
        property var away: ({})
        title: away.name || ""
        tint: all.c.famCommunicate
        Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: words.away.message || ""; wrapMode: Text.Wrap; font.pixelSize: 14; color: all.c.text }
        footer: [OButton { kind: "primary"; text: app.t.close; onClicked: words.close() }]
    }

    // ---- our position
    ODialog {
        id: location
        objectName: "locationDialog"
        title: app.t.tg_location_ask
        tint: all.c.famCommunicate
        Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: app.t.tg_location_text; wrapMode: Text.Wrap; font.pixelSize: 14; color: all.c.text }
        footer: [
            OButton { text: app.t.cancel; onClicked: location.close() },
            OButton { kind: "primary"; iconName: "location"; text: app.t.tg_location; onClicked: { location.close(); meet.together.shareLocation() } }
        ]
    }

    // ---- the attachments folder: one of the Drive
    ODialog {
        id: folder
        objectName: "folderDialog"
        readonly property var at: meet.together.folders
        title: app.t.tg_folder
        tint: all.c.famCommunicate
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            OButton { kind: "quiet"; height_: 32; iconName: "chevronUp"; tip: app.t.tg_folder_up; enabled: folder.at.path !== "/"; onClicked: meet.together.openFolder(folder.at.path.replace(/\/[^\/]+$/, "") || "/") }
            Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: folder.at.path; elide: Text.ElideLeft; font.family: "JetBrains Mono"; font.pixelSize: 13; color: all.c.text }
        }
        LoadingBar { Layout.fillWidth: true; running: folder.at.loading }
        ListView {
            Layout.fillWidth: true
            Layout.preferredHeight: 280
            clip: true
            model: folder.at.list
            delegate: AbstractButton {
                id: line
                required property string modelData
                width: ListView.view.width
                implicitHeight: 40
                hoverEnabled: true
                Accessible.name: modelData
                onClicked: meet.together.openFolder((folder.at.path === "/" ? "" : folder.at.path) + "/" + modelData)
                background: Rectangle { radius: 8; color: line.hovered || line.visualFocus ? all.c.hover : "transparent" }
                contentItem: RowLayout {
                    spacing: 10
                    Icon { Layout.leftMargin: 8; name: "folder"; size: 17; color: all.c.famCommunicate }
                    Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: line.modelData; elide: Text.ElideRight; font.pixelSize: 14; color: all.c.text }
                    Icon { Layout.rightMargin: 8; name: "chevronRight"; size: 14; color: all.c.muted }
                }
            }
            Text { anchors.centerIn: parent; visible: !folder.at.loading && !folder.at.list.length; textFormat: Text.PlainText; text: app.t.tg_folder_empty; font.pixelSize: 13; color: all.c.muted }
        }
        footer: [
            OButton { text: app.t.cancel; onClicked: folder.close() },
            OButton { kind: "primary"; objectName: "takeFolder"; text: app.t.tg_folder_here; enabled: !folder.at.loading && folder.at.path !== "/"
                      onClicked: { meet.together.setSetting("folder", folder.at.path); folder.close() } }
        ]
    }

    FileDialog {
        id: people
        property string token: ""
        fileMode: FileDialog.SaveFile
        currentFolder: Std.StandardPaths.writableLocation(Std.StandardPaths.DownloadLocation)
        selectedFile: currentFolder + "/participants.csv"
        defaultSuffix: "csv"
        nameFilters: ["CSV (*.csv)"]
        onAccepted: meet.together.savePeople(token, String(selectedFile))
    }
}
