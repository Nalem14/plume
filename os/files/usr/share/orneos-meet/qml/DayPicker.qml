// A month to pick a day in: `value` "YYYY-MM-DD"; `latest`/`earliest` (same form, or "") bound it. In a dialog, always shown.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ColumnLayout {
    id: picker
    readonly property var c: theme.c
    property string value: ""
    property string latest: ""
    property string earliest: ""
    property date shown: new Date()
    signal picked(string iso)
    spacing: 6
    function iso(d) { return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0") }
    function reset(day) { value = day; shown = day ? new Date(day + "T12:00") : new Date() }
    function months(n) { shown = new Date(shown.getFullYear(), shown.getMonth() + n, 1, 12) }

    RowLayout {
        Layout.fillWidth: true
        OButton { kind: "quiet"; height_: 30; iconName: "chevronLeft"; tip: app.t.tg_prev; onClicked: picker.months(-1) }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            text: app.t.tg_months.split(",")[picker.shown.getMonth()] + " " + picker.shown.getFullYear()
            font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold; font.capitalization: Font.Capitalize
            color: picker.c.text
        }
        OButton { kind: "quiet"; height_: 30; iconName: "chevronRight"; tip: app.t.tg_next; onClicked: picker.months(1) }
    }
    DayOfWeekRow {
        Layout.fillWidth: true
        locale: Qt.locale(app.lang)
        delegate: Text {
            required property string shortName
            textFormat: Text.PlainText
            text: shortName.slice(0, 2)
            horizontalAlignment: Text.AlignHCenter
            font.pixelSize: 11; font.capitalization: Font.AllUppercase; color: picker.c.muted
        }
    }
    MonthGrid {
        Layout.fillWidth: true
        month: picker.shown.getMonth()
        year: picker.shown.getFullYear()
        locale: Qt.locale(app.lang)
        spacing: 2
        delegate: AbstractButton {
            id: cell
            required property var model
            readonly property string iso: model.year + "-" + String(model.month + 1).padStart(2, "0") + "-" + String(model.day).padStart(2, "0")
            readonly property bool on: iso === picker.value
            enabled: (!picker.latest || iso <= picker.latest) && (!picker.earliest || iso >= picker.earliest)
            implicitHeight: 32
            hoverEnabled: true
            opacity: !enabled ? 0.3 : model.month === picker.shown.getMonth() ? 1 : 0.5
            Accessible.name: iso
            onClicked: { picker.value = iso; picker.picked(iso) }
            background: Rectangle { radius: 8; color: cell.on ? picker.c.famCommunicate : cell.hovered || cell.visualFocus ? picker.c.hover : "transparent"
                                    border.width: cell.model.today && !cell.on ? 1 : 0; border.color: picker.c.famCommunicate }
            contentItem: Text { textFormat: Text.PlainText; text: cell.model.day; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                                font.pixelSize: 13; font.weight: cell.on ? Font.DemiBold : Font.Normal; color: cell.on ? "white" : picker.c.text }
        }
    }
}
