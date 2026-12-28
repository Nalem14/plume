// What an event holds beside its title, its times and its guests: its files, what it is linked to, whether it takes time, who
// sees it, its status, its categories, its colour, its time zone. `v` is what is chosen; the editor writes what changed.
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"
import "words.js" as W

ColumnLayout {
    id: more
    property var v: ({})
    property bool allDay: false
    property string title: ""
    property bool guests: false
    property bool unfolded: false
    property int job: -1                    // files on their way
    readonly property var c: theme.c
    signal said(string text)
    spacing: 12
    function set(key, value) { const x = {}; x[key] = value; v = Object.assign({}, v, x) }
    function url(text) { const u = text.trim(); return /^[a-z][a-z0-9+.-]*:/i.test(u) ? u : /^[^\s/]+\.[^\s/]{2,}/.test(u) ? "https://" + u : "" }
    function city(zone) { return String(zone).split("/").pop().replace(/_/g, " ") }
    function send(paths) { job = agenda.web.sendFiles(paths) }
    function putFiles(list) {
        const had = v.attach || []
        list = list.filter(x => !had.some(a => a.url === x.url || (a.id && String(a.id) === String(x.id || ""))))      // already there: not twice
        set("attach", had.concat(list.map(x => ({ url: x.url, name: x.name, type: x.type || "", id: String(x.id || ""), path: x.path || "" }))))
        if (guests && list.length) give.show(list)
    }
    Connections {
        target: agenda.web
        function onFound(number, list, why) {
            if (number === more.job) { more.job = -1; if (list.length) more.putFiles(list); else more.said(why || W.t("errFailed")) }
            else if (number === give.job) {
                give.job = -1
                if (why) { more.said(why); return }
                more.set("attach", (more.v.attach || []).map(a => { const x = list.find(y => String(y.id) === String(a.id) && a.id); return x ? Object.assign({}, a, { url: x.url }) : a }))
                give.close()
            }
        }
    }

    component Held: AbstractButton {            // a file or a link: opened by a click, taken away by its cross
        id: held
        property string iconName
        signal dropped()
        Layout.fillWidth: true
        implicitHeight: 36
        hoverEnabled: true
        Accessible.name: text
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        background: Rectangle { radius: 8; color: held.hovered ? more.c.hover : more.c.bg; border.width: held.visualFocus ? 2 : 1; border.color: held.visualFocus ? more.c.saffron : more.c.hairline }
        contentItem: RowLayout {
            spacing: 8
            Icon { Layout.leftMargin: 10; name: held.iconName; size: 16; color: more.c.accent }
            Txt { Layout.fillWidth: true; text: held.text; font.pixelSize: 13; wrapMode: Text.NoWrap; elide: Text.ElideRight }
            OButton { kind: "quiet"; height_: 26; implicitWidth: 26; iconName: "close"; iconSize: 11; tip: W.t("remove"); onClicked: held.dropped() }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: 10
        Icon { Layout.alignment: Qt.AlignTop; Layout.topMargin: 9; name: "clip"; size: 18; color: more.c.muted }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 6
            Repeater {
                model: more.v.attach || []
                Held {
                    required property var modelData
                    required property int index
                    iconName: /^image/.test(modelData.type) ? "image" : "document"
                    text: modelData.name || modelData.url.replace(/^https?:\/\//, "")
                    onClicked: plume.openUrl(modelData.url)
                    onDropped: { const at = index; more.set("attach", more.v.attach.filter((x, i) => i !== at)) }
                }
            }
            Repeater {
                model: more.v.links || []
                Held {
                    required property var modelData
                    required property int index
                    iconName: W.KIND_ICON[modelData.kind] || "link"
                    text: modelData.title || modelData.url.replace(/^https?:\/\//, "")
                    onClicked: plume.openUrl(modelData.url)
                    onDropped: { const at = index; more.set("links", more.v.links.filter((x, i) => i !== at)) }
                }
            }
            Flow {
                Layout.fillWidth: true
                spacing: 4
                OButton {
                    id: attachButton
                    kind: "quiet"; height_: 34; iconName: "plus"; enabled: more.job < 0
                    text: W.t(more.job >= 0 ? "sendingFile" : "attachFile")
                    onClicked: attachMenu.open()
                    OMenu {
                        id: attachMenu
                        y: attachButton.height + 4
                        OMenuItem { text: W.t("fromDrive"); iconName: "folder"; onTriggered: things.show("file") }
                        OMenuItem { text: W.t("fromHere"); iconName: "import"; onTriggered: files.open() }
                        OMenuItem { text: W.t("aLink"); iconName: "link"; onTriggered: address.show("attach") }
                    }
                }
                OButton {
                    id: linkButton
                    kind: "quiet"; height_: 34; iconName: "link"; text: W.t("addLink")
                    onClicked: linkMenu.open()
                    OMenu {
                        id: linkMenu
                        y: linkButton.height + 4
                        Repeater {
                            model: ["note", "mail", "task", "card", "meet", "event", "contact"]
                            OMenuItem { required property string modelData; text: W.t("kd_" + modelData); iconName: W.KIND_ICON[modelData]; onTriggered: things.show(modelData, more.title) }
                        }
                        OMenuItem { text: W.t("anAddress"); iconName: "globe"; onTriggered: address.show("links") }
                    }
                }
            }
        }
    }
    AbstractButton {
        id: fold
        Layout.fillWidth: true
        implicitHeight: 32
        hoverEnabled: true
        Accessible.name: W.t("details"); Accessible.role: Accessible.Button
        onClicked: more.unfolded = !more.unfolded
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        background: Rectangle { radius: 6; color: fold.hovered ? more.c.hover : "transparent"; border.width: fold.visualFocus ? 2 : 0; border.color: more.c.saffron }
        contentItem: RowLayout {
            spacing: 8
            Icon { Layout.leftMargin: 2; name: more.unfolded ? "chevronDown" : "chevronRight"; size: 14; color: more.c.muted }
            Txt { Layout.fillWidth: more.unfolded; text: W.t("details"); font.weight: Font.DemiBold }
            Txt {
                Layout.fillWidth: true
                visible: !more.unfolded
                font.pixelSize: 13; color: more.c.muted; wrapMode: Text.NoWrap; elide: Text.ElideRight
                text: [W.t(more.v.free ? "freeWord" : "busy")].concat(more.v.cls && more.v.cls !== "PUBLIC" ? [W.t(more.v.cls === "PRIVATE" ? "clsPrivate" : "clsBusy")] : [],
                       more.v.status === "TENTATIVE" ? [W.t("stMaybe")] : more.v.status === "CANCELLED" ? [W.t("cancelled")] : [], more.v.tags || []).join(", ")
            }
        }
    }
    component Pick: OComboBox {
        id: box
        property string key
        property var options: []
        implicitWidth: 220; implicitHeight: 34; font.pixelSize: 14
        model: options.map(x => ({ value: x[0], text: x[1] }))
        currentIndex: Math.max(0, options.findIndex(x => x[0] === more.v[key]))
        onActivated: index => more.set(key, options[index][0])
    }
    Card {
        visible: more.unfolded
        Layout.fillWidth: true
        Layout.preferredHeight: implicitHeight
        pad: 14
        SetRow { ruled: false; label: W.t("showMe"); sub: more.v.free ? W.t("freeSub") : ""; Pick { key: "free"; options: [[false, W.t("busy")], [true, W.t("freeWord")]]; Accessible.name: W.t("showMe") } }
        SetRow { label: W.t("sharedAs"); sub: W.t(more.v.cls === "PRIVATE" ? "clsPrivateSub" : more.v.cls === "CONFIDENTIAL" ? "clsBusySub" : "clsPublicSub")
                 Pick { key: "cls"; options: [["PUBLIC", W.t("clsPublic")], ["CONFIDENTIAL", W.t("clsBusy")], ["PRIVATE", W.t("clsPrivate")]]; Accessible.name: W.t("sharedAs") } }
        SetRow { label: W.t("status"); Pick { key: "status"; options: [["CONFIRMED", W.t("stSure")], ["TENTATIVE", W.t("stMaybe")], ["CANCELLED", W.t("cancelled")]]; Accessible.name: W.t("status") } }
        SetRow {
            label: W.t("category")
            Flow {
                Layout.preferredWidth: 270
                layoutDirection: Qt.RightToLeft
                spacing: 6
                OButton {
                    id: tagAdd
                    height_: 28; iconName: "tag"; iconSize: 14; text: (more.v.tags || []).length ? "" : W.t("add"); tip: W.t("category")
                    onClicked: tagMenu.open()
                    Popup {
                        id: tagMenu
                        y: parent.height + 4; x: parent.width - width; width: 240; padding: 8; margins: 8
                        onOpened: { tagField.text = ""; tagField.forceActiveFocus() }
                        background: Surface { radius: 10 }
                        function flip(tag) { const has = more.v.tags || []; more.set("tags", has.indexOf(tag) >= 0 ? has.filter(x => x !== tag) : has.concat([tag])) }
                        contentItem: Column {
                            spacing: 2
                            OTextField { id: tagField; width: 224; placeholderText: W.t("newCategory"); Accessible.name: placeholderText; onAccepted: { const s = text.trim(); if (s && (more.v.tags || []).indexOf(s) < 0) tagMenu.flip(s); tagMenu.close() } }
                            Repeater {
                                model: tagMenu.visible ? agenda.web.tags() : []
                                OMenuItem { required property string modelData; width: 224; text: modelData; iconName: (more.v.tags || []).indexOf(modelData) >= 0 ? "check" : "tag"; onTriggered: tagMenu.flip(modelData) }
                            }
                        }
                    }
                }
                Repeater {
                    model: more.v.tags || []
                    Chip { required property string modelData; iconName: "close"; text: modelData; onClicked: tagMenu.flip(modelData) }
                }
            }
        }
        SetRow { label: W.t("color"); Swatches { Layout.preferredWidth: 270; value: more.v.eventColor || ""; none: W.t("calColor"); onPicked: color => more.set("eventColor", color) } }
        SetRow { visible: !more.allDay; height: visible ? implicitHeight : 0; label: W.t(more.v.zone ? "zoneStart" : "timeZone")
                 OButton { height_: 32; iconName: "globe"; iconSize: 15; text: more.city(more.v.zone || agenda.web.homeZone); onClicked: zones.open()
                           ZonePick { id: zones; y: parent.height + 4; x: parent.width - width; value: more.v.zone || agenda.web.homeZone; onPicked: zone => { more.set("zone", zone === agenda.web.homeZone ? "" : zone); if (!more.v.zone) more.set("zoneEnd", "") } } } }
        SetRow { visible: !more.allDay && !!more.v.zone; height: visible ? implicitHeight : 0; label: W.t("zoneEnd")
                 OButton { height_: 32; iconName: "globe"; iconSize: 15; text: more.city(more.v.zoneEnd || more.v.zone || ""); onClicked: endZones.open()
                           ZonePick { id: endZones; y: parent.height + 4; x: parent.width - width; value: more.v.zoneEnd || more.v.zone || ""; onPicked: zone => more.set("zoneEnd", zone === more.v.zone ? "" : zone) } } }
        SetRow { visible: !more.allDay; height: visible ? implicitHeight : 0; label: W.t("focus"); sub: W.t("focusSub"); OSwitch { checked: !!more.v.focus; Accessible.name: W.t("focus"); onToggled: more.set("focus", checked) } }
        SetRow { visible: more.guests; height: visible ? implicitHeight : 0; label: W.t("guestsOnly"); sub: W.t("guestsOnlySub"); OSwitch { checked: !!more.v.closed; Accessible.name: W.t("guestsOnly"); onToggled: more.set("closed", checked) } }
    }

    ThingPick { id: things; onPicked: list => kind === "file" ? more.putFiles(list) : more.set("links", (more.v.links || []).concat(list)) }
    FileDialog { id: files; fileMode: FileDialog.OpenFiles; onAccepted: more.send(selectedFiles.map(String)) }
    ODialog {
        id: address
        property string to: "links"
        property bool bad: false
        function show(where) { to = where; bad = false; addressField.text = ""; open(); addressField.forceActiveFocus() }
        function keep() {
            const u = more.url(addressField.text)
            if (!u) { bad = true; return }
            more.set(to, (more.v[to] || []).concat([to === "links" ? { url: u, title: "", kind: "" } : { url: u, name: "", type: "", id: "" }]))
            close()
        }
        title: W.t(to === "links" ? "anAddress" : "aLink")
        width: Math.min(420, parent ? parent.width - 48 : 420)
        OTextField { id: addressField; Layout.fillWidth: true; placeholderText: "https://"; Accessible.name: address.title; onAccepted: address.keep(); onTextChanged: address.bad = false }
        Txt { visible: address.bad; Layout.fillWidth: true; text: W.t("badLink"); font.pixelSize: 13; color: more.c.danger }
        footer: [ Item { Layout.fillWidth: true }, OButton { text: W.t("cancel"); onClicked: address.close() }, OButton { kind: "primary"; text: W.t("add"); onClicked: address.keep() } ]
    }
    // the guests must be able to open them: a link for each, when it is wanted
    ODialog {
        id: give
        property var list: []
        property int job: -2
        function show(files_) { list = files_.filter(x => x.path); if (list.length) open() }
        title: W.t("giveFiles")
        width: Math.min(440, parent ? parent.width - 48 : 440)
        Txt { Layout.fillWidth: true; text: W.n("giveFilesText", give.list.length, { f: W.list(give.list.map(x => x.name)) }) }
        Txt { Layout.fillWidth: true; font.pixelSize: 13; color: more.c.muted; text: W.t("giveFilesSub") }
        footer: [ Item { Layout.fillWidth: true }, OButton { text: W.t("notNow"); onClicked: give.close() }, OButton { kind: "primary"; enabled: give.job < 0; text: W.t("giveLink"); onClicked: give.job = agenda.web.openFiles(give.list) } ]
    }
}
