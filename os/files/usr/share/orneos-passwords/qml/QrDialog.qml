// The password as a QR code, to carry it to a phone without typing it.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    property var rows: []
    width: Math.min(380, parent ? parent.width - 48 : 380)
    function openFor(id) {
        const d = vault.detail(id)
        title = d.label || ""
        rows = vault.qr(id)
        open()
    }
    onClosed: rows = []
    QrCode { visible: dialog.rows.length > 0; Layout.alignment: Qt.AlignHCenter; rows: dialog.rows; size: 230 }
    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        text: dialog.rows.length ? app.t.qr_lead : app.t.qr_too_long
        wrapMode: Text.WordWrap
        lineHeight: 1.25
        font.family: "Schibsted Grotesk"; font.pixelSize: 14
        color: theme.c.muted
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "primary"; text: app.t.done; onClicked: dialog.close() }
    ]
}
