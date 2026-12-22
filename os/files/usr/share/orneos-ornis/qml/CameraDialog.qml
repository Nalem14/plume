// « + › Prendre une photo » : the webcam in a window (mirrored, as in a mirror), one click takes the picture, then
// « Reprendre » or « Joindre ». The photo (not mirrored) is saved in Ornis's cache and joined as a pasted image is.
// Loaded on demand by the Composer: a build without QtMultimedia only loses this window (the item is hidden).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtCore
import QtMultimedia
import "components"

ODialog {
    id: dialog
    function fileUrl(path) {               // spaces, « # » and Windows paths too
        if (!path) return ""
        const p = String(path).replace(/\\/g, "/")
        return (p.startsWith("/") ? "file://" : "file:///") + p.split("/").map(encodeURIComponent).join("/").replace(/^([A-Za-z])%3A/, "$1:")
    }
    signal taken(string path)
    property string shot: ""             // the photo just taken (a local path), "" while the camera shows
    property string problem: ""
    property int deviceIndex: 0
    property bool busy: false

    title: app.t.camera_title
    width: Math.min(720, parent ? parent.width - 48 : 720)

    function reset() { shot = ""; problem = ""; busy = false }
    function shoot() {
        if (busy || shot !== "" || !camera.active) return
        busy = true
        capture.captureToFile(chat.cameraPath())
    }

    onOpened: {
        reset()
        if (permission.status === Qt.PermissionStatus.Undetermined) permission.request()
        surface.forceActiveFocus()
    }
    onClosed: reset()

    CameraPermission { id: permission }
    MediaDevices { id: devices }

    CaptureSession {
        camera: Camera {
            id: camera
            cameraDevice: devices.videoInputs.length > 0
                          ? devices.videoInputs[Math.min(dialog.deviceIndex, devices.videoInputs.length - 1)]
                          : devices.defaultVideoInput
            active: dialog.opened && dialog.shot === "" && devices.videoInputs.length > 0
                    && permission.status === Qt.PermissionStatus.Granted
            onErrorOccurred: (error, message) => dialog.problem = app.t.camera_error.replace("%1", message)
        }
        imageCapture: ImageCapture {
            id: capture
            onImageSaved: (id, path) => { dialog.busy = false; dialog.shot = path }
            onErrorOccurred: (id, error, message) => { dialog.busy = false; dialog.problem = app.t.camera_failed }
        }
        videoOutput: output
    }

    Rectangle {
        id: surface
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(width * 3 / 4, Math.max(240, (dialog.parent ? dialog.parent.height : 900) - 220))
        radius: 10
        color: "#000000"
        clip: true
        focus: true
        Keys.onSpacePressed: dialog.shoot()
        Keys.onReturnPressed: dialog.shot !== "" ? (dialog.taken(dialog.shot), dialog.close()) : dialog.shoot()

        VideoOutput {
            id: output
            anchors.fill: parent
            visible: dialog.shot === ""
            fillMode: VideoOutput.PreserveAspectCrop
            transform: Scale { origin.x: output.width / 2; xScale: -1 }   // a mirror: moving right goes right
        }
        Image {
            anchors.fill: parent
            visible: dialog.shot !== ""
            source: dialog.fileUrl(dialog.shot)
            fillMode: Image.PreserveAspectCrop
            cache: false
            asynchronous: true
        }
        Text { textFormat: Text.PlainText
            anchors.centerIn: parent
            width: parent.width - 48
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            visible: dialog.shot === "" && !(camera.active && output.sourceRect.width > 0)
            color: "#FFFFFF"; opacity: 0.85
            font.pixelSize: 14
            text: dialog.problem !== "" ? dialog.problem
                : devices.videoInputs.length === 0 ? app.t.camera_none
                : permission.status === Qt.PermissionStatus.Denied ? app.t.camera_denied
                : app.t.camera_starting
        }
        // the shutter, under the picture as in a camera app
        AbstractButton {
            visible: dialog.shot === "" && camera.active
            enabled: !dialog.busy
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom; anchors.bottomMargin: 16
            width: 60; height: 60
            Accessible.name: app.t.camera_shoot
            ToolTip.visible: hovered; ToolTip.text: app.t.camera_shoot
            onClicked: dialog.shoot()
            background: Rectangle {
                radius: width / 2
                color: "transparent"
                border.width: 4; border.color: "#FFFFFF"
                Rectangle {
                    anchors.centerIn: parent
                    width: parent.width - 14; height: width; radius: width / 2
                    color: "#FFFFFF"
                    opacity: parent.parent.pressed || dialog.busy ? 0.6 : parent.parent.hovered ? 1 : 0.9
                }
            }
        }
    }
    Text { textFormat: Text.PlainText
        visible: dialog.shot !== "" && dialog.problem !== ""
        Layout.fillWidth: true
        wrapMode: Text.WordWrap
        color: dialog.c.danger
        text: dialog.problem
    }

    footer: [
        OButton {
            visible: dialog.shot === "" && devices.videoInputs.length > 1
            text: app.t.camera_switch; iconName: "refresh"
            onClicked: dialog.deviceIndex = (dialog.deviceIndex + 1) % devices.videoInputs.length
        },
        Item { Layout.fillWidth: true },
        OButton { text: app.t.cancel; onClicked: dialog.close() },
        OButton {
            visible: dialog.shot !== ""
            text: app.t.camera_retake; iconName: "camera"
            onClicked: { dialog.shot = ""; surface.forceActiveFocus() }
        },
        OButton {
            visible: dialog.shot !== ""
            kind: "primary"; text: app.t.camera_attach; iconName: "clip"
            onClicked: { dialog.taken(dialog.shot); dialog.close() }
        }
    ]
}
