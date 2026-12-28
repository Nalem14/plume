// Something of another app put beside an event: a note, an e-mail, a task, a card, a room, an event, a contact found in a
// few letters; or files of the Drive, folder by folder.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "words.js" as W

ODialog {
    id: dialog
    property string kind: "note"
    property string folder: "/"
    property var got: null              // null: being read
    property string why: ""
    property int job: -1
    property var chosen: []             // files taken, by their address
    property var dirs: ({})             // the folders gone through, by their path: one can be taken whole
    readonly property var whole: drive && folder !== "/" && field.text.trim().length < 2 ? dirs[folder] || null : null
    readonly property bool drive: kind === "file"
    signal picked(var list)            // [{title, url, kind, …}]
    function show(kind_, seed) {
        kind = kind_; folder = "/"; chosen = []; got = null; why = ""
        field.text = kind_ === "mail" && seed ? seed.split(/\s+/).slice(0, 3).join(" ") : ""
        open(); look(); field.forceActiveFocus()
    }
    function look() {
        const q = field.text.trim()
        got = null; why = ""
        job = drive && q.length < 2 ? agenda.web.find("folder", folder) : agenda.web.find(kind, q)
    }
    function flip(x) { chosen = chosen.some(y => y.url === x.url) ? chosen.filter(y => y.url !== x.url) : chosen.concat([x]) }
    function sub(x) { return x.startTs ? W.whenOf(x, true) : x.sub || "" }
    Connections {
        target: agenda.web
        function onFound(number, list, why) { if (number === dialog.job) { dialog.got = list; dialog.why = why } }
    }
    title: W.t(drive ? "fromDrive" : "kd_" + kind)
    width: Math.min(520, parent ? parent.width - 48 : 520)
    OTextField {
        id: field
        Layout.fillWidth: true
        iconName: "search"
        placeholderText: dialog.drive ? W.t("findFile") : W.t("kdPh_" + dialog.kind)
        Accessible.name: placeholderText
        onTextChanged: later.restart()
        onAccepted: if (dialog.got && dialog.got.length && !dialog.drive) list.take(dialog.got[0])
        Timer { id: later; interval: 260; onTriggered: if (dialog.opened) dialog.look() }
    }
    Flow {
        visible: dialog.drive && field.text.trim().length < 2
        Layout.fillWidth: true
        spacing: 2
        Repeater {
            model: ["/"].concat(dialog.folder.split("/").filter(x => x))
            OButton {
                required property string modelData
                required property int index
                kind: "quiet"; height_: 28; text: (index > 1 ? "/ " : "") + (index ? modelData : "Drive")
                onClicked: { dialog.folder = "/" + dialog.folder.split("/").filter(x => x).slice(0, index).join("/"); dialog.look() }
            }
        }
    }
    OButton {
        readonly property bool on: !!dialog.whole && dialog.chosen.some(y => y.url === dialog.whole.url)
        visible: !!dialog.whole
        Layout.fillWidth: true
        kind: on ? "accent" : "secondary"; height_: 36; iconName: on ? "check" : "folder"
        text: dialog.whole ? W.t("wholeFolder", { n: dialog.whole.name }) : ""
        Accessible.role: Accessible.CheckBox; Accessible.checked: on
        onClicked: dialog.flip(dialog.whole)
    }
    ListView {
        id: list
        Layout.fillWidth: true
        Layout.preferredHeight: 320
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        model: dialog.got || []
        function take(x) {
            if (x.dir) { dialog.dirs = Object.assign({}, dialog.dirs, { [x.path]: x }); dialog.folder = x.path; dialog.look(); return }
            if (dialog.drive) { dialog.flip(x); return }
            dialog.picked([{ url: x.url, title: x.title, kind: dialog.kind }]); dialog.close()
        }
        delegate: AbstractButton {
            id: row
            required property var modelData
            readonly property bool on: dialog.chosen.some(y => y.url === modelData.url)
            readonly property string sub: dialog.sub(modelData)
            width: ListView.view.width; height: sub ? 48 : 38
            hoverEnabled: true
            Accessible.name: (modelData.title || modelData.name || "") + (sub ? ", " + sub : "")
            onClicked: list.take(modelData)
            background: Rectangle { radius: 7; color: row.on ? theme.c.tint : row.hovered || row.visualFocus ? theme.c.hover : "transparent" }
            contentItem: RowLayout {
                spacing: 10
                Icon { Layout.leftMargin: 10; name: row.on ? "check" : row.modelData.dir ? "folder" : /^image/.test(row.modelData.type || "") ? "image" : W.KIND_ICON[dialog.kind]; size: 17; color: theme.c.accent }
                Column {
                    Layout.fillWidth: true
                    Txt { width: parent.width; text: row.modelData.title || row.modelData.name || W.t("untitled"); wrapMode: Text.NoWrap; elide: Text.ElideRight }
                    Txt { width: parent.width; visible: row.sub !== ""; text: row.sub; font.pixelSize: 12; color: theme.c.muted; wrapMode: Text.NoWrap; elide: Text.ElideRight }
                }
                Icon { visible: !!row.modelData.dir; Layout.rightMargin: 10; name: "chevronRight"; size: 14; color: theme.c.muted }
            }
        }
        Txt {
            anchors.centerIn: parent
            visible: dialog.got === null || dialog.got.length === 0
            width: parent.width - 40; horizontalAlignment: Text.AlignHCenter
            color: theme.c.muted
            text: dialog.got === null ? W.t("reading") : dialog.why || W.t(field.text.trim() || dialog.drive || dialog.kind === "note" || dialog.kind === "task" ? "nothingFits" : "typeToFind")
        }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: W.t("cancel"); onClicked: dialog.close() },
        OButton { visible: dialog.drive; kind: "primary"; enabled: dialog.chosen.length > 0; text: dialog.chosen.length ? W.n("attachN", dialog.chosen.length) : W.t("attach")
                  onClicked: { dialog.picked(dialog.chosen.map(x => ({ url: x.url, title: x.name || x.title, name: x.name || x.title, type: x.dir ? "httpd/unix-directory" : x.type || "", id: String(x.id || ""), path: x.path || "", kind: "file" }))); dialog.close() } }
    ]
}
