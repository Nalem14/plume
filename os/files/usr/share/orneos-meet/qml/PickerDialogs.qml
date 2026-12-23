// What is already in the cloud, to share here (meet_core/picker.py), opened by together.want("drive" | "note", …): the files
// of the Drive, several at once, kept from one folder to the next; a note, to read or to write in.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Item {
    id: all
    readonly property var c: theme.c
    readonly property var picker: meet.together.picker
    property var with_: ({})

    function start(kind, data) { with_ = data; if (kind === "note") note.start(); else drive.start() }

    Connections {
        target: all.picker
        function onShared() { drive.close(); note.close() }
    }
    // the conversation changed under the dialog: what was chosen was for the other one
    Connections { target: meet; function onRoomChanged() { if (meet.current !== all.with_.token) { drive.close(); note.close() } } }

    component Row_: AbstractButton {
        id: row
        property string glyph
        property string title
        property string about
        property bool on: false
        property bool folder: false
        property bool many: false
        width: ListView.view ? ListView.view.width : 0
        implicitHeight: 48
        hoverEnabled: true
        background: Rectangle { radius: 8; color: row.on ? all.c.tint : row.hovered || row.ListView.isCurrentItem && row.ListView.view.activeFocus ? all.c.hover : "transparent"
                                border.width: row.visualFocus || row.ListView.isCurrentItem && row.ListView.view.activeFocus ? 2 : 0; border.color: all.c.saffron }
        contentItem: RowLayout {
            spacing: 10
            opacity: row.enabled ? 1 : 0.5
            Icon { Layout.leftMargin: 8; name: row.glyph; size: 18; color: all.c.famCommunicate }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 1
                Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: row.title; elide: Text.ElideMiddle; font.pixelSize: 14; color: all.c.text }
                Text { Layout.fillWidth: true; visible: text !== ""; textFormat: Text.PlainText; text: row.about; elide: Text.ElideRight; font.pixelSize: 12; color: all.c.muted }
            }
            Icon { Layout.rightMargin: 8; visible: row.folder; name: "chevronRight"; size: 14; color: all.c.muted }
            Rectangle {
                Layout.rightMargin: 8
                visible: !row.folder && (row.many || row.on)
                implicitWidth: 18; implicitHeight: 18; radius: row.many ? 5 : 9
                color: row.on ? all.c.action : "transparent"
                border.width: row.on ? 0 : 1; border.color: all.c.muted
                Icon { anchors.centerIn: parent; visible: row.on; name: "check"; size: 13; color: all.c.actionText }
            }
        }
    }

    component Empty: Text {
        anchors.centerIn: parent
        width: parent.width - 32
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        font.pixelSize: 13
        color: all.c.muted
    }

    // ---- files of the Drive
    ODialog {
        id: drive
        objectName: "driveDialog"
        readonly property var at: all.picker.drive
        property var chosen: []            // paths, in the order chosen
        title: app.t.pk_drive_title
        tint: all.c.famCommunicate
        closePolicy: all.picker.busy ? Popup.NoAutoClose : Popup.CloseOnEscape | Popup.CloseOnPressOutside
        function start() { all.with_ = Object.assign({ token: meet.current }, all.with_); chosen = []; find.text = ""; all.picker.browse(at.path); open() }
        onOpened: find.forceActiveFocus()
        function take(f) {
            if (f.dir) { find.text = ""; searchLater.stop(); all.picker.browse(f.path) }
            else if (f.shareable) chosen = chosen.includes(f.path) ? chosen.filter(p => p !== f.path) : chosen.concat([f.path])
        }
        function up() { all.picker.browse(at.path.replace(/\/[^\/]+$/, "") || "/") }
        function go() { if (chosen.length && !all.picker.busy) all.picker.share(chosen, 0, all.with_) }

        OTextField {
            id: find
            objectName: "driveSearch"
            Layout.fillWidth: true
            placeholderText: app.t.pk_search
            onTextEdited: searchLater.restart()
            onAccepted: { searchLater.stop(); all.picker.search(text) }
            Keys.onDownPressed: { files.currentIndex = Math.max(0, files.currentIndex); files.forceActiveFocus() }
            Timer { id: searchLater; interval: 300; onTriggered: if (drive.visible) all.picker.search(find.text) }
        }
        RowLayout {
            Layout.fillWidth: true
            visible: !drive.at.words
            spacing: 8
            OButton { objectName: "driveUp"; kind: "quiet"; height_: 32; iconName: "chevronUp"; tip: app.t.tg_folder_up; enabled: drive.at.path !== "/"; onClicked: drive.up() }
            Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: drive.at.path === "/" ? "Drive" : "Drive" + drive.at.path.replace(/\//g, " › "); elide: Text.ElideLeft; font.pixelSize: 13; font.weight: Font.DemiBold; color: all.c.text }
        }
        LoadingBar { Layout.fillWidth: true; running: drive.at.loading || all.picker.busy }
        ListView {
            id: files
            objectName: "driveList"
            Layout.fillWidth: true
            Layout.preferredHeight: 320
            clip: true
            enabled: !all.picker.busy
            model: drive.at.list
            keyNavigationEnabled: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ListScrollBar {}
            Keys.onPressed: e => {
                const f = drive.at.list[currentIndex]
                if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && f && (f.dir || !drive.chosen.length)) { drive.take(f); e.accepted = true }
                else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { drive.go(); e.accepted = true }
                else if (e.key === Qt.Key_Space && f) { drive.take(f); e.accepted = true }
                else if (e.key === Qt.Key_Backspace && drive.at.path !== "/" && !drive.at.words) { drive.up(); e.accepted = true }
            }
            delegate: Row_ {
                required property var modelData
                glyph: modelData.icon
                title: modelData.name
                about: modelData.dir || modelData.shareable ? modelData.about : app.t.pk_no_share
                folder: modelData.dir
                many: true
                enabled: modelData.dir || modelData.shareable
                on: drive.chosen.includes(modelData.path)
                focusPolicy: Qt.NoFocus
                Accessible.role: folder ? Accessible.Button : Accessible.CheckBox
                Accessible.name: folder ? app.t.pk_open.replace("%1", title) : title
                Accessible.checked: on
                onClicked: drive.take(modelData)
            }
            Column {
                anchors.centerIn: parent
                width: parent.width
                spacing: 12
                visible: !drive.at.loading && !drive.at.list.length
                Empty { anchors.centerIn: undefined; anchors.horizontalCenter: parent.horizontalCenter; text: drive.at.problem ? app.t.pk_problem : drive.at.words ? app.t.pk_none : app.t.pk_empty }
                OButton { anchors.horizontalCenter: parent.horizontalCenter; visible: drive.at.problem; text: app.t.pk_retry; onClicked: all.picker.browse(drive.at.path) }
            }
        }
        footer: [
            OButton { text: app.t.cancel; enabled: !all.picker.busy; onClicked: drive.close() },
            OButton { objectName: "shareDrive"; kind: "primary"; text: drive.chosen.length > 1 ? app.t.pk_share_n.replace("%1", drive.chosen.length) : app.t.pk_share
                      enabled: drive.chosen.length > 0 && !all.picker.busy; onClicked: drive.go() }
        ]
    }

    // ---- a note
    ODialog {
        id: note
        objectName: "noteDialog"
        readonly property var at: all.picker.notes
        readonly property var shown: { const words = search.text.toLowerCase().split(/\s+/).filter(w => w); return at.list.filter(n => words.every(w => n.words.includes(w))) }
        property string path: ""
        title: app.t.pk_note_title
        tint: all.c.famCommunicate
        closePolicy: all.picker.busy ? Popup.NoAutoClose : Popup.CloseOnEscape | Popup.CloseOnPressOutside
        function start() { all.with_ = Object.assign({ token: meet.current }, all.with_); path = ""; search.text = ""; write.checked = false; all.picker.loadNotes(); open() }
        onOpened: search.forceActiveFocus()
        function go() { if (path && !all.picker.busy) all.picker.share([path], write.checked ? 3 : 1, all.with_) }

        OTextField {
            id: search
            objectName: "noteSearch"
            Layout.fillWidth: true
            placeholderText: app.t.pk_note_search
            onTextEdited: if (!note.shown.some(n => n.path === note.path)) note.path = ""
            onAccepted: { if (note.path) note.go(); else if (note.shown.length) note.path = note.shown[0].path }
            Keys.onDownPressed: { notes.currentIndex = Math.max(0, notes.currentIndex); notes.forceActiveFocus() }
        }
        LoadingBar { Layout.fillWidth: true; running: note.at.state === "loading" || all.picker.busy }
        ListView {
            id: notes
            objectName: "noteList"
            Layout.fillWidth: true
            Layout.preferredHeight: 288
            clip: true
            enabled: !all.picker.busy
            model: note.shown
            keyNavigationEnabled: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ListScrollBar {}
            Keys.onPressed: e => {
                const n = note.shown[currentIndex]
                const enter = e.key === Qt.Key_Return || e.key === Qt.Key_Enter
                if (!n || !enter && e.key !== Qt.Key_Space) return
                e.accepted = true
                if (enter && note.path === n.path) note.go(); else note.path = n.path
            }
            delegate: Row_ {
                required property var modelData
                glyph: "note"
                title: modelData.title
                about: modelData.about
                on: note.path === modelData.path
                focusPolicy: Qt.NoFocus
                Accessible.role: Accessible.RadioButton
                Accessible.name: title
                Accessible.checked: on
                onClicked: note.path = modelData.path
                onDoubleClicked: { note.path = modelData.path; note.go() }
            }
            Column {
                anchors.centerIn: parent
                width: parent.width
                spacing: 12
                visible: note.at.state !== "loading" && !note.shown.length
                Empty { anchors.centerIn: undefined; anchors.horizontalCenter: parent.horizontalCenter
                        text: note.at.state === "problem" ? app.t.pk_note_problem : note.at.state === "none" ? app.t.pk_note_off : search.text.trim() ? app.t.pk_note_none : app.t.pk_note_empty }
                OButton { anchors.horizontalCenter: parent.horizontalCenter; visible: note.at.state === "problem"; text: app.t.pk_retry; onClicked: all.picker.loadNotes() }
            }
        }
        OSwitch { id: write; objectName: "noteWrite"; text: app.t.pk_write }
        Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: app.t.pk_write_lead; wrapMode: Text.Wrap; font.pixelSize: 12; color: all.c.muted }
        footer: [
            OButton { text: app.t.cancel; enabled: !all.picker.busy; onClicked: note.close() },
            OButton { objectName: "shareNote"; kind: "primary"; text: app.t.pk_share; enabled: note.path !== "" && !all.picker.busy; onClicked: note.go() }
        ]
    }
}
