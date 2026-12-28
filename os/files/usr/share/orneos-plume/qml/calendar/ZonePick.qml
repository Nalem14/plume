// A time zone: a few letters of a city, then a touch.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "words.js" as W

Popup {
    id: pick
    readonly property var c: theme.c
    property string value
    property bool none: false                // « Aucun » first
    signal picked(string zone)
    width: 300; height: 380; padding: 10
    margins: 8
    focus: true
    onOpened: { field.text = ""; field.forceActiveFocus() }
    background: Rectangle { radius: 12; color: pick.c.overlay; border.width: 1; border.color: pick.c.overlayLine }
    contentItem: ColumnLayout {
        spacing: 6
        OTextField { id: field; Layout.fillWidth: true; iconName: "search"; placeholderText: W.t("timeZone"); Accessible.name: placeholderText; onAccepted: if (list.count) { pick.picked(list.model[0].key); pick.close() } }
        ListView {
            id: list
            Layout.fillWidth: true; Layout.fillHeight: true
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            model: !pick.visible ? [] : (pick.none && !field.text.trim() ? [{ key: "", name: W.t("none"), region: "", gap: "" }] : []).concat(agenda.web.zones(field.text))
            delegate: AbstractButton {
                id: zone
                required property var modelData
                width: ListView.view.width; height: 34
                hoverEnabled: true
                Accessible.name: modelData.name + " " + modelData.gap
                onClicked: { pick.picked(modelData.key); pick.close() }
                background: Rectangle { radius: 6; color: zone.hovered || zone.visualFocus ? pick.c.hover : "transparent" }
                contentItem: RowLayout {
                    spacing: 8
                    Icon { Layout.leftMargin: 8; opacity: zone.modelData.key === pick.value ? 1 : 0; name: "check"; size: 14; color: pick.c.action }
                    Txt { Layout.fillWidth: true; wrapMode: Text.NoWrap; elide: Text.ElideRight; text: zone.modelData.name + (zone.modelData.region ? ", " + zone.modelData.region : "") }
                    Txt { Layout.rightMargin: 12; text: zone.modelData.gap; font.family: "JetBrains Mono"; font.pixelSize: 12; color: pick.c.muted }
                }
            }
        }
    }
}
