// A small number: typed, or ↑ ↓.
import QtQuick
import "components"

OTextField {
    id: f
    property int value: 1
    property int most: 999
    signal picked(int n)
    function put(n) { n = Math.max(1, Math.min(most, n || 1)); if (n !== value) { value = n; picked(n) } text = String(value) }
    implicitWidth: 68
    horizontalAlignment: TextInput.AlignHCenter
    font.family: "JetBrains Mono"
    maximumLength: 3
    validator: IntValidator { bottom: 0; top: 999 }
    text: String(value)
    onValueChanged: if (text !== String(value)) text = String(value)
    onTextEdited: if (text !== "") { const n = Math.max(1, Math.min(most, Number(text))); if (n !== value) { value = n; picked(n) } }
    onEditingFinished: put(Number(text))
    Keys.onUpPressed: put(value + 1)
    Keys.onDownPressed: put(value - 1)
}
