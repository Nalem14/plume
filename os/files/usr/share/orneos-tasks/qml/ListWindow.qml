// A list: its name, its colour; a new one can start from a model. d: {href, name, color, models, then}
import QtQuick
import QtQuick.Layouts
import "components"

Win {
    id: w
    property string color_: d.color || ""
    property var model_: null
    property var models: d.models || []
    property string bad
    readonly property bool fresh: !d.href
    title: app.words[fresh ? "newList" : "nameColor"]
    width: Math.min(520, parent ? parent.width - 32 : 520)
    function ok() {
        const n = name.text.trim()
        if (n === "") { name.forceActiveFocus(); return }
        if (tasks.read("nameTaken", [d.href || "", n])) { bad = app.words.nameTaken; name.forceActiveFocus(); return }
        close()
        tasks.act("saveList", [d.href || "", n, color_, model_ ? model_.tasks : null, d.then || null])
    }
    onOpened: { name.text = d.name || ""; name.forceActiveFocus(); name.selectAll() }
    OTextField { id: name; Layout.fillWidth: true; placeholderText: app.words.listName; Accessible.name: placeholderText; maximumLength: 120; onTextEdited: w.bad = ""; onAccepted: w.ok() }
    Say { visible: w.bad !== ""; Layout.fillWidth: true; text: w.bad; color: theme.c.danger; wrapMode: Text.Wrap }
    Swatches { Layout.fillWidth: true; value: w.color_; onPicked: c => w.color_ = c }
    Say { visible: w.fresh; Layout.topMargin: 6; text: app.words.fromTemplate; font.weight: Font.DemiBold; font.pixelSize: 13; color: theme.c.muted }
    Flow {
        visible: w.fresh
        Layout.fillWidth: true; spacing: 6
        Repeater {
            model: w.models
            Pick { required property var modelData; text: modelData.name; on: !!w.model_ && w.model_.name === modelData.name; onClicked: { w.model_ = on ? null : modelData; if (w.model_ && name.text.trim() === "") name.text = modelData.name } }
        }
    }
    Rectangle {
        visible: !!w.model_
        Layout.fillWidth: true; Layout.preferredHeight: Math.min(220, held.contentHeight + 16)
        radius: 8; color: theme.c.bg; border.width: 1; border.color: theme.c.line
        ListView {
            id: held
            anchors.fill: parent; anchors.margins: 8
            clip: true; boundsBehavior: Flickable.StopAtBounds
            model: w.model_ ? tasks.read("model", [w.model_.tasks]) : []
            delegate: Item {
                required property var modelData
                width: held.width; height: modelData.head ? 32 : 28
                Say { visible: !!parent.modelData.head; x: 4; anchors.bottom: parent.bottom; anchors.bottomMargin: 4; text: parent.modelData.head || ""; font.weight: Font.DemiBold; font.pixelSize: 13; color: theme.c.muted }
                Row {
                    visible: !parent.modelData.head
                    x: 6 + 20 * (parent.modelData.level || 0); anchors.verticalCenter: parent.verticalCenter; spacing: 9
                    Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 13; height: 13; radius: 4; color: "transparent"; border.width: 1.5; border.color: theme.c.muted }
                    Say { text: parent.parent.modelData.text || ""; width: Math.min(implicitWidth, held.width - 110) }
                    Say { text: parent.parent.modelData.dur || ""; font.pixelSize: 13; color: theme.c.muted }
                }
            }
        }
    }
    OButton { visible: !!w.model_ && !!w.model_.own; kind: "quiet"; danger: true; iconName: "trash"; text: app.words.delTemplate; onClicked: { const n = w.model_.name; tasks.act("delTemplate", [n]); w.models = w.models.filter(x => !x.own || x.name !== n); w.model_ = null } }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: app.words.cancel; onClicked: w.close() },
        OButton { kind: "primary"; text: app.words[w.fresh ? "createList" : "save"]; enabled: name.text.trim() !== ""; onClicked: w.ok() }
    ]
}
