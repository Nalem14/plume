// Invitations: my own day under each, to answer knowingly; what I still wait an answer for; the answers already given.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/colors.js" as Colors
import "../components/dates.js" as D
import "words.js" as W

PageFrame {
    id: page
    property bool past: false                    // the answers already given, unfolded
    readonly property var list: { agenda.web.rev; agenda.revision; return visible ? agenda.web.invites() : [] }
    readonly property var late: { agenda.web.rev; agenda.revision; return visible ? agenda.web.waiting() : [] }
    readonly property var given: { agenda.revision; return visible ? agenda.invitations("history") : [] }
    signal opened(var occ)
    signal answered(var occ, string status)
    signal replyWanted(var occ, string status)
    title: W.t("invites")
    sub: W.t(list.length ? "invitesSub" : "invitesDone")

    function along(m) { return (Math.max(480, Math.min(1200, m)) - 480) / 720 }
    component Fact: Row {
        property alias icon: factIcon.name
        property alias text: factWord.text
        visible: text !== ""
        spacing: 6
        Icon { id: factIcon; anchors.verticalCenter: parent.verticalCenter; size: 16; color: page.c.muted }
        Txt { id: factWord; width: Math.min(implicitWidth, 380); elide: Text.ElideRight; wrapMode: Text.NoWrap }
    }

    Nothing { visible: page.list.length === 0; title: W.t("nothingWaits"); text: W.t("nothingWaitsSub") }
    Repeater {
        model: page.list
        Card {
            id: invite
            required property var modelData
            readonly property var inv: modelData
            readonly property bool taken: inv.hits.length > 0
            spacing: 12
            AbstractButton {
                id: name
                width: parent.width
                hoverEnabled: true
                Accessible.name: invite.inv.title || plume.t.untitled
                onClicked: page.opened(invite.inv)
                HoverHandler { cursorShape: Qt.PointingHandCursor }
                background: Rectangle { x: -6; width: parent.width + 12; radius: 6; color: "transparent"; border.width: name.visualFocus ? 2 : 0; border.color: page.c.saffron }
                contentItem: Txt { text: invite.inv.title || plume.t.untitled; font.pixelSize: 20; font.weight: Font.ExtraBold; font.letterSpacing: -0.3; font.underline: name.hovered }
            }
            Flow {
                width: parent.width
                spacing: 14
                Fact { icon: "calendar"; text: D.capitalize(W.dl(invite.inv.day)) + ", " + (invite.inv.allDay ? W.t("allDay").toLowerCase() : invite.inv.startTs ? W.span(W.at(invite.inv.startTs).min, W.at(invite.inv.endTs).min) : "") }
                Fact { icon: "user"; text: invite.inv.organizer || "" }
                Fact { icon: "location"; text: invite.inv.location || "" }
                Fact { icon: "video"; text: invite.inv.meet ? "Meet" : "" }
                Fact { icon: "people"; text: invite.inv.guests > 1 ? W.n("peopleN", invite.inv.guests) : "" }
            }
            Txt { visible: text !== ""; width: parent.width; maximumLineCount: 3; elide: Text.ElideRight; color: page.c.muted
                  text: String(invite.inv.notes || "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim().slice(0, 280) }
            Rectangle {
                width: parent.width
                height: ctx.implicitHeight + 24
                radius: 10; color: page.c.bg
                Column {
                    id: ctx
                    x: 14; y: 12; width: parent.width - 28
                    spacing: 6
                    Item {
                        id: strip
                        visible: invite.inv.span.length > 0
                        width: parent.width; height: 34
                        Rectangle { anchors.fill: parent; radius: 6; color: page.c.card; border.width: 1; border.color: page.c.line }
                        Repeater {
                            model: invite.inv.strip.filter(s => s.to > 480 && s.from < 1200)
                            Rectangle {
                                id: other
                                required property var modelData
                                readonly property color tone: Colors.display(modelData.color, theme.dark)
                                x: page.along(modelData.from) * strip.width; width: Math.max(3, (page.along(modelData.to) - page.along(modelData.from)) * strip.width - 1); y: 3; height: 28
                                radius: 5; color: Colors.over(tone, theme.dark ? 0.34 : 0.2, page.c.card)
                                Txt { x: 6; width: parent.width - 8; visible: parent.width > 44; anchors.verticalCenter: parent.verticalCenter; wrapMode: Text.NoWrap; elide: Text.ElideRight; text: other.modelData.title; font.pixelSize: 12; font.weight: Font.DemiBold; color: Colors.over(other.tone, 0.75, page.c.text) }
                            }
                        }
                        Rectangle {
                            x: Math.min(0.97, page.along(invite.inv.span[0] || 0)) * strip.width; width: Math.max(0.03, page.along(invite.inv.span[1] || 0) - page.along(invite.inv.span[0] || 0)) * strip.width
                            height: parent.height; radius: 6
                            color: Qt.alpha(invite.taken ? page.c.danger : page.c.saffron, 0.18)
                            border.width: 2; border.color: invite.taken ? page.c.danger : page.c.saffron
                        }
                    }
                    Item {
                        visible: strip.visible
                        width: parent.width; height: 14
                        Repeater { model: 4; Text { required property int index; textFormat: Text.PlainText; x: index === 3 ? parent.width - width : parent.width * index / 3; text: 8 + index * 4 + ":00"; font.family: "JetBrains Mono"; font.pixelSize: 11; color: page.c.muted } }
                    }
                    Txt {
                        width: parent.width; font.weight: Font.DemiBold
                        color: invite.taken ? page.c.danger : page.c.okInk
                        text: invite.taken ? W.t("duringT", { t: W.list(invite.inv.hits) }) : invite.inv.bands.length ? W.t("sameDayT", { t: W.list(invite.inv.bands) }) : W.t("youAreFree")
                    }
                }
            }
            Flow {
                width: parent.width
                spacing: 8
                OButton { kind: "primary"; height_: 36; text: W.t("accept"); onClicked: page.answered(invite.inv, "ACCEPTED") }
                OButton { height_: 36; text: W.t("maybe"); onClicked: page.answered(invite.inv, "TENTATIVE") }
                OButton { height_: 36; text: W.t("refuse"); onClicked: page.answered(invite.inv, "DECLINED") }
                OButton { visible: invite.inv.rather >= 0; height_: 36; iconName: "clock"; text: W.t("rather", { t: W.hm(invite.inv.rather) }); onClicked: page.replyWanted(invite.inv, "DECLINED") }
                OButton { kind: "quiet"; height_: 36; iconName: "chat"; text: W.t("addWord"); onClicked: page.replyWanted(invite.inv, "") }
            }
        }
    }
    Txt { visible: page.late.length > 0; topPadding: 10; text: W.t("youWait"); font.pixelSize: 17; font.weight: Font.ExtraBold; Accessible.role: Accessible.Heading }
    Card {
        visible: page.late.length > 0
        pad: 0
        Repeater {
            model: page.late
            SetRow {
                id: wait
                required property var modelData
                required property int index
                x: 16; width: parent.width - 32
                ruled: index > 0
                label: modelData.title || plume.t.untitled
                sub: W.whenOf(modelData) + ". " + (modelData.yes ? W.n("saidYesN", modelData.yes) + ", " : "") + W.t("waitFor", { n: W.list(modelData.late.slice(0, 3).map(g => g.name)) })
                TapHandler { onTapped: page.opened(wait.modelData) }
                OButton {
                    iconName: "mail"; height_: 32; text: W.t("nudge")
                    onClicked: { const k = wait.modelData, name = k.title || plume.t.untitled; plume.compose(W.mailto(k.late.map(g => g.email), name, W.t("nudgeText", { t: name, w: W.whenOf(k) }))) }
                }
            }
        }
    }
    OButton {
        visible: page.given.length > 0
        kind: "quiet"; iconName: page.past ? "chevronDown" : "chevronRight"; iconSize: 14
        text: plume.t.inv_history + " (" + page.given.length + ")"
        onClicked: page.past = !page.past
    }
    Card {
        visible: page.past && page.given.length > 0
        pad: 0
        Repeater {
            model: page.past ? page.given.slice(0, 60) : []
            SetRow {
                id: done
                required property var modelData
                required property int index
                x: 16; width: parent.width - 32
                ruled: index > 0
                label: modelData.title || plume.t.untitled
                sub: W.dayName(String(modelData.start).slice(0, 10)) + (modelData.allDay ? "" : ", " + W.hm(D.minutes(new Date(modelData.start)))) + (modelData.organizer ? ", " + modelData.organizer : "")
                TapHandler { onTapped: page.opened(done.modelData) }
                Segments {
                    options: [["ACCEPTED", W.t("accept")], ["TENTATIVE", W.t("maybe")], ["DECLINED", W.t("refuse")]]
                    value: done.modelData.status
                    onPicked: status => { if (status !== done.modelData.status) page.answered(done.modelData, status) }
                }
            }
        }
    }
}
