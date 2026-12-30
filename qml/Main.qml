import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

ApplicationWindow {
    id: app
    property var v: backend.view
    property bool ready: v.ready ?? false
    property int page: 0
    readonly property var pages: ["Dashboard", "Power", "Fans", "Lighting", "Memory", "Device"]
    // Interface size, reduced when the window is too narrow for it. Pages lay out in ui's
    // unscaled width, so a larger size simply leaves them less room.
    readonly property real zoom: Math.max(0.5, Math.min(backend.uiSize / 100, width / 540))
    readonly property bool narrow: ui.width < 940
    readonly property bool tiny: ui.width < 690
    minimumWidth: 400; minimumHeight: 320
    Component.onCompleted: {
        // One screen's size, not the whole desktop's, which spans every monitor.
        width = Math.min(1120 * backend.uiSize / 100, (Screen.width || 1280) * 0.94)
        height = Math.min(900 * backend.uiSize / 100, (Screen.height || 800) * 0.88)
    }
    Binding { target: Theme; property: "sharp"; value: Math.max(1, backend.uiSize / 100) }
    Shortcut { sequences: [StandardKey.ZoomIn, "Ctrl+="]; onActivated: backend.stepUiSize(1) }
    Shortcut { sequences: [StandardKey.ZoomOut]; onActivated: backend.stepUiSize(-1) }
    Shortcut { sequence: "Ctrl+0"; onActivated: backend.setUiSize(100) }
    title: "Z13 Command"
    color: Theme.bg
    onVisibleChanged: backend.setVisible("main", visible)

    Item {
    id: ui
    width: app.width / app.zoom; height: app.height / app.zoom
    scale: app.zoom; transformOrigin: Item.TopLeft
    RowLayout {
        anchors.fill: parent
        spacing: 0
        Rectangle {
            Layout.fillHeight: true; Layout.preferredWidth: 96
            color: Theme.side
            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: Theme.line }
            ColumnLayout {
                id: side
                readonly property bool short_: ui.height < 600
                anchors { fill: parent; topMargin: short_ ? 8 : 20; bottomMargin: short_ ? 8 : 16 }
                spacing: 4
                Heading { text: "Z13"; font.pixelSize: 26; font.italic: true; color: Theme.accentBright; Layout.alignment: Qt.AlignHCenter; Layout.bottomMargin: 14; visible: !side.short_ }
                Repeater {
                    model: app.pages
                    AbstractButton {
                        id: nav
                        required property int index
                        required property string modelData
                        readonly property bool on: app.page === index
                        Layout.fillWidth: true; implicitHeight: side.short_ ? Math.max(30, Math.min(70, (ui.height - 40) / 6)) : 70
                        Accessible.name: modelData
                        onClicked: app.page = index
                        background: Rectangle {
                            color: nav.on ? Theme.raised : nav.hovered ? Theme.panel : "transparent"; border.width: nav.visualFocus ? 2 : 0; border.color: Theme.text
                            Rectangle { visible: nav.on; width: 3; height: parent.height; color: Theme.accent }
                        }
                        contentItem: Item {
                            Column {
                                anchors.centerIn: parent; spacing: 5
                                Icon { name: nav.modelData.toLowerCase(); color: nav.on ? Theme.accentBright : Theme.muted; anchors.horizontalCenter: parent.horizontalCenter }
                                Label2 { text: nav.modelData; visible: nav.height >= 50; font.pixelSize: 12; color: nav.on ? Theme.text : Theme.muted; anchors.horizontalCenter: parent.horizontalCenter }
                            }
                        }
                    }
                }
                Item { Layout.fillHeight: true }
                Label2 { text: app.v.onAC ? "Plugged in" : "On battery"; color: Theme.muted; font.pixelSize: 12; Layout.alignment: Qt.AlignHCenter; visible: app.ready && !side.short_ }
            }
        }
        Flickable {
            id: flick
            Layout.fillWidth: true; Layout.fillHeight: true
            contentHeight: stack.implicitHeight + 44
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            ColumnLayout {
                id: stack
                x: 22; y: 22; width: flick.width - 44
                spacing: 14
                Heading { text: app.pages[app.page]; font.pixelSize: 26 }
                Rectangle {
                    visible: !app.ready && (app.v.error ?? "") !== ""
                    Layout.fillWidth: true; implicitHeight: err.implicitHeight + 28; color: Qt.alpha(Theme.accent, 0.25)
                    Label2 { id: err; anchors { fill: parent; margins: 14 } wrapMode: Text.Wrap; text: (app.v.error ?? "") + ". Start it with: systemctl --user start z13ctl" }
                }
                Item {
                    visible: !(app.v.allowed ?? true)
                    Layout.fillWidth: true; implicitHeight: warnCol.implicitHeight + 32
                    Cut { anchors.fill: parent; edge: Theme.warn }
                    ColumnLayout {
                        id: warnCol
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 }
                        spacing: 12
                        Label2 { Layout.fillWidth: true; wrapMode: Text.Wrap; text: "This app was tested only on the 2025 ROG Flow Z13 (GZ302). Your device is " + app.v.board + ". Its safe power and fan limits may be different, so controls are off." }
                        Btn { text: "Turn on controls anyway"; onClicked: backend.acceptBoard() }
                    }
                }
                Loader { Layout.fillWidth: true; source: app.pages[app.page] + ".qml"; onLoaded: flick.contentY = 0 }
            }
        }
    }
    Rectangle {
        id: toast
        property bool bad
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 24 }
        width: Math.min(parent.width - 60, msg.implicitWidth + 36); height: msg.height + 22; radius: 2
        color: Theme.raised; border.color: bad ? Theme.warn : Theme.line
        opacity: 0; visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 150 } }
        Label2 { id: msg; anchors.centerIn: parent; width: Math.min(implicitWidth, ui.width - 96); wrapMode: Text.Wrap }
        Timer { id: hide; interval: toast.bad ? 7000 : 3000; onTriggered: toast.opacity = 0 }
        Connections { target: backend; function onToast(text, bad) { msg.text = text; toast.bad = bad; toast.opacity = 1; hide.restart() } }
    }
    }
}
