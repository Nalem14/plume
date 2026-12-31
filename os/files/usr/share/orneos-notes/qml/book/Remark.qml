// One remark of a reading: its passage, what is corrected, and what one makes of it. small: in the margin of the text.
import QtQuick
import QtQuick.Layouts
import "../components"

Column {
    id: remark
    property var x_: ({})
    property bool small: false
    property bool ro: false
    spacing: small ? 7 : 9
    RowLayout {
        width: parent.width; spacing: 8
        Icon { Layout.alignment: Qt.AlignTop; visible: !!remark.x_.ornis; name: "ornis-mascot"; size: remark.small ? 20 : 24 }
        Say { Layout.fillWidth: true; Layout.topMargin: 1; text: remark.x_.title || ""; size: remark.small ? 13.5 : 15.5; font.weight: Font.Bold; wrapMode: Text.Wrap }
        Source { Layout.alignment: Qt.AlignTop; visible: !remark.small && !!remark.x_.source; of: remark.x_.source || null }
    }
    Text {
        visible: !!remark.x_.diff || !remark.small && !!remark.x_.quote
        width: parent.width; wrapMode: Text.Wrap
        textFormat: remark.x_.diff ? Text.StyledText : Text.PlainText
        text: remark.x_.diff || (remark.x_.quote ? "« " + remark.x_.quote + " »" : "")
        font.family: "Literata"; font.pixelSize: remark.small ? 14 : 16; lineHeight: 1.18
        color: theme.c.text
    }
    // the other passage, the one it does not agree with
    Column {
        visible: !!remark.x_.source2
        width: parent.width; spacing: 5
        Text { visible: !!remark.x_.quote2; width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText; text: "« " + (remark.x_.quote2 || "") + " »"; font.family: "Literata"; font.pixelSize: remark.small ? 14 : 16; lineHeight: 1.18; color: theme.c.muted }
        Source { of: remark.x_.source2 || null }
    }
    Linked { width: parent.width; parts: remark.x_.say || []; size: remark.small ? 13 : 14 }
    Flow {
        width: parent.width; spacing: 6; topPadding: 2
        component Act: OButton { height_: remark.small ? 28 : 32; font.pixelSize: remark.small ? 13 : 14 }
        Act { visible: !remark.ro && !!(remark.x_.fix || remark.x_.all); kind: "primary"; text: remark.x_.all ? books.t.rvAll : books.t.correct; onClicked: books.ornis.settle(remark.x_.id, remark.x_.scene, "done") }
        Act { visible: !remark.ro; text: books.t.asWanted; onClicked: books.ornis.settle(remark.x_.id, remark.x_.scene, "kept") }
        Act { visible: !remark.ro && !!remark.x_.ornis && !remark.x_.fix && !remark.x_.all; kind: "quiet"; text: books.t.rvSettled; onClicked: books.ornis.settle(remark.x_.id, remark.x_.scene, "done") }
        Act { visible: !remark.small; kind: "quiet"; text: books.t.rvSee; onClicked: book.go("write", remark.x_.scene, remark.x_.find ? { find: remark.x_.find } : { at: "start" }) }
    }
}
