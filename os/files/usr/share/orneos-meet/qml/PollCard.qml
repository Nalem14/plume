// A poll in the chat: its question, its options to tick (one, some or as many as wanted), then the results once voted
// or closed (hidden until the end when its author chose so: ours stays ticked). « Changer mon vote » as on the web.
// Read from the cloud when the row shows (meet.loadPoll), refreshed after each vote.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ColumnLayout {
    id: card
    readonly property var c: theme.c
    property string pollId
    property string question
    property bool mine: false
    property var poll: ({})
    property var chosen: []
    property bool changing: false        // « Changer mon vote »: the options to tick again
    readonly property bool voted: (poll.votedSelf || []).length > 0
    readonly property bool closed: poll.status === 1
    readonly property bool single: poll.maxVotes === 1
    readonly property int most: poll.maxVotes > 1 ? poll.maxVotes : 0       // at most so many (0: no limit)
    readonly property bool secret: poll.resultMode === 1 && !closed         // the counts come once it is closed
    readonly property bool picking: poll.status !== undefined && !closed && (!voted || changing) && meet.room.canPost !== false
    readonly property bool showResults: closed || (voted && !changing)
    readonly property var names: {                                          // who voted what (a public poll)
        const by = {}
        for (const v of poll.details || []) (by[v.optionId] = by[v.optionId] || []).push(v.actorDisplayName || app.t.guest)
        return by
    }
    function change() { chosen = (poll.votedSelf || []).slice(); changing = true }
    readonly property color ink: mine ? c.actionText : c.text
    spacing: 6

    // known already (the row was shown before): there at once, at its size
    Component.onCompleted: if (pollId) { poll = meet.poll(pollId); meet.loadPoll(pollId) }
    Connections {
        target: meet
        // someone else's vote: what is being ticked here stays
        function onPollChanged(id) {
            if (id !== card.pollId) return
            const was = JSON.stringify(card.poll.votedSelf || [])
            card.poll = meet.poll(id)
            if (JSON.stringify(card.poll.votedSelf || []) !== was || card.closed) { card.chosen = []; card.changing = false }
        }
    }

    RowLayout {
        spacing: 6
        Icon { name: "list"; size: 15; color: card.ink }
        Text { textFormat: Text.PlainText; text: app.t.poll; font.pixelSize: 12; font.weight: Font.DemiBold; color: card.ink; opacity: 0.8 }
    }
    Text {
        Layout.fillWidth: true
        textFormat: Text.PlainText
        text: card.poll.question || card.question
        wrapMode: Text.Wrap
        font.pixelSize: 15; font.weight: Font.DemiBold
        color: card.ink
    }
    Repeater {
        model: card.poll.options || []
        AbstractButton {
            id: option
            required property string modelData
            required property int index
            readonly property int votes: (card.poll.votes || {})["option-" + index] || 0
            readonly property int total: card.poll.numVoters || 0
            readonly property bool picked: (card.picking ? card.chosen : card.poll.votedSelf || []).indexOf(index) >= 0
            readonly property var who: card.names[index] || []
            Layout.fillWidth: true
            Layout.minimumWidth: 240
            implicitHeight: Math.max(36, label.implicitHeight + 16)
            hoverEnabled: true
            Accessible.role: card.single ? Accessible.RadioButton : Accessible.CheckBox
            Accessible.checked: picked
            Accessible.name: modelData
            ToolTip.visible: hovered && who.length > 0 && card.showResults
            ToolTip.delay: 400
            ToolTip.text: who.length > 12 ? who.slice(0, 12).join(", ") + " " + app.t.and_more.replace("%1", who.length - 12) : who.join(", ")
            onClicked: {
                if (!card.picking || card.poll.voting) return
                if (!card.single) {
                    const list = card.chosen.slice()
                    const at = list.indexOf(index)
                    if (at >= 0) list.splice(at, 1); else if (!card.most || list.length < card.most) list.push(index)
                    card.chosen = list
                } else {
                    meet.vote(card.pollId, [index])
                }
            }
            background: Rectangle {
                radius: 8
                color: card.mine ? Qt.alpha("white", 0.12) : card.c.bg
                border.width: option.picked ? 2 : 1
                border.color: option.picked ? (card.mine ? "white" : card.c.action) : (card.mine ? Qt.alpha("white", 0.3) : card.c.line)
                Rectangle {
                    visible: card.showResults && !card.secret && option.total > 0
                    width: parent.width * option.votes / Math.max(1, option.total); height: parent.height
                    radius: 8
                    color: card.mine ? Qt.alpha("white", 0.2) : card.c.tint
                }
            }
            contentItem: RowLayout {
                Icon { visible: option.picked; Layout.leftMargin: 10; name: "check"; size: 14; color: card.ink }
                Text { textFormat: Text.PlainText;
                    id: label
                    Layout.fillWidth: true; Layout.leftMargin: option.picked ? 0 : 10
                    text: option.modelData
                    wrapMode: Text.Wrap
                    font.pixelSize: 13
                    color: card.ink
                }
                Text {
                    textFormat: Text.PlainText
                    visible: card.showResults && !card.secret
                    Layout.rightMargin: 10
                    text: option.total ? Math.round(100 * option.votes / option.total) + " %" : "0 %"
                    font.family: "JetBrains Mono"; font.pixelSize: 12
                    color: card.ink
                }
            }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: card.closed ? app.t.poll_closed + " · " + app.plural("voters", card.poll.numVoters || 0)
                  : card.secret ? app.t.poll_later : app.plural("voters", card.poll.numVoters || 0)
            font.pixelSize: 12
            color: card.ink; opacity: 0.75
        }
        OButton {
            visible: card.picking && !card.single
            kind: card.mine ? "secondary" : "primary"
            text: app.t.vote
            enabled: card.chosen.length > 0 && !card.poll.voting
            onClicked: meet.vote(card.pollId, card.chosen)
        }
        OButton {
            visible: !card.closed && card.voted && !card.changing && !card.poll.voting && meet.room.canPost !== false
            kind: "quiet"
            text: app.t.poll_change
            onClicked: card.change()
        }
        OButton {
            visible: !card.closed && (card.poll.actorId === app.profile.user || meet.room.moderator) && card.poll.status !== undefined
            kind: "quiet"
            text: app.t.close_poll
            onClicked: meet.closePoll(card.pollId)
        }
    }
}
