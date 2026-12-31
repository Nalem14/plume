// A sentence that names scenes: each one opens where it is said
import QtQuick

Flow {
    id: linked
    property var parts: []                           // [{text} or {source}]
    property real size: 14
    property bool muted: true
    readonly property bool plain: !parts.some(x => x.source)
    visible: parts.length > 0
    spacing: 4
    Say { visible: linked.plain; width: linked.width; text: visible ? linked.parts.map(x => x.text).join("") : ""; size: linked.size; muted: linked.muted; wrapMode: Text.Wrap; lineHeight: 1.2 }
    Repeater {
        // word by word, so that a line breaks around the links as in a sentence
        model: linked.plain ? [] : [].concat(...linked.parts.map(x => x.source ? [x] : x.text.split(/\s+/).filter(w => w).map(w => ({ text: w }))))
        Item {
            id: bit
            required property var modelData
            implicitWidth: modelData.source ? to.implicitWidth : word.implicitWidth; implicitHeight: modelData.source ? 22 : word.implicitHeight
            Say { id: word; visible: !bit.modelData.source; text: bit.modelData.text || ""; size: linked.size; muted: linked.muted }
            Source { id: to; visible: !!bit.modelData.source; of: bit.modelData.source || null; height: 21; y: -1 }
        }
    }
}
