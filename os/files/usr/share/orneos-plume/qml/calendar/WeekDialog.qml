// A typical week (« Semaine type »), before it goes in the week shown: its events day by day, with their times
// and calendar, those already there (the same title at the same time) and those that overlap another one marked.
// Its name changes here, it can be deleted here; « Appliquer » makes the events at once (Annuler / Ctrl+Z).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/dates.js" as D
import "../components/colors.js" as Colors

ODialog {
    id: dialog
    property date weekStart: new Date()
    property var week: null
    property var plan: []
    property bool skip: true
    readonly property int already: plan.filter(e => e.already).length
    readonly property int clashes: plan.filter(e => e.clash).length
    readonly property int count: plan.length - (skip ? already : 0)
    readonly property var loc: Qt.locale(plume.locale)
    signal applied(var week, bool skip)
    signal renamed(var week, string name)
    signal deleted(var week)
    width: Math.min(560, parent ? parent.width - 48 : 560)
    tint: theme.c.famOrganize
    title: plume.t.cal_week_apply_title

    function preview(w) {
        week = w
        nameField.text = w.name
        plan = agenda.weekPlan(w.id, D.iso(weekStart))
        skip = true
        open()
    }
    function apply() {
        if (count === 0)
            return
        keepName()
        close()
        applied(week, skip)
    }
    function keepName() {
        const name = nameField.text.trim()
        if (week && name && name !== week.name) {
            renamed(week, name)
            week = Object.assign({}, week, { name: name })
        }
    }
    onAboutToHide: keepName()

    OTextField {
        id: nameField
        objectName: "weekName"
        Layout.fillWidth: true
        Accessible.name: plume.t.cal_week_name
        placeholderText: plume.t.cal_week_name
        onAccepted: dialog.apply()
    }
    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        Layout.topMargin: 8
        wrapMode: Text.Wrap
        text: plume.t.cal_week_apply_to.replace("%1", D.capitalize(dialog.loc.toString(dialog.weekStart, "d MMMM")))
                                         .replace("%2", D.capitalize(dialog.loc.toString(D.addDays(dialog.weekStart, 6), "d MMMM yyyy")))
        font.family: "Schibsted Grotesk"; font.pixelSize: 13
        color: theme.c.muted
    }
    // the days, each with its events
    ColumnLayout {
        Layout.fillWidth: true
        Layout.topMargin: 10
        spacing: 8
        Repeater {
            model: 7
            ColumnLayout {
                id: dayBox
                required property int index
                readonly property date day: D.addDays(dialog.weekStart, index)
                readonly property var events: dialog.plan.filter(e => D.sameDay(new Date(e.allDay ? e.start + "T00:00" : e.start), day))
                visible: events.length > 0
                Layout.fillWidth: true
                spacing: 3
                Text {
                    textFormat: Text.PlainText
                    text: D.capitalize(dialog.loc.toString(dayBox.day, "dddd d MMMM"))
                    font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold; font.letterSpacing: 0.4
                    color: theme.c.muted
                }
                Repeater {
                    model: dayBox.events
                    Rectangle {
                        id: row
                        required property var modelData
                        readonly property bool off: dialog.skip && modelData.already
                        Layout.fillWidth: true
                        implicitHeight: 34
                        radius: 7
                        color: Colors.tint(Colors.display(modelData.color, theme.dark), theme.dark ? 0.20 : 0.10)
                        opacity: off ? 0.45 : 1
                        Rectangle { x: 0; width: 3; height: parent.height; radius: 1.5; color: Colors.display(row.modelData.color, theme.dark) }
                        RowLayout {
                            anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 10
                            spacing: 10
                            Text {
                                textFormat: Text.PlainText
                                Layout.preferredWidth: 96
                                text: row.modelData.allDay ? plume.t.all_day_short
                                                           : D.hm(new Date(row.modelData.start)) + " – " + D.hm(new Date(row.modelData.end))
                                font.family: "JetBrains Mono"; font.pixelSize: 12
                                color: theme.c.muted
                            }
                            Text {
                                textFormat: Text.PlainText
                                Layout.fillWidth: true
                                text: row.modelData.title
                                elide: Text.ElideRight
                                font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Medium
                                font.strikeout: row.off
                                color: theme.c.text
                            }
                            Text {
                                textFormat: Text.PlainText
                                visible: row.modelData.already || row.modelData.clash
                                text: row.modelData.already ? plume.t.cal_week_already : plume.t.cal_week_clash
                                font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                                color: row.modelData.already ? theme.c.muted : theme.c.saffron
                            }
                            Text {
                                textFormat: Text.PlainText
                                Layout.maximumWidth: 120
                                text: row.modelData.calendarName
                                elide: Text.ElideRight
                                font.family: "Schibsted Grotesk"; font.pixelSize: 12
                                color: theme.c.muted
                            }
                        }
                    }
                }
            }
        }
    }
    RowLayout {
        visible: dialog.already > 0
        Layout.fillWidth: true
        Layout.topMargin: 10
        spacing: 10
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: plume.t.cal_week_skip.replace("%1", dialog.already)
            font.family: "Schibsted Grotesk"; font.pixelSize: 13
            color: theme.c.text
        }
        OSwitch {
            checked: dialog.skip
            Accessible.name: plume.t.cal_week_skip.replace("%1", dialog.already)
            onToggled: dialog.skip = checked
        }
    }

    footer: [
        OButton {
            kind: "quiet"; danger: true; iconName: "trash"; tip: plume.t.cal_week_delete
            onClicked: { const w = dialog.week; dialog.close(); dialog.deleted(w) }
        },
        Item { Layout.fillWidth: true },
        OButton { text: plume.t.cancel; onClicked: dialog.close() },
        OButton {
            kind: "primary"
            objectName: "weekApply"
            enabled: dialog.count > 0
            text: dialog.count > 0 ? plume.t.cal_week_apply_n.replace("%1", dialog.count) : plume.t.cal_week_nothing
            onClicked: dialog.apply()
        }
    ]
}
