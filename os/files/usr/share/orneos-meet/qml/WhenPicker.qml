// A moment to come: the day (the next three weeks, in words) and the time (every quarter of an hour). `value` is
// a Unix timestamp; it starts at the next round hour (or `initial`).
import QtQuick
import QtQuick.Layouts
import "components"

RowLayout {
    id: picker
    property int initial: 0
    readonly property int value: {
        const d = day.currentValue === undefined ? 0 : day.currentValue
        const t = time.currentValue === undefined ? 0 : time.currentValue
        return Math.round(new Date(d).getTime() / 1000) + t * 60
    }
    spacing: 8

    // the days are counted from now, each time (the app stays open for days); a moment beyond them, or between two
    // quarters, joins the lists: it is never changed for another one
    function reset(at) {
        const when = new Date(at ? at * 1000 : Date.now() + 3600 * 1000)
        if (!at) when.setMinutes(0, 0, 0)
        const midnight = new Date(when.getFullYear(), when.getMonth(), when.getDate()).getTime()
        const minutes = when.getHours() * 60 + when.getMinutes()
        day.model = days(midnight)
        time.model = times(minutes)
        day.select(midnight)
        time.select(minutes)
    }
    function days(extra) {
        const out = [], now = new Date()
        const add = t => out.push({ text: app.day(Math.round(t / 1000) + 43200), value: t })
        for (let i = 0; i < 21; i++) add(new Date(now.getFullYear(), now.getMonth(), now.getDate() + i).getTime())
        if (extra && !out.some(d => d.value === extra)) { add(extra); out.sort((a, b) => a.value - b.value) }
        return out
    }
    function times(extra) {
        const all = []
        for (let m = 0; m < 24 * 60; m += 15) all.push(m)
        if (all.indexOf(extra) < 0) { all.push(extra); all.sort((a, b) => a - b) }
        const two = n => (n < 10 ? "0" : "") + n
        return all.map(m => ({ text: two(Math.floor(m / 60)) + ":" + two(m % 60), value: m }))
    }
    Component.onCompleted: reset(initial)

    OComboBox {
        id: day
        Layout.fillWidth: true
    }
    OComboBox {
        id: time
        Layout.preferredWidth: 110
    }
}
