// The notes of the calls of a conversation (callnotes.py), in place of its chat: the list, or one of them — the minutes
// Ornis wrote at the end, who does what (to Tâches), the transcript. The same as Meet web's (js/meet-notes.js).
import QtCore as Std               // StandardPaths only: its Settings would hide ours
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "components"

Rectangle {
    id: pane
    objectName: "notesPane"
    readonly property var c: theme.c
    readonly property var p: calls.notes.page
    readonly property var n: p.one || ({})
    readonly property bool single: !!p.one
    readonly property bool narrow: width < 720
    property var picked: []                 // the tasks ticked, by their rank
    signal closeWanted()
    color: c.bg

    function openList() { calls.notes.openList(meet.current) }
    onNChanged: if (pane.pickedOf !== n.id || picked.length !== (n.minutes && n.minutes.actions || []).length) {
        pickedOf = n.id || 0
        picked = (n.minutes && n.minutes.actions || []).map(() => true)
    }
    property int pickedOf: 0
    onVisibleChanged: if (!visible) calls.notes.closePage()

    component Head: Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        font.pixelSize: 14; font.weight: Font.DemiBold; color: pane.c.text
        elide: Text.ElideRight
    }
    component Body: Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        wrapMode: Text.WordWrap; lineHeight: 1.3
        font.pixelSize: 14; color: pane.c.body
    }
    component Box: Surface {
        default property alias inside: boxCol.data
        Layout.fillWidth: true
        Layout.alignment: Qt.AlignTop
        implicitHeight: boxCol.implicitHeight + 36
        ColumnLayout { id: boxCol; x: 20; y: 18; width: parent.width - 40; spacing: 10 }
    }
    component Points: Box {
        id: points
        property string title
        property var items: []
        visible: items.length > 0
        Head { text: points.title }
        Repeater {
            model: points.items
            RowLayout {
                required property string modelData
                Layout.fillWidth: true
                spacing: 10
                Rectangle { implicitWidth: 5; implicitHeight: 5; radius: 3; color: pane.c.accent; Layout.alignment: Qt.AlignTop; Layout.topMargin: 8 }
                Body { text: parent.modelData }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 14; Layout.rightMargin: 14; Layout.topMargin: 12; Layout.bottomMargin: 6
            spacing: 6
            OButton { objectName: "notesBack"; kind: "quiet"; iconName: "chevronLeft"; text: pane.single ? app.t.cn_all : app.t.cn_back
                      onClicked: pane.single ? pane.openList() : pane.closeWanted() }
            Item { Layout.fillWidth: true }
            OButton { visible: pane.single; kind: "quiet"; iconName: "close"; tip: app.t.cn_back; onClicked: pane.closeWanted() }
        }
        ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true
            Item {
                width: scroll.availableWidth
                implicitHeight: col.implicitHeight + 40
                ColumnLayout {
                    id: col
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: 6
                    width: Math.min(parent.width - (pane.narrow ? 28 : 48), 940)
                    spacing: 14

                    Hero {
                        Layout.fillWidth: true
                        tint: pane.c.famCommunicate
                        titleSize: pane.narrow ? 22 : 28
                        kicker: pane.single && pane.n.byName ? app.t.cn_by.replace("%1", pane.n.byName) : app.t.cn_title
                        title: meet.room.name || ""
                        meta: !pane.single || !pane.n.when ? "" : pane.n.when + "  ·  " + app.t.cn_minutes.replace("%1", pane.n.length)
                              + (pane.n.lines.length ? "  ·  " + app.plural("cn_voices", pane.n.voices) + "  ·  " + app.plural("cn_words", pane.n.words) : "")
                        OButton { visible: !!pane.n.hasMinutes; kind: "accent"; iconName: "note"; text: pane.narrow ? "" : app.t.to_notes; tip: app.t.to_notes
                                  onClicked: app.toast(app.toNotes((meet.room.name || "Meet") + " · " + pane.n.when, calls.notes.markdown() + "\n\n[" + (meet.room.name || "Meet") + "](" + (meet.room.link || "") + ")")
                                                       ? app.t.sent_to_notes : app.t.notes_unavailable) }
                        OButton { visible: (pane.n.lines || []).length > 0; kind: "quiet"; iconName: "download"; tip: app.t.cn_download; onClicked: saver.open() }
                        OButton { objectName: "notesDelete"; visible: !!(pane.single && pane.n.status && pane.n.status !== "live" && (pane.n.mine || meet.room.moderator))
                                  kind: "quiet"; danger: true; iconName: "trash"; tip: app.t.cn_delete
                                  onClicked: sure.ask(app.t.cn_delete, app.t.cn_delete_ask, [{ id: "no", text: app.t.cancel }, { id: "yes", text: app.t.cn_delete, kind: "danger" }],
                                                      id => { if (id === "yes") calls.notes.remove() }) }
                    }

                    Box { visible: pane.p.error !== ""; Body { text: pane.p.error || "" } }
                    Box { visible: !pane.p.loaded && pane.p.error === ""; OrnisThinking { Layout.fillWidth: true } }

                    // ---- the list
                    Box {
                        visible: !pane.single && !!pane.p.loaded && pane.p.error === "" && pane.p.list.length === 0
                        Body { text: app.t.cn_none; color: pane.c.muted }
                    }
                    Repeater {
                        model: pane.single ? [] : (pane.p.list || [])
                        Surface {
                            id: rowCard
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: 68
                            color: rowHover.hovered ? pane.c.hover : pane.c.card
                            Accessible.role: Accessible.Button
                            Accessible.name: modelData.when
                            HoverHandler { id: rowHover; cursorShape: Qt.PointingHandCursor }
                            TapHandler { onTapped: calls.notes.openOne(meet.current, rowCard.modelData.id) }
                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 18; anchors.rightMargin: 14
                                spacing: 14
                                Icon { name: "note"; size: 20; color: pane.c.accent }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Head { text: rowCard.modelData.when }
                                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: rowCard.modelData.state.replace(/\n/g, " "); elide: Text.ElideRight; font.pixelSize: 13; color: pane.c.muted }
                                }
                                Icon { name: "chevronRight"; size: 16; color: pane.c.muted }
                            }
                        }
                    }

                    // ---- one of them
                    Box {
                        visible: pane.single && (pane.n.status === "live" || pane.n.status === "writing")
                        RowLayout {
                            spacing: 12
                            BusyIndicator { running: parent.visible; implicitWidth: 24; implicitHeight: 24 }
                            Body { text: pane.n.state || "" }
                        }
                    }
                    Box {
                        visible: pane.single && pane.n.status === "transcript"
                        Head { text: app.t.cn_state_transcript }
                        Body { text: app.t.cn_only_lead; color: pane.c.muted }
                        OButton { visible: !!pane.n.mine && (pane.n.lines || []).length >= 3; kind: "primary"; iconName: "ornis"; text: app.t.cn_write; onClicked: calls.notes.write() }
                    }
                    GridLayout {
                        visible: !!pane.n.hasMinutes
                        Layout.fillWidth: true
                        columns: pane.narrow ? 1 : 2
                        columnSpacing: 14; rowSpacing: 14
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.preferredWidth: 3
                            Layout.alignment: Qt.AlignTop
                            spacing: 14
                            Box { Head { text: app.t.cn_summary } Body { text: (pane.n.minutes || {}).summary || "" } }
                            Points { title: app.t.cn_decisions; items: (pane.n.minutes || {}).decisions || [] }
                            Points { title: app.t.cn_questions; items: (pane.n.minutes || {}).questions || [] }
                        }
                        Box {
                            Layout.preferredWidth: 2
                            Head { text: app.t.cn_actions }
                            Body { visible: tasks.count === 0; text: app.t.cn_no_actions; color: pane.c.muted }
                            Repeater {
                                id: tasks
                                model: (pane.n.minutes || {}).actions || []
                                CheckBox {
                                    id: taskBox
                                    required property var modelData
                                    required property int index
                                    Layout.fillWidth: true
                                    text: modelData.title
                                    checked: pane.picked[index] !== false
                                    onToggled: { const l = pane.picked.slice(); l[index] = checked; pane.picked = l }
                                    readonly property real room: width - 34
                                    indicator: Rectangle {
                                        y: 2; implicitWidth: 20; implicitHeight: 20; radius: 6
                                        color: taskBox.checked ? pane.c.action : "transparent"
                                        border.width: taskBox.visualFocus ? 2 : taskBox.checked ? 0 : 1
                                        border.color: taskBox.visualFocus ? pane.c.saffron : pane.c.line
                                        Icon { anchors.centerIn: parent; visible: taskBox.checked; name: "check"; size: 14; color: theme.dark ? "#0B1A33" : "white" }
                                    }
                                    padding: 0; topPadding: 2; bottomPadding: 6
                                    contentItem: Column {
                                        leftPadding: 30
                                        Text { width: taskBox.room; textFormat: Text.PlainText; text: taskBox.modelData.title; wrapMode: Text.WordWrap; font.pixelSize: 14; color: pane.c.text }
                                        Text { width: taskBox.room; visible: text !== ""; textFormat: Text.PlainText; elide: Text.ElideRight; font.pixelSize: 12; color: pane.c.muted
                                               text: [taskBox.modelData.who, taskBox.modelData.when].filter(x => x).join("  ·  ") }
                                    }
                                }
                            }
                            OButton {
                                readonly property var chosen: ((pane.n.minutes || {}).actions || []).filter((a, i) => pane.picked[i] !== false)
                                visible: tasks.count > 0
                                enabled: chosen.length > 0
                                kind: "primary"; iconName: "checklist"
                                text: app.plural("add_tasks", chosen.length)
                                onClicked: app.toast(app.toTasks(chosen, meet.room.link || "") ? app.t.tasks_added : app.t.tasks_unavailable)
                            }
                        }
                    }
                    Box {
                        visible: (pane.n.lines || []).length > 0
                        AbstractButton {
                            id: fold
                            property bool open: false
                            readonly property bool shown: open || !pane.n.hasMinutes
                            Layout.fillWidth: true
                            implicitHeight: 24
                            enabled: !!pane.n.hasMinutes
                            Accessible.name: app.t.cn_transcript
                            onClicked: open = !open
                            contentItem: RowLayout {
                                spacing: 8
                                Head { text: app.t.cn_transcript }
                                Icon { visible: fold.enabled; name: fold.open ? "chevronUp" : "chevronDown"; size: 16; color: pane.c.muted }
                            }
                        }
                        Repeater {
                            model: fold.shown ? (pane.n.lines || []) : []
                            Item {                       // its own width: the layout inside follows it, not the other way round
                                required property var modelData
                                Layout.fillWidth: true
                                implicitHeight: words.implicitHeight
                                TranscriptLine { id: words; width: parent.width; line: parent.modelData; ink: pane.c.text; body: pane.c.body; muted: pane.c.muted }
                            }
                        }
                    }
                }
            }
        }
    }
    ChoiceDialog { id: sure }
    FileDialog {
        id: saver
        fileMode: FileDialog.SaveFile
        title: app.t.save_as
        currentFolder: Std.StandardPaths.writableLocation(Std.StandardPaths.DownloadLocation)
        selectedFile: Std.StandardPaths.writableLocation(Std.StandardPaths.DownloadLocation) + "/" + encodeURIComponent((meet.room.name || "Meet").replace(/[\\/:*?"<>|]/g, "") + ".txt")
        onAccepted: if (!app.saveText(String(selectedFile), calls.notes.transcript())) app.toast(app.t.cn_not_saved)
    }
}
