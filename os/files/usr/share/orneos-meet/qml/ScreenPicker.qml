// Which screen (or window) to share in a call, or to record in a capsule: always asked and confirmed, never the
// first one silently. Each screen is a card (its picture when the system gives one, its size, « Écran principal »);
// a click picks, « Partager » / « Enregistrer » (or a double click) confirms, Échap cancels.
// In a call, Chromium fills its lists a moment AFTER asking (Windows, macOS): the lists are read again until they
// come, never cancelled because they were still empty (« le partage d'écran ne fait rien », 02/12/2026). macOS
// lists nothing without « Enregistrement de l'écran » (Réglages Système): said, with the button to open them.
// On Wayland the portal of the desktop asks itself (one screen offered): nothing asked twice.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: picker
    property string mode: "call"         // "call": a Chromium request; "capsule": voice.recordScreen
    property var request: null
    property var screens: []
    property var windows: []
    property string tab: "screens"
    property var chosen: null
    property bool denied: false
    property int waited: 0
    readonly property bool searching: !denied && !screens.length && !windows.length && waited < 12
    readonly property var shown: tab === "windows" ? windows : screens

    title: mode === "capsule" ? app.t.screen_pick_capsule : app.t.screen_pick_call
    width: Math.min(720, parent ? parent.width - 48 : 720)

    function askCall(req) {
        mode = "call"; request = req; chosen = null; tab = "screens"; waited = 0
        denied = Qt.platform.os === "osx" && !voice.screenAccess()
        readCall()
        // Wayland: the portal shows its own choice; ours would ask twice
        if (Qt.platform.pluginName.indexOf("wayland") === 0 && screens.length === 1 && !windows.length) {
            const r = request; request = null; r.selectScreen(screens[0].index); return
        }
        open()
    }
    function askCapsule() {
        mode = "capsule"; request = null; chosen = null; tab = "screens"; waited = 12
        denied = Qt.platform.os === "osx" && !voice.screenAccess()
        screens = denied ? [] : voice.screens().map(s => ({
            kind: "screen", index: s.index, thumb: s.thumb, primary: s.primary,
            name: s.primary ? app.t.screen_main : (s.model || s.name || app.t.screen + " " + (s.index + 1)),
            detail: s.w + " × " + s.h }))
        windows = []
        if (screens.length) chosen = screens.find(s => s.primary) || screens[0]
        open()
    }
    function readCall() {
        const req = request
        if (!req) return
        const s = [], w = []
        for (let i = 0; i < req.screensModel.rowCount(); i++) {
            const idx = req.screensModel.index(i, 0)
            s.push({ kind: "screen", index: idx, thumb: "", primary: i === 0, detail: "",
                     name: req.screensModel.data(idx) || (app.t.screen + " " + (i + 1)) })
        }
        for (let i = 0; i < req.windowsModel.rowCount(); i++) {
            const idx = req.windowsModel.index(i, 0)
            const name = req.windowsModel.data(idx)
            if (name) w.push({ kind: "window", index: idx, thumb: "", primary: false, detail: "", name: name })
        }
        screens = s
        windows = w
        if (s.length) denied = false
        if (chosen) chosen = (chosen.kind === "window" ? w : s).find(x => x.name === chosen.name) || null
        if (!chosen && s.length === 1) chosen = s[0]
    }
    function confirm() {
        if (!chosen) return
        const pick = chosen
        if (mode === "capsule") {
            close()
            voice.recordScreen(pick.index)
            return
        }
        const req = request
        request = null
        close()
        if (pick.kind === "screen") req.selectScreen(pick.index); else req.selectWindow(pick.index)
    }
    onClosed: if (request) { request.cancel(); request = null }

    // the lists of Chromium come late, and change (a window opened): read again while open
    Timer {
        interval: 400; repeat: true
        running: picker.opened && picker.mode === "call"
        onTriggered: { picker.waited++; picker.readCall() }
    }

    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        text: picker.mode === "capsule" ? app.t.screen_pick_capsule_hint : app.t.screen_pick_hint
        wrapMode: Text.WordWrap
        font.pixelSize: 13; color: theme.c.muted
    }

    // Écrans | Fenêtres (a call only, when there are windows to offer)
    Row {
        Layout.topMargin: 12
        visible: picker.windows.length > 0
        spacing: 4
        Repeater {
            model: [["screens", app.t.screens_tab, "screen"], ["windows", app.t.windows_tab, "apps"]]
            delegate: OButton {
                required property var modelData
                kind: picker.tab === modelData[0] ? "secondary" : "quiet"
                iconName: modelData[2]
                text: modelData[1]
                pill: true
                onClicked: picker.tab = modelData[0]
            }
        }
    }

    // waiting, refused, nothing
    ColumnLayout {
        Layout.fillWidth: true
        Layout.topMargin: 16
        visible: !picker.shown.length
        spacing: 12
        BusyIndicator { Layout.alignment: Qt.AlignHCenter; running: picker.searching; visible: running }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: picker.searching ? app.t.screen_searching : picker.denied ? app.t.screen_denied : app.t.screen_none
            font.pixelSize: 14; color: picker.denied ? theme.c.text : theme.c.muted
        }
        OButton {
            Layout.alignment: Qt.AlignHCenter
            visible: picker.denied
            kind: "primary"; iconName: "settings"; text: app.t.open_settings
            onClicked: voice.openScreenSettings()
        }
    }

    // the screens as cards, the windows as a list
    GridLayout {
        Layout.fillWidth: true
        Layout.topMargin: 14
        visible: picker.tab === "screens" && picker.screens.length > 0
        columns: picker.screens.length > 1 ? 2 : 1
        columnSpacing: 12; rowSpacing: 12
        Repeater {
            model: picker.tab === "screens" ? picker.screens : []
            delegate: AbstractButton {
                id: card
                required property var modelData
                readonly property bool on: picker.chosen && picker.chosen.kind === "screen" && picker.chosen.name === modelData.name
                Layout.fillWidth: true
                Layout.maximumWidth: picker.screens.length > 1 ? Number.POSITIVE_INFINITY : 340
                Layout.alignment: Qt.AlignHCenter
                implicitHeight: 170
                hoverEnabled: true
                onClicked: picker.chosen = modelData
                onDoubleClicked: { picker.chosen = modelData; picker.confirm() }
                Accessible.name: modelData.name
                background: Rectangle {
                    radius: 12
                    color: card.on ? theme.c.tint : card.hovered ? theme.c.hover : theme.c.card
                    border.width: card.on ? 2 : 1
                    border.color: card.on ? theme.c.action : theme.c.line
                }
                contentItem: ColumnLayout {
                    spacing: 8
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.margins: 10; Layout.bottomMargin: 0
                        radius: 8
                        color: "#0F1A2E"
                        clip: true
                        Image {
                            anchors.fill: parent
                            source: card.modelData.thumb || ""
                            fillMode: Image.PreserveAspectCrop
                            visible: status === Image.Ready
                            asynchronous: true
                        }
                        Icon { anchors.centerIn: parent; visible: !card.modelData.thumb; name: "screen"; size: 40; color: Qt.alpha("white", 0.7) }
                        Rectangle {     // the chosen one: a check in the corner
                            visible: card.on
                            anchors { top: parent.top; right: parent.right; margins: 8 }
                            width: 24; height: 24; radius: 12; color: theme.c.action
                            Icon { anchors.centerIn: parent; name: "check"; size: 14; color: theme.c.actionText }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.leftMargin: 12; Layout.rightMargin: 12; Layout.bottomMargin: 10
                        Text {
                            Layout.fillWidth: true
                            textFormat: Text.PlainText
                            text: card.modelData.name
                            elide: Text.ElideRight
                            font.pixelSize: 14; font.weight: Font.DemiBold; color: theme.c.text
                        }
                        Text {
                            textFormat: Text.PlainText
                            visible: !!card.modelData.detail
                            text: card.modelData.detail || ""
                            font.pixelSize: 12; font.features: { "tnum": 1 }; color: theme.c.muted
                        }
                    }
                }
            }
        }
    }
    ListView {
        Layout.fillWidth: true
        Layout.topMargin: 10
        Layout.preferredHeight: Math.min(300, contentHeight)
        visible: picker.tab === "windows" && picker.windows.length > 0
        clip: true
        spacing: 2
        model: picker.tab === "windows" ? picker.windows : []
        delegate: AbstractButton {
            id: line
            required property var modelData
            readonly property bool on: picker.chosen && picker.chosen.kind === "window" && picker.chosen.name === modelData.name
            width: ListView.view.width
            implicitHeight: 40
            hoverEnabled: true
            onClicked: picker.chosen = modelData
            onDoubleClicked: { picker.chosen = modelData; picker.confirm() }
            background: Rectangle { radius: 8; color: line.on ? theme.c.tint : line.hovered ? theme.c.hover : "transparent"
                                    border.width: line.on ? 1 : 0; border.color: theme.c.action }
            contentItem: RowLayout {
                spacing: 10
                Icon { Layout.leftMargin: 10; name: "apps"; size: 16; color: theme.c.muted }
                Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: line.modelData.name; elide: Text.ElideRight
                       font.pixelSize: 14; color: theme.c.text }
                Icon { Layout.rightMargin: 10; visible: line.on; name: "check"; size: 16; color: theme.c.action }
            }
        }
    }

    footer: [
        OButton { text: app.t.cancel; onClicked: picker.close() },
        OButton {
            kind: "primary"
            iconName: picker.mode === "capsule" ? "video" : "screen"
            text: picker.mode === "capsule" ? app.t.record_this : app.t.share_this
            enabled: !!picker.chosen
            onClicked: picker.confirm()
        }
    ]
}
