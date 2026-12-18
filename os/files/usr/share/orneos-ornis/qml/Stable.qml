// A list (or any value) that changes only when what it holds changes. A model bound to a property of Python is a new
// array each time its object says « changed », and a ListView or a Repeater over it made all its rows again: the list
// of projects and their sessions at each word of an answer, the bots every 300 ms while one works (18/12). Bound to
// `value`, the rows stay as they are until something in them really changed.
import QtQml

QtObject {
    property var source
    property var value
    property string json: "\u0000"
    function take() {
        const j = JSON.stringify(source === undefined ? null : source)
        if (j !== json) { json = j; value = source }
    }
    onSourceChanged: take()
    Component.onCompleted: take()
}
