// « Me le rappeler… », « Choisir une date… »: a day in a month, and a time.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    signal chosen(real at)
    signal dayChosen(string iso)
    property bool dayOnly: false                   // « Expiration »: a day, no time
    readonly property var c: theme.c
    property string about
    property string iso
    property string today
    property int year: 2026
    property int month: 1
    property var weeks: []
    width: Math.min(380, parent ? parent.width - 48 : 380)
    property string named
    title: dayOnly ? named : app.t.remind

    // line: what desk.lineAt says of a line; the date it says is proposed, else tomorrow at 9
    function start(line) {
        const d = new Date(), said = line.at ? new Date(line.at * 1000) : null
        today = Qt.formatDate(d, "yyyy-MM-dd")
        d.setDate(d.getDate() + 1); d.setHours(9, 0, 0, 0)
        const at = said && said > new Date() ? said : d
        if (line.allDay) at.setHours(9, 0, 0, 0)
        about = line.title || ""
        iso = Qt.formatDate(at, "yyyy-MM-dd")
        time.text = Qt.formatTime(at, "HH:mm")
        year = at.getFullYear(); month = at.getMonth() + 1
        weeks = desk.month(year, month)
        open()
    }
    function startDay(day, label) {
        dayOnly = true; named = label; about = ""
        today = Qt.formatDate(new Date(Date.now() + 86400000), "yyyy-MM-dd")
        iso = day
        year = +day.slice(0, 4); month = +day.slice(5, 7)
        weeks = desk.month(year, month)
        open()
    }
    function shift(by) { let m = month + by; if (m < 1) { m = 12; year-- } if (m > 12) { m = 1; year++ } month = m; weeks = desk.month(year, month) }
    readonly property var clock: { const m = time.text.match(/^(\d{1,2}):(\d{2})$/); return m && +m[1] < 24 && +m[2] < 60 ? [+m[1], +m[2]] : null }
    readonly property real at: iso && clock ? desk.moment(iso, clock[0], clock[1]) : 0
    readonly property bool ready: dayOnly ? iso >= today : at * 1000 > Date.now()
    function save() { if (!ready) { time.forceActiveFocus(); return } if (dayOnly) dialog.dayChosen(iso); else dialog.chosen(at); close() }

    Text { textFormat: Text.PlainText; Layout.fillWidth: true; visible: text !== ""; text: dialog.about; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: dialog.c.muted }
    RowLayout {
        Layout.fillWidth: true
        spacing: 0
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; Layout.leftMargin: 6; text: desk.monthName(dialog.year, dialog.month); font.family: "Schibsted Grotesk"; font.pixelSize: 16; font.weight: Font.Bold; color: dialog.c.text }
        OButton { kind: "quiet"; implicitWidth: 32; height_: 32; iconName: "chevronLeft"; tip: app.t.month_before; enabled: Qt.formatDate(new Date(dialog.year, dialog.month - 1, 1), "yyyy-MM-dd") > dialog.today; onClicked: dialog.shift(-1) }
        OButton { kind: "quiet"; implicitWidth: 32; height_: 32; iconName: "chevronRight"; tip: app.t.month_after; onClicked: dialog.shift(1) }
    }
    Grid {
        id: grid
        Layout.fillWidth: true
        columns: 7
        readonly property real side: width / 7
        Repeater {
            model: app.t.weekdays.split(",")
            Text { required property string modelData; textFormat: Text.PlainText; width: grid.side; height: 24; text: modelData[0].toUpperCase(); horizontalAlignment: Text.AlignHCenter; font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.Medium; color: dialog.c.muted }
        }
        Repeater {
            model: dialog.weeks
            AbstractButton {
                id: day
                required property var modelData
                readonly property bool on: modelData.iso === dialog.iso
                width: grid.side; height: 36
                enabled: modelData.iso >= dialog.today
                hoverEnabled: true
                Accessible.name: desk.dayTitle(modelData.iso)
                onClicked: dialog.iso = modelData.iso
                onDoubleClicked: { dialog.iso = modelData.iso; dialog.save() }
                background: Rectangle {
                    anchors.fill: parent; anchors.margins: 1
                    radius: 8
                    color: day.on ? dialog.c.action : day.hovered ? dialog.c.hover : "transparent"
                    border.width: day.visualFocus ? 2 : day.modelData.today && !day.on ? 1.5 : 0
                    border.color: day.visualFocus ? dialog.c.saffron : dialog.c.action
                }
                contentItem: Text { textFormat: Text.PlainText; text: day.modelData.day; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: day.on ? Font.Bold : Font.Normal; color: day.on ? dialog.c.actionText : !day.enabled || day.modelData.other ? dialog.c.faint : dialog.c.text; opacity: day.enabled ? 1 : 0.55 }
            }
        }
    }
    RowLayout {
        visible: !dialog.dayOnly
        Layout.fillWidth: true
        spacing: 10
        Text { textFormat: Text.PlainText; Layout.leftMargin: 6; text: app.t.remind_time; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: dialog.c.text }
        TextField {
            id: time
            implicitWidth: 86; implicitHeight: 38
            inputMask: "99:99"
            horizontalAlignment: Text.AlignHCenter
            font.family: "Schibsted Grotesk"; font.pixelSize: 15
            color: dialog.c.text
            Accessible.name: app.t.remind_time
            background: Rectangle { radius: 6; color: dialog.c.field; border.width: 1; border.color: time.activeFocus ? dialog.c.action : dialog.c.line }
            onAccepted: dialog.save()
        }
        Item { Layout.fillWidth: true }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: app.t.cancel; onClicked: dialog.close() },
        OButton { kind: "primary"; iconName: dialog.dayOnly ? "calendar" : "bell"; text: app.t.apply; enabled: dialog.ready; onClicked: dialog.save() }
    ]
}
