// A page of the book written here: the dedication, the synopsis… It is kept a moment after it is typed.
import QtQuick
import QtQuick.Controls
import "../components"

TextArea {
    id: area
    property string which
    property int least: 60
    property bool quiet: false
    readonly property var length_: { text; return books.press.length(which, text) }
    function again() { if (activeFocus || later.running) return; const s = books.press.pageText(which); if (s !== text.trim()) { quiet = true; text = s; quiet = false } }
    function put() { later.stop(); books.press.setPage(which, text) }
    width: parent ? parent.width : 0
    height: Math.max(least, implicitHeight)
    readOnly: !!books.head.readonly
    wrapMode: TextEdit.Wrap; textFormat: TextEdit.PlainText; selectByMouse: true
    placeholderText: books.t.pgHere; placeholderTextColor: theme.c.muted
    Accessible.name: books.t["pg_" + which] || ""
    font.family: "Literata"; font.pixelSize: 17
    color: theme.c.text; selectionColor: theme.c.tint; selectedTextColor: theme.c.text
    leftPadding: 0; rightPadding: 0; topPadding: 4; bottomPadding: 4
    background: null
    Component.onCompleted: again()
    Component.onDestruction: if (later.running) put()
    onTextChanged: if (!quiet) later.restart()
    onActiveFocusChanged: if (!activeFocus && later.running) put()
    Timer { id: later; interval: 900; onTriggered: area.put() }
    Connections { target: books; function onFlush() { if (later.running) area.put() } function onChanged() { area.again() } }
}
