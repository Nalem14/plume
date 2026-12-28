// What was deleted, kept a while: back where it was, or erased for good.
import QtQuick
import "../components"
import "words.js" as W

PageFrame {
    id: page
    readonly property var got: { agenda.web.rev; return visible ? agenda.web.page("trash") : { state: "ready", why: "", list: [] } }
    readonly property int days: 30
    readonly property var list: { const f = plain(find.text); return got.list.filter(x => !f || plain(x.title).includes(f)).slice(0, 200) }
    signal ask(string title, string text, string action, bool danger, var fn)
    function plain(s) { return String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase() }
    title: W.t("trash")
    sub: W.t("trashSub", { n: days })
    state_: got.state
    why: got.why
    onAgain: agenda.web.again("trash")
    actions: OButton { visible: page.got.list.length > 0; iconName: "trash"; danger: true; text: W.t("emptyTrash"); onClicked: page.ask(W.t("emptyQ"), W.t("eraseText"), W.t("emptyTrash"), true, () => agenda.web.purge("")) }
    OTextField { id: find; visible: page.got.list.length > 12; width: parent.width; iconName: "search"; placeholderText: W.t("search"); Accessible.name: W.t("search") }
    Nothing { visible: page.got.state === "ready" && page.got.list.length === 0; title: W.t("trashEmpty"); text: W.t("trashEmptySub", { n: page.days }) }
    Txt { visible: page.got.list.length > 0 && page.list.length === 0; text: W.t("noEventFits"); color: page.c.muted }
    Card {
        visible: page.list.length > 0
        pad: 0
        Repeater {
            model: page.list
            SetRow {
                id: gone
                required property var modelData
                required property int index
                readonly property var info: modelData.info || null
                readonly property string name: modelData.title || W.t("untitled")
                x: 16; width: parent.width - 32
                ruled: index > 0
                label: modelData.cal ? W.t("calNamed", { n: modelData.title }) : name
                sub: {
                    const x = modelData, from = agenda.calendars.find(k => x.from && agenda.web.uriOf(k.id) === x.from)
                    return [W.t("deletedAgo", { d: W.agoDays(x.at) }), x.start ? (x.allDay ? W.dayName(String(x.start).slice(0, 10), true) : W.when(new Date(x.start).getTime() / 1000, true)) : "", from ? from.name : ""].filter(s => s).join(", ")
                }
                OButton { height_: 32; text: W.t("restore"); onClicked: agenda.web.restore(gone.modelData.href) }
                OButton { kind: "quiet"; iconName: "close"; iconSize: 14; height_: 32; implicitWidth: 34; tip: W.t("erase"); Accessible.name: W.t("eraseN", { n: gone.name })
                          onClicked: { const href = gone.modelData.href; page.ask(W.t("eraseQ", { t: gone.name }), W.t("eraseText"), W.t("erase"), true, () => agenda.web.purge(href)) } }
            }
        }
    }
}
