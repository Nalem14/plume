// A video of the conversation (a capsule, any shared video): like the messengers people know. Shown at its real
// shape with its first frame (taken here: the cloud makes no video preview) and its length; fetched as soon as it is
// on screen, so a click plays at once. Click: play / pause; double click or F: full screen (the whole window,
// then the whole screen); the timeline is clicked or dragged; the speed is the one of voice messages (1×, 1.5×, 2×).
// Keys once clicked: Space or K, ← → (5 s), J L (10 s), M (sound), F (full screen), Échap (leave it).
// Over it, on hover: « Texte » (what it says, by Ornis), save, open with another app.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import QtQuick.Window
import QtMultimedia
import "components"

FocusScope {
    id: clip
    property var file: ({})
    signal openWanted()
    signal saveWanted()

    readonly property string key: file.id ? "f" + file.id : String(file.local || "")
    property string source: ""
    property string poster: ""
    property var info: ({})
    property bool failed: false
    property bool wanted: false          // a click came before the file: plays as soon as it is here
    property bool started: false         // the player exists (after a first click)
    property bool ended: false
    property bool full: false
    readonly property real ratio: info.w && info.h ? info.w / info.h
                                : file.width && file.height ? file.width / file.height : 16 / 9
    readonly property bool playing: started && player.playbackState === MediaPlayer.PlayingState
    readonly property bool busy: wanted && !failed && (source === "" || player.mediaStatus === MediaPlayer.LoadingMedia
                                                        || player.mediaStatus === MediaPlayer.StalledMedia)
    readonly property real knownMs: info.ms || 0
    // the controls: while paused, under the pointer, or for a moment after it moved
    property bool stirred: false
    readonly property bool rounded: GraphicsInfo.api !== GraphicsInfo.Software && GraphicsInfo.api !== GraphicsInfo.Unknown
    readonly property bool chrome: started && !ended && (!playing || stirred || controls.scrubbing)

    // a landscape video takes the width of a bubble, a portrait one (a phone) stands narrower
    implicitWidth: ratio >= 1 ? 380 : Math.max(200, 380 * ratio)
    implicitHeight: Math.max(150, Math.min(420, width / ratio))
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: (file.name || "") + (knownMs ? ", " + app.duration(Math.round(knownMs / 1000)) : "")

    Component.onCompleted: prepare(false)
    onKeyChanged: { source = ""; poster = ""; info = ({}); failed = false; wanted = false; started = false; prepare(false) }
    // asked: a click; before one, a heavy video stays in the cloud (its size on the card)
    function prepare(asked) {
        if (key) voice.prepareVideo(key, String(file.id || ""), String(file.path || ""), String(file.name || "video.mp4"), String(file.local || ""),
                                    Number(file.size || 0), asked)
    }
    readonly property bool heavy: source === "" && !wanted && !failed && Number(file.size || 0) > 60 * 1024 * 1024 && !file.local
    property bool unplayable: false      // here, but this computer cannot read it: another app may
    Connections {
        target: voice
        function onVideoPrepared(k, url, posterUrl, meta) {
            if (k !== clip.key) return
            if (!url) { clip.failed = true; clip.wanted = false; return }
            clip.failed = false
            clip.source = url
            if (posterUrl) clip.poster = posterUrl
            if (meta && meta.w) clip.info = meta
            if (clip.wanted) clip.startPlaying()
        }
    }

    function startPlaying() {
        started = true
        ended = false
        player.play()
        stir()
    }
    function toggle() {
        forceActiveFocus()
        if (unplayable) { openWanted(); return }
        if (failed) { failed = false; wanted = true; prepare(true); return }     // not fetched (offline): once more
        if (!source) { wanted = !wanted; if (wanted) prepare(true); return }
        wanted = true
        if (playing) player.pause()
        else {
            if (ended) player.position = 0
            startPlaying()
        }
    }
    function skip(ms) {
        if (!started) return
        player.position = Math.max(0, Math.min(player.duration, player.position + ms))
        ended = false
        stir()
    }
    function stir() { stirred = true; idle.restart() }
    function setFull(on) {
        if (on === full) return
        full = on
        if (on) { viewer.open(); if (!playing && !ended) toggle() }
        else viewer.close()
    }

    Timer { id: idle; interval: 2200; onTriggered: clip.stirred = false }

    MediaPlayer {
        id: player
        source: clip.started ? clip.source : ""
        playbackRate: voice.speed
        audioOutput: AudioOutput { id: sound }
        videoOutput: clip.full ? fullOut : inlineOut
        onErrorOccurred: { clip.failed = clip.unplayable = true; clip.wanted = false; clip.started = false }
        onMediaStatusChanged: if (mediaStatus === MediaPlayer.EndOfMedia) { clip.ended = true; clip.wanted = false }
        onPlaybackStateChanged: if (playbackState === MediaPlayer.PlayingState) clip.ended = false
    }

    Keys.onPressed: event => {
        const k = event.key
        if (k === Qt.Key_Space || k === Qt.Key_K) clip.toggle()
        else if (k === Qt.Key_Left) clip.skip(-5000)
        else if (k === Qt.Key_Right) clip.skip(5000)
        else if (k === Qt.Key_J) clip.skip(-10000)
        else if (k === Qt.Key_L) clip.skip(10000)
        else if (k === Qt.Key_M) sound.muted = !sound.muted
        else if (k === Qt.Key_F) clip.setFull(!clip.full)
        else if (k === Qt.Key_Escape && clip.full) clip.setFull(false)
        else return
        event.accepted = true
    }

    // ---- in the conversation -------------------------------------------------------------------------------
    Item {
        id: frame
        anchors.fill: parent
        // drawn by the effect below, with round corners; the software renderer (no shaders: a virtual machine, an
        // old graphics card) shows it as it is, square, rather than nothing
        layer.enabled: clip.rounded
        visible: !clip.rounded
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                GradientStop { position: 0; color: "#16213A" }
                GradientStop { position: 1; color: "#0A1222" }
            }
        }
        // waiting for the first frame: a slow light passing, never a black box
        Rectangle {
            visible: !posterImage.visible && !clip.failed && !clip.heavy
            width: parent.width * 0.6; height: parent.height
            opacity: 0.5
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Qt.alpha("white", 0) }
                GradientStop { position: 0.5; color: Qt.alpha("white", 0.06) }
                GradientStop { position: 1; color: Qt.alpha("white", 0) }
            }
            XAnimator on x {
                from: -frame.width * 0.6; to: frame.width; duration: 1400
                loops: Animation.Infinite; running: parent.visible && Qt.styleHints.reduceMotion !== true
            }
        }
        VideoOutput {
            id: inlineOut
            anchors.fill: parent
            visible: clip.started && !clip.full
            fillMode: VideoOutput.PreserveAspectFit
        }
        Image {
            id: posterImage
            anchors.fill: parent
            visible: clip.poster !== "" && status === Image.Ready && (!clip.started || clip.ended || clip.full)
            source: clip.poster
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
            sourceSize.width: 760
        }
        // over the frame: a shade when stopped, so the white disc and the badges always read
        Rectangle {
            anchors.fill: parent
            visible: !clip.started || clip.ended
            color: Qt.alpha("#050B16", hover.hovered ? 0.28 : 0.18)
            Behavior on color { ColorAnimation { duration: 140 } }
        }
    }
    Rectangle {
        id: roundMask
        anchors.fill: parent
        radius: 14
        antialiasing: true
        visible: false
        layer.enabled: true
        layer.smooth: true
    }
    MultiEffect {
        anchors.fill: parent
        visible: clip.rounded
        source: frame
        maskEnabled: true
        maskSource: roundMask
        maskThresholdMin: 0.5
        maskSpreadAtMin: 1
    }
    Rectangle {
        anchors.fill: parent
        radius: clip.rounded ? 14 : 0
        color: "transparent"
        border.width: clip.activeFocus ? 2 : 1
        border.color: clip.activeFocus ? theme.c.saffron : Qt.alpha("white", 0.08)
    }

    HoverHandler {
        id: hover
        cursorShape: Qt.PointingHandCursor
        onPointChanged: clip.stir()
        onHoveredChanged: if (!hovered && clip.playing) clip.stirred = false
    }
    TapHandler {
        gesturePolicy: TapHandler.ReleaseWithinBounds
        onTapped: (point, button) => {
            // a double click: full screen, playing (the first click of it already started or paused it)
            if (tapCount === 2) clip.setFull(true)
            else clip.toggle()
        }
    }

    // the big disc in the middle: play, replay, or what is wrong
    GlassButton {
        anchors.centerIn: parent
        visible: !clip.started || clip.ended || clip.busy || clip.failed
        solid: true
        iconName: clip.unplayable ? "openExternal" : clip.failed ? "refresh" : clip.ended ? "repeat" : "play"
        filled: !clip.failed && !clip.ended
        tip: clip.unplayable ? app.t.video_open_app : clip.failed ? app.t.retry : clip.heavy ? app.t.video_load.replace("%1", app.size(clip.file.size)) : clip.ended ? app.t.video_replay : app.t.video_play
        opacity: clip.busy ? 0.0 : 1
        onClicked: clip.toggle()
    }
    // loading: a ring that turns, where the disc was
    Item {
        anchors.centerIn: parent
        width: 56; height: 56
        visible: clip.busy
        Rectangle { anchors.fill: parent; radius: 28; color: Qt.alpha("#050B16", 0.55) }
        Canvas {
            id: ring
            anchors.fill: parent
            anchors.margins: 6
            onPaint: {
                const g = getContext("2d")
                g.reset()
                g.lineWidth = 3.5; g.lineCap = "round"
                g.strokeStyle = Qt.alpha("white", 0.22)
                g.beginPath(); g.arc(width / 2, height / 2, width / 2 - 2, 0, Math.PI * 2); g.stroke()
                g.strokeStyle = "white"
                g.beginPath(); g.arc(width / 2, height / 2, width / 2 - 2, 0, Math.PI * 0.6); g.stroke()
            }
            RotationAnimator on rotation { from: 0; to: 360; duration: 900; loops: Animation.Infinite; running: ring.visible }
        }
    }
    Text {
        textFormat: Text.PlainText
        visible: clip.failed
        anchors { horizontalCenter: parent.horizontalCenter; top: parent.verticalCenter; topMargin: 36 }
        width: parent.width - 32
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        text: clip.unplayable ? app.t.video_failed : app.t.video_unfetched
        font.pixelSize: 12; color: Qt.alpha("white", 0.85)
    }

    // the length, before it plays (bottom left), and the kind of video
    Rectangle {
        anchors { left: parent.left; bottom: parent.bottom; margins: 10 }
        visible: (!clip.started || clip.ended) && (clip.knownMs > 0 || clip.heavy)
        width: lengthRow.implicitWidth + 14; height: 24; radius: 12
        color: Qt.alpha("#050B16", 0.62)
        Row {
            id: lengthRow
            anchors.centerIn: parent
            spacing: 5
            Icon { anchors.verticalCenter: parent.verticalCenter; name: /capsule-screen/.test(clip.file.name || "") ? "screen" : "video"; size: 13; color: "white" }
            Text {
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                text: clip.knownMs > 0 ? app.duration(Math.max(1, Math.round(clip.knownMs / 1000))) : app.size(clip.file.size)
                font.pixelSize: 12; font.weight: Font.DemiBold; font.features: { "tnum": 1 }; color: "white"
            }
        }
    }

    // on hover, top right: « Texte », save, open elsewhere
    Row {
        anchors { top: parent.top; right: parent.right; margins: 8 }
        spacing: 6
        opacity: hover.hovered && (!clip.playing || clip.stirred) || clip.activeFocus && !clip.playing ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 140 } }
        GlassButton {
            id: textButton
            readonly property bool reading: { voice.textRev; return voice.transcribing("f" + clip.file.id) }
            readonly property bool done: { voice.textRev; return voice.transcript("f" + clip.file.id) !== "" }
            visible: !!clip.file.id && !done
            enabled: !reading
            text: reading ? app.t.voice_text_working : app.t.voice_text
            tip: app.t.voice_text_tip
            ToolTip.visible: hovered
            onClicked: voice.transcribe("f" + clip.file.id, clip.file)
        }
        GlassButton { visible: !!clip.file.id; iconName: "download"; tip: app.t.save_as; onClicked: clip.saveWanted() }
        GlassButton { visible: !!clip.file.id; iconName: "openExternal"; tip: app.t.video_open_app; onClicked: clip.openWanted() }
    }

    VideoControls {
        id: controls
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        visible: opacity > 0 && !clip.full
        opacity: clip.chrome ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 160 } }
        player: player
        audio: sound
        knownMs: clip.knownMs
        onFullscreenWanted: clip.setFull(true)
    }

    // ---- full screen: the window first, then the whole screen; Échap or the button gives the window back ----
    Popup {
        id: viewer
        parent: Overlay.overlay
        x: 0; y: 0
        width: parent ? parent.width : 800
        height: parent ? parent.height : 600
        modal: true
        padding: 0
        focus: true
        closePolicy: Popup.CloseOnEscape
        property int before: Window.Windowed
        background: Rectangle { color: "#03070F" }
        onOpened: {
            const w = clip.Window.window
            if (w) { before = w.visibility; if (w.visibility !== Window.FullScreen) w.visibility = Window.FullScreen }
            fullFocus.forceActiveFocus()
            clip.stir()
        }
        onClosed: {
            const w = clip.Window.window
            if (w && w.visibility === Window.FullScreen && before !== Window.FullScreen) w.visibility = before
            clip.full = false
            clip.forceActiveFocus()
        }
        contentItem: FocusScope {
            id: fullFocus
            focus: true
            Keys.forwardTo: [clip]
            VideoOutput {
                id: fullOut
                anchors.fill: parent
                fillMode: VideoOutput.PreserveAspectFit
            }
            HoverHandler {
                id: fullHover
                onPointChanged: clip.stir()
                cursorShape: clip.playing && !clip.stirred ? Qt.BlankCursor : Qt.ArrowCursor
            }
            TapHandler {
                onTapped: (point, button) => { if (tapCount === 2) { clip.toggle(); clip.setFull(false) } else clip.toggle() }
            }
            // the name, and close
            RowLayout {
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 20 }
                spacing: 10
                opacity: !clip.playing || clip.stirred ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 160 } }
                Text {
                    Layout.fillWidth: true
                    textFormat: Text.PlainText
                    text: clip.file.name || ""
                    elide: Text.ElideMiddle
                    font.pixelSize: 15; font.weight: Font.DemiBold; color: "white"
                }
                GlassButton { big: true; visible: !!clip.file.id; iconName: "download"; tip: app.t.save_as; onClicked: clip.saveWanted() }
                GlassButton { big: true; iconName: "close"; tip: app.t.video_exit_fullscreen; onClicked: clip.setFull(false) }
            }
            GlassButton {
                anchors.centerIn: parent
                visible: !clip.playing || clip.ended
                solid: true; big: true
                iconName: clip.ended ? "repeat" : "play"
                filled: !clip.ended
                tip: clip.ended ? app.t.video_replay : app.t.video_play
                onClicked: clip.toggle()
            }
            VideoControls {
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                big: true
                fullscreen: true
                opacity: !clip.playing || clip.stirred || scrubbing ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 160 } }
                player: player
                audio: sound
                knownMs: clip.knownMs
                onFullscreenWanted: clip.setFull(false)
            }
        }
    }
}
