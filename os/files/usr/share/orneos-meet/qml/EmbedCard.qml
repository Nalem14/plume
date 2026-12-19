// A card a webhook posted with its message (a Discord embed, app orneos MeetCards, meet.card): a band of its colour,
// the author, the title and its link, the text, the fields (« inline » ones side by side, three to a line), the
// thumbnail on the right, the big picture under, then the footer and the time. Its pictures come through the cloud.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: card
    readonly property var c: theme.c
    required property var embed
    required property var host              // the MessageRow: its colours for the text (paint), its links (openLink)
    property real maxWidth: 520
    readonly property bool hasThumb: !!embed.thumbnail && thumb.status !== Image.Error
    // narrow (a small window, a thread beside): a smaller thumbnail, fewer fields to a line
    readonly property bool narrow: width < 400
    readonly property int columns: Math.max(1, Math.min(3, Math.floor((width - 29) / 130)))
    // the widths of its texts, known when the card is made: wrapped there, a text has its height at once. Left to the
    // layouts, a long description had the height of unwrapped lines, then hundreds of pixels more once laid out; in
    // Meet's list that row was made and dropped again without end (Plume frozen, 19/12, a card of commits)
    readonly property real textWidth: Math.max(40, width - 29 - (thumb.visible ? (narrow ? 48 : 80) + 12 : 0))
    readonly property real fieldWidth: Math.max(40, (textWidth - 16 * (columns - 1)) / columns)
    implicitWidth: Math.min(maxWidth, 520)
    Layout.fillWidth: true
    Layout.maximumWidth: Math.min(maxWidth, 520)
    implicitHeight: body.implicitHeight + 24
    radius: 8
    color: c.card
    border.width: 1
    border.color: c.hairline

    Rectangle {
        width: 4; radius: 2
        anchors { left: parent.left; top: parent.top; bottom: parent.bottom; topMargin: 1; bottomMargin: 1; leftMargin: 1 }
        color: card.embed.color || card.c.accentLine
    }

    ColumnLayout {
        id: body
        anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: 17; rightMargin: 12; topMargin: 12 }
        spacing: 6

        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            ColumnLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignTop
                spacing: 6

                // the author: its picture and its name (a link when it has one)
                RowLayout {
                    visible: card.embed.author !== ""
                    spacing: 8
                    Image {
                        visible: !!card.embed.authorIcon && status === Image.Ready
                        Layout.preferredWidth: 20; Layout.preferredHeight: 20
                        source: pictures.url(card.embed.authorIcon, 40, pictures.rev); sourceSize: Qt.size(40, 40)
                        asynchronous: true; fillMode: Image.PreserveAspectCrop
                    }
                    Text {
                        Layout.fillWidth: true
                        textFormat: Text.PlainText
                        text: card.embed.author
                        font.pixelSize: 13; font.weight: Font.DemiBold
                        color: card.c.text
                        elide: Text.ElideRight
                        MouseArea { anchors.fill: parent; enabled: card.embed.authorUrl !== ""; cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                                    onClicked: app.openUrl(card.embed.authorUrl) }
                    }
                }

                // the title: blue and underlined on hover when it opens a page
                Text {
                    id: title
                    visible: text !== ""
                    width: card.textWidth
                    Layout.fillWidth: true
                    textFormat: Text.PlainText
                    text: card.embed.title
                    wrapMode: Text.Wrap
                    font.pixelSize: 15; font.weight: Font.Bold
                    font.underline: titleHover.hovered && card.embed.url !== ""
                    color: card.embed.url !== "" ? card.c.action : card.c.text
                    HoverHandler { id: titleHover; cursorShape: card.embed.url !== "" ? Qt.PointingHandCursor : Qt.ArrowCursor }
                    TapHandler { enabled: card.embed.url !== ""; onTapped: app.openUrl(card.embed.url) }
                }

                TextEdit {
                    visible: card.embed.html !== ""
                    width: card.textWidth
                    Layout.fillWidth: true
                    text: card.host.paint(card.embed.html)
                    textFormat: TextEdit.RichText
                    readOnly: true; selectByMouse: true
                    wrapMode: TextEdit.Wrap
                    font.pixelSize: 14
                    color: card.c.body
                    selectionColor: card.c.tint; selectedTextColor: card.c.text
                    onLinkActivated: link => card.host.openLink(link)
                    HoverHandler { cursorShape: parent.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor }
                }

                // the fields: « inline » ones side by side (three to a line), the others alone on theirs
                GridLayout {
                    visible: card.embed.fields.length > 0
                    Layout.fillWidth: true
                    Layout.topMargin: 2
                    columns: card.columns
                    columnSpacing: 16; rowSpacing: 8
                    Repeater {
                        model: card.embed.fields
                        ColumnLayout {
                            required property var modelData
                            required property int index
                            Layout.columnSpan: modelData.inline ? 1 : card.columns
                            Layout.fillWidth: true
                            Layout.preferredWidth: modelData.inline ? 1 : card.columns   // the columns share the width
                            Layout.alignment: Qt.AlignTop
                            spacing: 2
                            Text {
                                visible: text !== ""
                                width: parent.modelData.inline ? card.fieldWidth : card.textWidth
                                Layout.fillWidth: true
                                textFormat: Text.PlainText
                                text: parent.modelData.name
                                wrapMode: Text.Wrap
                                font.pixelSize: 13; font.weight: Font.Bold
                                color: card.c.text
                            }
                            TextEdit {
                                visible: parent.modelData.html !== ""
                                width: parent.modelData.inline ? card.fieldWidth : card.textWidth
                                Layout.fillWidth: true
                                text: card.host.paint(parent.modelData.html)
                                textFormat: TextEdit.RichText
                                readOnly: true; selectByMouse: true
                                wrapMode: TextEdit.Wrap
                                font.pixelSize: 14
                                color: card.c.body
                                selectionColor: card.c.tint; selectedTextColor: card.c.text
                                onLinkActivated: link => card.host.openLink(link)
                            }
                        }
                    }
                }
            }

            Image {
                id: thumb
                visible: card.hasThumb && status === Image.Ready
                Layout.alignment: Qt.AlignTop
                Layout.preferredWidth: card.narrow ? 48 : 80; Layout.preferredHeight: card.narrow ? 48 : 80
                source: pictures.url(card.embed.thumbnail, 160, pictures.rev); sourceSize: Qt.size(160, 160)
                asynchronous: true; fillMode: Image.PreserveAspectFit
            }
        }

        // the big picture
        Image {
            id: picture
            visible: !!card.embed.image && status === Image.Ready
            Layout.fillWidth: true
            Layout.topMargin: 4
            Layout.preferredHeight: status === Image.Ready && implicitWidth > 0 ? Math.min(300, width * implicitHeight / implicitWidth) : 0
            source: pictures.url(card.embed.image, 0, pictures.rev)
            asynchronous: true; fillMode: Image.PreserveAspectFit
            horizontalAlignment: Image.AlignLeft
        }

        // the footer and the time
        RowLayout {
            visible: card.embed.footer !== "" || card.embed.time > 0
            Layout.topMargin: 2
            spacing: 6
            Image {
                visible: !!card.embed.footerIcon && status === Image.Ready
                Layout.preferredWidth: 16; Layout.preferredHeight: 16
                source: pictures.url(card.embed.footerIcon, 32, pictures.rev); sourceSize: Qt.size(32, 32)
                asynchronous: true; fillMode: Image.PreserveAspectCrop
            }
            Text {
                Layout.fillWidth: true
                textFormat: Text.PlainText
                text: [card.embed.footer, card.embed.time > 0 ? (app.short(card.embed.time) === app.clock(card.embed.time) ? app.clock(card.embed.time)
                                                                                   : app.short(card.embed.time) + " " + app.clock(card.embed.time)) : ""]
                      .filter(s => s !== "").join("  ·  ")
                font.pixelSize: 12
                color: card.c.faint
                elide: Text.ElideRight
            }
        }
    }
}
