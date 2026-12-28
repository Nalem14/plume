// The year at a glance: the darker a day, the busier it is; a trip or a holiday is underlined in its colour.
import QtQuick
import QtQuick.Controls
import "../components"
import "../components/colors.js" as Colors
import "../components/dates.js" as D
import "words.js" as W

Rectangle {
    id: yearView
    readonly property var c: theme.c
    property int year: 2026
    property bool shown: false
    signal dayWanted(string day)
    signal monthWanted(string day)
    readonly property var data_: { agenda.web.rev; return shown ? agenda.web.year(year) : ({ months: [], marks: [] }) }
    readonly property int columns: Math.max(1, Math.min(4, Math.floor((width - 40) / 240)))
    readonly property int firstDay: agenda.web.prefs.first
    readonly property string today: D.iso(new Date())
    color: c.bg
    function shade(b) { return Colors.over(Colors.tint(c.action, 1), Math.min(1, b) * 0.62, c.card) }

    Flickable {
        id: scroll
        anchors.fill: parent
        contentHeight: body.implicitHeight + 40
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        Column {
            id: body
            x: 22; y: 18
            width: scroll.width - 44
            spacing: 20
            Grid {
                id: months
                width: parent.width
                columns: yearView.columns
                columnSpacing: 24; rowSpacing: 22
                Repeater {
                    model: yearView.data_.months
                    Column {
                        id: box
                        required property var modelData
                        readonly property int offset: (W.date(modelData.first).getDay() - yearView.firstDay + 7) % 7
                        width: (months.width - (yearView.columns - 1) * 24) / yearView.columns
                        spacing: 7
                        AbstractButton {
                            id: name
                            height: 26; width: label.implicitWidth + 12; x: -6
                            hoverEnabled: true
                            Accessible.name: label.text
                            onClicked: yearView.monthWanted(box.modelData.first)
                            background: Rectangle { radius: 6; color: name.hovered ? yearView.c.hover : "transparent"; border.width: name.visualFocus ? 2 : 0; border.color: yearView.c.saffron }
                            contentItem: Text { id: label; textFormat: Text.PlainText; leftPadding: 6; verticalAlignment: Text.AlignVCenter; text: W.month(box.modelData.first); font.family: "Schibsted Grotesk"; font.pixelSize: 16; font.weight: Font.Bold; color: yearView.c.text }
                        }
                        // drawn in one piece: 365 days are 365 rectangles too many
                        Item {
                            id: days
                            readonly property real cell: (width - 12) / 7
                            readonly property real tall: Math.min(34, Math.max(26, cell * 0.84))
                            width: parent.width; height: 6 * (tall + 2)
                            property int over: -1
                            function at(x, y) { const i = Math.floor(y / (tall + 2)) * 7 + Math.floor(x / (cell + 2)) - box.offset; return i >= 0 && i < box.modelData.days.length ? i : -1 }
                            Canvas {
                                anchors.fill: parent
                                property var feed: [box.modelData, theme.dark, days.over, width]
                                onFeedChanged: requestPaint()
                                onPaint: {
                                    const g = getContext("2d"), c = yearView.c
                                    g.clearRect(0, 0, width, height)
                                    g.textAlign = "center"; g.textBaseline = "middle"
                                    box.modelData.days.forEach((d, i) => {
                                        const k = i + box.offset, x = (k % 7) * (days.cell + 2), y = Math.floor(k / 7) * (days.tall + 2), b = Math.min(1, d.load / 540), now = d.day === yearView.today
                                        g.fillStyle = now ? c.saffron : yearView.shade(b)
                                        g.beginPath(); g.roundedRect(x, y, days.cell, days.tall, 4, 4); g.fill()
                                        if (d.mark) { g.fillStyle = Colors.display(d.mark, theme.dark); g.fillRect(x + 2, y + days.tall - 3, days.cell - 4, 3) }
                                        if (i === days.over) { g.strokeStyle = c.action; g.lineWidth = 2; g.beginPath(); g.roundedRect(x + 1, y + 1, days.cell - 2, days.tall - 2, 4, 4); g.stroke() }
                                        g.fillStyle = now ? c.saffronText : b > 0.62 ? (theme.dark ? "#0A1424" : "#FFFFFF") : c.text
                                        g.font = (now ? "700 " : "500 ") + "12px \"JetBrains Mono\""
                                        g.fillText(String(i + 1), x + days.cell / 2, y + days.tall / 2)
                                    })
                                }
                            }
                            MouseArea {
                                id: mouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: days.over >= 0 ? Qt.PointingHandCursor : Qt.ArrowCursor
                                onPositionChanged: m => days.over = days.at(m.x, m.y)
                                onExited: days.over = -1
                                onClicked: m => { const i = days.at(m.x, m.y); if (i >= 0) yearView.dayWanted(box.modelData.days[i].day) }
                                ToolTip.visible: days.over >= 0
                                ToolTip.delay: 400
                                ToolTip.text: {
                                    const d = box.modelData.days[days.over]
                                    return !d ? "" : D.capitalize(W.dl(d.day)) + ", " + (d.load ? W.dur(d.load) + " " + W.t("taken") : W.t("freeLow")) + (d.title ? ", " + d.title : "")
                                }
                            }
                        }
                    }
                }
            }
            Flow {
                width: parent.width
                spacing: 7
                component Word: Text { textFormat: Text.PlainText; height: 16; verticalAlignment: Text.AlignVCenter; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: yearView.c.muted }
                Word { text: W.t("freeWord") }
                Repeater { model: [0, 0.3, 0.6, 1]; Rectangle { required property real modelData; width: 18; height: 14; y: 1; radius: 3; color: yearView.shade(modelData) } }
                Word { text: W.t("fullWord"); rightPadding: 14 }
                Repeater {
                    model: yearView.data_.marks
                    Row {
                        required property var modelData
                        spacing: 6
                        rightPadding: 10
                        Rectangle { width: 18; height: 14; y: 1; radius: 3; color: yearView.shade(0); Rectangle { y: 11; x: 1; width: 16; height: 3; color: Colors.display(parent.parent.modelData.color, theme.dark) } }
                        Word { text: parent.modelData.name }
                    }
                }
            }
        }
    }
}
