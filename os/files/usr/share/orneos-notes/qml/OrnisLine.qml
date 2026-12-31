// Under what Ornis proposes: it keeps nothing, and what is left of its limit.
import QtQuick
import QtQuick.Layouts
import "components"

RowLayout {
    Component.onCompleted: ornis.loadQuota()
    spacing: 8
    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        text: app.t.ornis_privacy + (ornis.quota.percent !== undefined ? "  ·  " + app.t.ornis_quota_used.replace("%1", ornis.quota.percent) : "")
        wrapMode: Text.WordWrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 12
        color: theme.c.faint
    }
    BoostBadge { boost: ornis.quota.boost || null }
}
