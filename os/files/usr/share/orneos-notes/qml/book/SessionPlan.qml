// An appointment with oneself, in the calendar
import QtQuick
import QtQuick.Layouts
import "../components"

ODialog {
    id: plan
    title: books.t.planSession
    width: Math.min(420, parent ? parent.width - 48 : 420)
    function start() { pick.reset(); open() }
    SessionPick { id: pick; Layout.fillWidth: true; must: true }
    footer: [Item { Layout.fillWidth: true }, OButton { text: books.t.cancel; onClicked: plan.close() }, OButton { kind: "primary"; text: books.t.planSession; onClicked: { plan.close(); books.addSession(pick.at()) } }]
}
