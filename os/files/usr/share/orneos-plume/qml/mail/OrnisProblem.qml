// Why Ornis gave nothing, where it was asked: a sentence, « Réessayer » when it can help, the AI offers when the limit is
// what stops it (a link, never for a failure). problem: {kind, when} (plume_core/mailornis.py), null: nothing shown.
import QtQuick
import QtQuick.Layouts
import "../components"

Rectangle {
    id: no
    readonly property var c: theme.c
    property var problem: null
    property bool retriable: true
    property bool closable: true
    readonly property string kind: problem ? problem.kind : ""
    readonly property bool quota: kind === "quota"
    readonly property bool canRetry: retriable && ["quota", "session", "nomic", "empty"].indexOf(kind) < 0
    signal retry()
    signal closed()

    visible: !!problem && kind !== "cancel"
    implicitHeight: visible ? line.implicitHeight + 16 : 0
    radius: 8
    color: quota ? c.tint : c.saffronTint
    Accessible.role: Accessible.AlertMessage
    Accessible.name: said.text

    GridLayout {
        id: line
        // the buttons under the sentence when both do not fit
        readonly property bool stacked: no.width < 460
        anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: 12; rightMargin: 8; topMargin: 8 }
        columns: 4
        columnSpacing: 8; rowSpacing: 6
        Icon { name: no.quota ? "clock" : "warning"; size: 17; color: no.quota ? no.c.accent : no.c.saffronInk; Layout.alignment: Qt.AlignTop; Layout.topMargin: 5 }
        Text {
            id: said
            textFormat: Text.PlainText
            Layout.fillWidth: true
            Layout.minimumHeight: 28
            verticalAlignment: Text.AlignVCenter
            text: no.problem ? OrnisMail.why(no.problem) : ""
            wrapMode: Text.Wrap
            font.family: "Schibsted Grotesk"; font.pixelSize: 14
            color: no.quota ? no.c.text : no.c.saffronInk
        }
        Row {
            visible: no.quota || no.canRetry
            Layout.row: line.stacked ? 1 : 0; Layout.column: line.stacked ? 1 : 2
            Layout.columnSpan: 1
            spacing: 6
            OButton { visible: no.quota; height_: 28; kind: "accent"; iconName: "ornis"; iconSize: 15; text: OrnisMail.t("ornisOffers"); onClicked: plume.openUrl(mailornis.offers) }
            OButton { visible: no.canRetry; height_: 28; iconName: "refresh"; iconSize: 14; text: OrnisMail.t("retry"); onClicked: no.retry() }
        }
        OButton {
            visible: no.closable
            Layout.row: 0; Layout.column: 3; Layout.alignment: Qt.AlignTop
            kind: "quiet"; height_: 28; implicitWidth: 28; iconName: "close"; iconSize: 11
            tip: OrnisMail.t("close"); onClicked: no.closed()
        }
    }
}
