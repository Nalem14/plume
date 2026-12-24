// An hour typed as one says it: 14:30, 14h30, 9h, 930. Empty: none.
import QtQuick
import "components"

OTextField {
    id: f
    property string value                          // « 14:30 » or ""
    signal picked(string v)
    function read_(s) {
        const m = /^\s*(\d{1,2})\s*(?:[:hH.]\s*(\d{1,2})?|(\d{2}))?\s*(am|pm)?\s*$/i.exec(s)
        if (!m) return ""
        let h = Number(m[1]); const mm = Number(m[2] || m[3] || 0)
        if (/pm/i.test(m[4] || "") && h < 12) h += 12
        if (/am/i.test(m[4] || "") && h === 12) h = 0
        return h < 24 && mm < 60 ? ("0" + h).slice(-2) + ":" + ("0" + mm).slice(-2) : ""
    }
    function keep() { const v = read_(text); if (text.trim() !== "" && v === "") { text = value; return } if (v !== value) { value = v; picked(v) } text = value }
    implicitWidth: 84
    horizontalAlignment: TextInput.AlignHCenter
    font.family: "JetBrains Mono"
    placeholderText: "--:--"
    maximumLength: 8
    text: value
    onValueChanged: text = value
    onEditingFinished: keep()
    Keys.onUpPressed: { keep(); const p = (value || "08:45").split(":").map(Number), m = (p[0] * 60 + p[1] + 15) % 1440; value = ("0" + Math.floor(m / 60)).slice(-2) + ":" + ("0" + m % 60).slice(-2); picked(value) }
    Keys.onDownPressed: { keep(); const p = (value || "09:15").split(":").map(Number), m = (p[0] * 60 + p[1] + 1425) % 1440; value = ("0" + Math.floor(m / 60)).slice(-2) + ":" + ("0" + m % 60).slice(-2); picked(value) }
}
