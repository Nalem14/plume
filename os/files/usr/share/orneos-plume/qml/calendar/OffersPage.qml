// The links of times sent: which were taken, by whom, which still wait.
import QtQuick
import "../components"
import "words.js" as W

PageFrame {
    id: page
    readonly property var got: { agenda.web.rev; return visible ? agenda.web.offers() : { state: "ready", why: "", list: [] } }
    signal proposeWanted(var form)
    signal said(string text)
    signal ask(string title, string text, string action, bool danger, var fn)
    title: W.t("offersTitle")
    sub: W.t("offersSub")
    state_: got.state
    why: got.why
    onAgain: agenda.web.again("offers")
    actions: OButton { kind: "primary"; iconName: "plus"; text: W.t("offerTitle"); onClicked: page.proposeWanted({ way: "link" }) }
    Nothing { visible: page.got.state === "ready" && page.got.list.length === 0; title: W.t("noOffer"); text: W.t("noOfferSub") }
    Card {
        visible: page.got.list.length > 0
        pad: 0
        Repeater {
            model: page.got.list
            SetRow {
                id: offer
                required property var modelData
                required property int index
                x: 16; width: parent.width - 32
                ruled: index > 0
                label: modelData.title || W.t("untitled")
                sub: modelData.chosen ? W.t("takenBy", { n: modelData.who, w: W.when(modelData.chosen, true) })
                   : modelData.open ? W.n("slotsLeft", modelData.left) + ", " + W.t("untilD", { d: W.dayName(W.at(modelData.expires).day, true) }) : W.t("overW")
                Icon { visible: !!offer.modelData.chosen; name: "check"; size: 18; color: page.c.okInk }
                OButton { visible: offer.modelData.open; iconName: "link"; height_: 32; text: W.t("copyLink"); onClicked: { plume.copyText(offer.modelData.url); page.said(W.t("linkCopied")) } }
                OButton {
                    kind: "quiet"; iconName: "trash"; height_: 32; implicitWidth: 34; tip: W.t("delete")
                    onClicked: {
                        const id = offer.modelData.id
                        if (offer.modelData.open) page.ask(W.t("delOfferQ"), W.t("delOfferText"), W.t("delete"), true, () => agenda.web.removeOffer(id))
                        else agenda.web.removeOffer(id)
                    }
                }
            }
        }
    }
    Txt { visible: page.got.list.length > 0; width: parent.width; font.pixelSize: 13; color: page.c.muted; text: W.t("offersNote") }
}
