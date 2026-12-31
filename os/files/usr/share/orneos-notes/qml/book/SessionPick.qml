// The next session: tomorrow at the same hour, another day, or none (at() = 0)
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

RowLayout {
    id: pick
    property bool must: false
    spacing: 8
    readonly property var days: { const out = must ? [] : [{ value: 0, text: books.t.noSession }]; for (let k = must ? 0 : 1; k <= 7; k++) { const d = new Date(); d.setDate(d.getDate() + k); const name = d.toLocaleDateString(Qt.locale(app.lang), "dddd"); out.push({ value: k + 1, text: k === 0 ? app.t.today : k === 1 ? books.t.tomorrow.charAt(0).toUpperCase() + books.t.tomorrow.slice(1) : name.charAt(0).toUpperCase() + name.slice(1) }) } return out }
    function reset() { const h = Math.max(7, Math.min(22, new Date().getHours())); day.currentIndex = must ? 1 : 0; time.text = String(h).padStart(2, "0") + ":00" }
    function at() {
        const k = days[day.currentIndex].value, m = /^\s*(\d{1,2})\s*[:h.]?\s*(\d{2})?/.exec(time.text)
        if (!k) return 0
        const d = new Date()
        d.setDate(d.getDate() + k - 1); d.setHours(m ? Math.min(23, Number(m[1])) : 9, m && m[2] ? Math.min(59, Number(m[2])) : 0, 0, 0)
        return Math.floor(d.getTime() / 1000)
    }
    OComboBox { id: day; Layout.fillWidth: true; model: pick.days; Accessible.name: books.t.nextSession }
    OTextField { id: time; Layout.preferredWidth: 86; enabled: pick.must || day.currentIndex > 0; Accessible.name: books.t.time; horizontalAlignment: Text.AlignHCenter; inputMethodHints: Qt.ImhTime }
}
