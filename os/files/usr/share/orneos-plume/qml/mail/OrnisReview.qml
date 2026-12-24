// What Ornis proposes to change in the message: − red, + green, each one kept or refused (✓ ✗), or all at once
// (nextcloud/apps/inbox/js/inbox-review.js). It covers the text, which does not move until the end; the message cannot
// leave meanwhile. propose(from, to, label) → false when nothing changes; settled(md) with what was kept, null: nothing.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Rectangle {
    id: review
    readonly property var c: theme.c
    readonly property var rules: OrnisMail.rules
    property var parts: []                // OrneosMailCore.diff: [{same} | {del, ins}]
    property bool some                    // one was kept at least
    property string label
    property string from
    readonly property bool open: parts.length > 0
    readonly property int count: rules.changes(parts)
    readonly property var changes: parts.map((p, i) => i).filter(i => parts[i].same === undefined)
    signal settled(var md)

    visible: open
    color: c.card

    function propose(before, after, what) {
        const d = rules.diff(before, rules.canon(after))
        if (!rules.changes(d)) return false
        from = before; label = what || ""; some = false
        flick.contentY = 0
        parts = d
        Qt.callLater(() => { if (open) all_.forceActiveFocus(Qt.TabFocusReason) })
        return true
    }
    function decide(i, yes) {
        const list = parts.slice(), at = changes.indexOf(i)
        some = some || yes
        list[i] = { same: yes ? list[i].ins : list[i].del }
        if (!rules.changes(list)) { finish(list); return }
        parts = list
        Qt.callLater(next, at)
    }
    function decideAll(yes) {
        some = some || yes
        finish(parts.map(p => p.same !== undefined ? p : { same: yes ? p.ins : p.del }))
    }
    function finish(list) {
        const md = some ? rules.settle(list, true) : null
        drop()
        settled(md)
    }
    function drop() { parts = [] }
    // Entrée sent the message elsewhere: here, it shows what is waiting
    function insist() {
        const first = buttons.itemAt(0)
        if (first) { first.take(); reveal(first) }
    }
    // one decided: the keyboard is on the next one
    function next(at) {
        const pair = buttons.itemAt(Math.min(at, buttons.count - 1))
        if (pair) { pair.take(); reveal(pair) }
    }
    function reveal(item) {
        if (item.y < flick.contentY + 8) flick.contentY = Math.max(0, item.y - 40)
        else if (item.y + 40 > flick.contentY + flick.height) flick.contentY = Math.min(Math.max(0, flick.contentHeight - flick.height), item.y - flick.height + 80)
    }

    readonly property string gap: "\u2063" + "\u00a0".repeat(15) + "\u2063"        // the room of ✓ ✗ in the text
    // the text with its changes, as rich text; one gap after each change
    readonly property string page: {
        let oldBold = false, newBold = false, first = true
        const put = (text, side, onNewLine) => {
            first = first || onNewLine
            let out = ""
            text.split("**").forEach((x, i) => {
                if (i) { if (side !== "ins") oldBold = !oldBold; if (side !== "del") newBold = !newBold }
                if (!x) return
                const bold = side === "del" ? oldBold : newBold
                let y = side === "del" ? x.replace(/\n+(- )?/g, " ¶ ") : x.replace(/(^|\n)- /g, (m, a, at) => a || at === 0 && first ? a + "•\u00a0\u00a0" : m)
                y = OrnisMail.esc(y).replace(/\u2060?⟦\d+⟧/g, '<span style="color:' + c.muted + '">[…]</span>').replace(/\n/g, "<br>").replace(/ {2}/g, " \u00a0")
                out += bold ? "<b>" + y + "</b>" : y
                first = false
            })
            return out
        }
        const nl = s => s.replace(/[^\n]/g, "").replace(/\n/g, "<br>")
        return '<div style="line-height:160%">' + parts.map(x => {
            if (x.same !== undefined) return put(x.same, "same", false)
            // « + » goes with the words, not with the empty line above them; when both start on a new line, that line is no change
            let ins = x.ins || "", del = x.del || ""
            const words = ins.trim() !== "", br = words ? /^\n*/.exec(ins)[0] : "", both = br !== "" && /^\n/.test(del), end = words ? /\n*$/.exec(ins)[0] : nl(ins) ? ins.replace(/[^\n]/g, "") : ""
            if (both) del = del.replace(/^\n+/, "")
            if (words && end && /\n$/.test(del)) del = del.replace(/\n+$/, "")
            ins = words ? ins.slice(br.length, ins.length - end.length) : ins && (end ? " ¶ " : ins)
            const red = del ? '<span style="background-color:' + c.dangerTint + ";color:" + c.danger + '">\u2212\u00a0<s>' + put(del.replace(/\s+$/, ""), "del", false) + "</s>\u00a0</span>" : ""
            const green = ins ? '<span style="background-color:' + c.okTint + ";color:" + c.okInk + '">+\u00a0' + put(ins.replace(/\s+$/, ""), "ins", br !== "") + "\u00a0</span>" : ""
            return (both ? nl(br) : "") + red + (both ? "" : nl(br)) + green + gap + " " + nl(end)
        }).join("") + "</div>"
    }
    onPageChanged: Qt.callLater(spots.look)

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: bar.implicitHeight + 16
            color: review.c.bg
            GridLayout {
                id: bar
                readonly property bool stacked: review.width < 560
                anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: 24; rightMargin: 16; topMargin: 8 }
                columns: stacked ? 2 : 4
                columnSpacing: 8; rowSpacing: 6
                Icon { name: "ornis"; size: 17; color: review.c.accent }
                Text {
                    objectName: "reviewCount"
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: OrnisMail.n("reviewCount", review.count) + (review.label ? "  ·  " + review.label : "")
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold
                    color: review.c.text
                    Accessible.role: Accessible.StaticText
                }
                Row {
                    Layout.columnSpan: bar.stacked ? 2 : 1
                    spacing: 8
                    OButton { height_: 30; iconName: "close"; iconSize: 12; text: OrnisMail.t("reviewNone"); onClicked: review.decideAll(false) }
                    OButton { id: all_; height_: 30; kind: "primary"; iconName: "check"; iconSize: 15; text: OrnisMail.t("reviewAll"); onClicked: review.decideAll(true) }
                }
            }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: review.c.hairline }
        Flickable {
            id: flick
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentHeight: text.height
            clip: true
            ScrollBar.vertical: ScrollBar {}
            TextEdit {
                id: text
                objectName: "reviewText"
                width: flick.width
                leftPadding: 24; rightPadding: 24; topPadding: 12; bottomPadding: 24
                readOnly: true
                textFormat: TextEdit.RichText
                wrapMode: TextEdit.Wrap
                text: review.page
                font.family: "Schibsted Grotesk"; font.pixelSize: 15
                color: review.c.text
                onWidthChanged: Qt.callLater(spots.look)
                Accessible.name: OrnisMail.t("reviewTitle")
            }
            Repeater {
                id: buttons
                model: review.changes
                Rectangle {
                    id: pair
                    required property int modelData
                    required property int index
                    readonly property var part: review.parts[modelData] || ({})
                    readonly property var spot: spots.at[index] || null
                    function take() { yes.forceActiveFocus(Qt.TabFocusReason) }
                    visible: !!spot
                    x: spot ? spot.x + 4 : 0; y: spot ? spot.y + (spot.height - height) / 2 : 0
                    width: 54; height: 24
                    radius: 6
                    color: review.c.card
                    border.width: 1; border.color: review.c.line
                    readonly property string what: [part.del ? OrnisMail.t("reviewRemoved", { s: review.rules.plain(part.del).trim() || "¶" }) : "",
                                                    part.ins ? OrnisMail.t("reviewAdded", { s: review.rules.plain(part.ins).trim() || "¶" }) : ""].filter(x => x).join(", ")
                    component Mark: AbstractButton {
                        id: mark
                        property string glyph
                        property color ink
                        property string says
                        width: 26; height: 22; y: 1
                        hoverEnabled: true
                        focusPolicy: Qt.StrongFocus
                        Accessible.name: says + " : " + pair.what
                        ToolTip.text: says; ToolTip.delay: 500; ToolTip.visible: hovered
                        onActiveFocusChanged: if (activeFocus) review.reveal(pair)
                        Keys.onReturnPressed: clicked()
                        Keys.onEnterPressed: clicked()
                        background: Rectangle { radius: 5; color: mark.hovered ? review.c.hover : "transparent"; border.width: mark.visualFocus ? 2 : 0; border.color: review.c.saffron }
                        contentItem: Item { Icon { anchors.centerIn: parent; name: mark.glyph; size: mark.glyph === "close" ? 10 : 14; color: mark.ink } }
                    }
                    Mark { id: yes; x: 1; glyph: "check"; ink: review.c.okInk; says: OrnisMail.t("reviewYes"); onClicked: review.decide(pair.modelData, true) }
                    Mark { x: 27; glyph: "close"; ink: review.c.danger; says: OrnisMail.t("reviewNo"); onClicked: review.decide(pair.modelData, false) }
                }
            }
        }
    }
    // where the gaps are in the text laid out: the place of each pair of buttons
    QtObject {
        id: spots
        property var at: []
        function look() {
            const all = text.getText(0, text.length), out = []
            for (let i = all.indexOf("\u2063"); i >= 0; i = all.indexOf("\u2063", all.indexOf("\u2063", i + 1) + 1)) {
                const r = text.positionToRectangle(i + 1)
                out.push({ x: r.x, y: r.y, height: r.height })
            }
            at = out
        }
    }
}
