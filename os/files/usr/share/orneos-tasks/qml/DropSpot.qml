// A place that takes tasks (and mails, notes, files dragged from the other apps): target says what it does with them, as
// tasks.act("drop") reads it: « day:2026-12-24 », « list:<href> », « state:<status> », « star », « tag:<name> », « into:<key> »…
import QtQuick

DropArea {
    id: spot
    property string target
    property bool lit: containsDrag && target !== ""
    enabled: target !== ""
    onEntered: drag => { drag.accepted = win.takes(drag) }
    onDropped: drop => win.dropped(drop, target, null)
}
