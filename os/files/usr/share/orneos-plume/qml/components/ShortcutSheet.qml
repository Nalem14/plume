// Every keyboard shortcut of a view, by subject (Ctrl+/): groups is [{ title, keys: [[« Ctrl+N », what it does], …] }],
// in two columns when there is the room. The keys are written as on the keyboard of the person (keys.js).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "keys.js" as KeyNames

ODialog {
    id: sheet
    property var groups: []
    readonly property bool wide: parent !== null && parent.width >= 860 && groups.length > 1
    width: Math.min(wide ? 820 : 520, parent ? parent.width - 48 : 520)

    // the groups shared between the columns, the same height as near as can be, in order
    readonly property var columns_: {
        if (!wide)
            return [groups]
        const size = groups.map(g => g.keys.length + 1.6)
        const half = size.reduce((a, b) => a + b, 0) / 2
        let sum = 0, cut = 1
        for (let i = 0; i < groups.length - 1; ++i) {
            sum += size[i]
            cut = i + 1
            if (sum + size[i + 1] / 2 > half) break
        }
        return [groups.slice(0, cut), groups.slice(cut)]
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 36
        Repeater {
            model: sheet.opened || sheet.visible ? sheet.columns_ : []
            ColumnLayout {
                id: column
                required property var modelData
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                Layout.alignment: Qt.AlignTop
                spacing: 4
                Repeater {
                    model: column.modelData
                    ColumnLayout {
                        id: group
                        required property var modelData
                        required property int index
                        Layout.fillWidth: true
                        Layout.topMargin: index ? 14 : 0
                        spacing: 3
                        Text {
                            textFormat: Text.PlainText
                            Layout.bottomMargin: 3
                            text: group.modelData.title
                            font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Medium
                            font.capitalization: Font.AllUppercase; font.letterSpacing: 0.8
                            color: sheet.c.muted
                            Accessible.role: Accessible.Heading
                        }
                        Repeater {
                            model: group.modelData.keys
                            RowLayout {
                                id: row
                                required property var modelData
                                readonly property var chords: String(modelData[0]).split(" · ").map(k => KeyNames.keys(k))
                                Layout.fillWidth: true
                                spacing: 6
                                Accessible.role: Accessible.StaticText
                                Accessible.name: modelData[1] + ", " + chords.join(", ")
                                Text {
                                    Layout.fillWidth: true
                                    Layout.rightMargin: 6
                                    textFormat: Text.PlainText
                                    text: row.modelData[1]
                                    wrapMode: Text.Wrap
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                                    color: sheet.c.text
                                    Accessible.ignored: true
                                }
                                Repeater {
                                    model: row.chords
                                    Rectangle {
                                        required property string modelData
                                        implicitWidth: Math.max(24, keyText.implicitWidth + 14); implicitHeight: 24; radius: 6
                                        color: sheet.c.field; border.width: 1; border.color: sheet.c.line
                                        Text {
                                            id: keyText
                                            anchors.centerIn: parent
                                            textFormat: Text.PlainText
                                            text: parent.modelData
                                            font.family: "JetBrains Mono"; font.pixelSize: 12
                                            color: sheet.c.text
                                            Accessible.ignored: true
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "primary"; text: app.t.close; onClicked: sheet.close() }
    ]
}
