import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import org.kde.layershell as LayerShell

// Quick controls. The surface covers the screen so a tap anywhere outside closes it.
Window {
    id: app
    property var v: backend.view
    readonly property var s: backend.sensors
    property bool open: false
    property string message
    color: "transparent"
    visible: false
    LayerShell.Window.scope: "z13-command"
    LayerShell.Window.layer: LayerShell.Window.LayerOverlay
    LayerShell.Window.anchors: LayerShell.Window.AnchorTop | LayerShell.Window.AnchorBottom | LayerShell.Window.AnchorLeft | LayerShell.Window.AnchorRight
    LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityOnDemand
    LayerShell.Window.wantsToBeOnActiveScreen: true
    function toggle() { if (open) close(); else { message = ""; visible = true; open = true } }
    function close() { open = false }
    onVisibleChanged: backend.setVisible("flyout", visible)

    Shortcut { sequence: "Escape"; onActivated: app.close() }
    Rectangle { anchors.fill: parent; color: "black"; opacity: app.open ? 0.35 : 0; Behavior on opacity { NumberAnimation { duration: 160 } } }
    MouseArea { anchors.fill: parent; onClicked: app.close() }

    component Reading: Column {
        property string k
        property string val
        Layout.fillWidth: true; Layout.preferredWidth: 1
        Heading { text: val; font.pixelSize: 20; font.capitalization: Font.MixedCase; font.letterSpacing: 0 }
        Label2 { text: k; color: Theme.muted; font.pixelSize: 12 }
    }
    component Action: AbstractButton {
        id: act
        property string glyph
        property bool primary
        Layout.fillWidth: true; implicitHeight: 56
        Accessible.name: text
        background: Cut { cut: 12; fill: act.primary ? (act.hovered || act.down ? "#c40026" : Theme.accent) : act.hovered || act.down ? Theme.hover : Theme.raised; edge: act.visualFocus ? Theme.text : "transparent"; edgeWidth: act.visualFocus ? 2 : 1 }
        contentItem: RowLayout {
            spacing: 14
            Icon { name: act.glyph; Layout.leftMargin: 18 }
            Label2 { text: act.text; font.pixelSize: 15; font.weight: Font.DemiBold; Layout.fillWidth: true }
        }
    }
    component Step: AbstractButton {
        id: st
        property string glyph
        implicitWidth: 44; implicitHeight: 44
        background: Cut { cut: 8; fill: st.hovered || st.down ? Theme.hover : Theme.raised; edge: st.visualFocus ? Theme.text : "transparent" }
        contentItem: Item { Icon { name: st.glyph; size: 20; anchors.centerIn: parent } }
    }

    Item {
        id: panel
        // The chosen interface size, or less if the screen is too narrow for it.
        readonly property real zoom: Math.max(0.5, Math.min(backend.uiSize / 100, (parent.width - 32) / 380))
        width: 380
        height: Math.min((parent.height - 32) / zoom, col.implicitHeight + 44)
        scale: zoom; transformOrigin: Item.TopLeft
        y: (parent.height - height * zoom) / 2
        x: app.open ? parent.width - width * zoom - 16 : parent.width + 8
        Behavior on x { NumberAnimation { duration: 180; easing.type: Easing.OutCubic; onRunningChanged: if (!running && !app.open) app.visible = false } }
        Cut { anchors.fill: parent; cut: 22; fill: Theme.bg; edge: Theme.line }
        Rectangle { x: 22; width: 90; height: 3; color: Theme.accent }
        MouseArea { anchors.fill: parent }
        Flickable {
        anchors { fill: parent; margins: 22; rightMargin: 2 }
        contentHeight: col.implicitHeight; clip: true
        layer.enabled: interactive  // icons ignore clip
        layer.textureSize: Qt.size(width * panel.zoom * Screen.devicePixelRatio, height * panel.zoom * Screen.devicePixelRatio)
        Rectangle { width: parent.width; height: parent.height; color: Theme.bg; visible: parent.height > 0 }
        boundsBehavior: Flickable.StopAtBounds
        interactive: contentHeight > height
        ScrollBar.vertical: ScrollBar { policy: parent.interactive ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
        ColumnLayout {
            id: col
            width: parent.width - 20
            spacing: 14
            RowLayout {
                Heading { text: "Quick controls"; font.pixelSize: 20; Layout.fillWidth: true }
                Step { glyph: "close"; Accessible.name: "Close"; onClicked: app.close() }
            }
            RowLayout {
                spacing: 8
                Reading { k: "CPU temp"; val: Math.round(app.s.cpuTemp ?? 0) + " °C" }
                Reading { k: "Chip power"; val: Math.round(app.s.power ?? 0) + " W" }
                Reading { k: "Fan"; val: (app.s.fan1 ?? 0) + " RPM" }
                Reading { k: "Battery"; val: (app.s.battery ?? 0) + "%" }
            }
            GridLayout {
                columns: 2; rowSpacing: 10; columnSpacing: 10
                Repeater {
                    model: [["silent", "Silent"], ["balanced", "Balanced"], ["performance", "Performance"], ["turbo", "Turbo"]]
                    ModeTile { required property var modelData; mode: modelData[0]; label: modelData[1]; watts: (app.v.watts?.[mode] ?? 0) + " W"; Layout.fillWidth: true; Layout.preferredWidth: 1; implicitHeight: 84 }
                }
            }
            Item {
                Layout.fillWidth: true; implicitHeight: tdp.implicitHeight + 28
                readonly property bool on: app.v.mode === "custom"
                AbstractButton {
                    id: card
                    anchors.fill: parent
                    enabled: app.v.ready ?? false
                    Accessible.name: "Use custom TDP, " + slider.value + " watts"
                    onClicked: { settle.stop(); tdp.apply() }
                    background: Cut {
                        fill: card.parent.on ? Qt.alpha(Theme.accent, 0.16) : card.hovered || card.down ? Theme.raised : "transparent"
                        edge: card.visualFocus ? Theme.text : card.parent.on ? Theme.accent : "transparent"
                        edgeWidth: card.parent.on || card.visualFocus ? 2 : 1
                    }
                }
                ColumnLayout {
                    id: tdp
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14 }
                    spacing: 8
                    readonly property int saved: app.v.custom?.[0] ?? 45
                    onSavedChanged: slider.value = saved
                    function apply() { const c = app.v.custom, w = slider.value; if (app.v.ready) backend.applyCustom(w, w + c[1] - c[0], w + c[2] - c[0]) }
                    function step(d) { slider.value = Math.max(slider.from, Math.min(slider.to, slider.value + d)); settle.restart() }
                    Timer { id: settle; interval: 700; onTriggered: tdp.apply() }
                    RowLayout {
                        spacing: 10
                        Icon { name: "custom"; color: app.v.mode === "custom" ? Theme.accentBright : Theme.muted }
                        Heading { text: "Custom TDP"; font.pixelSize: 15 }
                        Label2 { text: app.v.mode === "custom" ? "In use" : "Tap to use"; color: Theme.muted; font.pixelSize: 13; Layout.fillWidth: true }
                        Heading { text: slider.value + " W"; font.pixelSize: 22 }
                    }
                    RowLayout {
                        spacing: 10
                        Step { glyph: "minus"; Accessible.name: "Lower by 1 watt"; autoRepeat: true; onClicked: tdp.step(-1) }
                        Slider {
                            id: slider
                            Layout.fillWidth: true; implicitHeight: 44
                            from: 5; to: app.v.pl1Max ?? 80; stepSize: 1; snapMode: Slider.SnapAlways
                            Component.onCompleted: value = tdp.saved
                            Accessible.name: "Custom TDP"
                            onPressedChanged: if (!pressed) settle.restart()
                            background: Rectangle { y: slider.height / 2 - 3; width: slider.width; height: 6; color: Theme.line; Rectangle { width: slider.visualPosition * parent.width; height: 6; color: Theme.accent } }
                            handle: Rectangle { x: slider.visualPosition * (slider.width - width); y: slider.height / 2 - 14; width: 14; height: 28; radius: 2; color: Theme.text; border.width: slider.pressed || slider.visualFocus ? 3 : 0; border.color: Theme.accent }
                        }
                        Step { glyph: "plus"; Accessible.name: "Raise by 1 watt"; autoRepeat: true; onClicked: tdp.step(1) }
                    }
                }
            }
            Levels { wide: false }
            GridLayout {
                id: tiles
                columns: 3; rowSpacing: 8; columnSpacing: 8
                readonly property var d: backend.desk
                component Switch: QuickTile {
                    property string key
                    property bool invert
                    readonly property var state_: tiles.d[key]
                    enabled: state_ !== undefined && state_ !== null
                    on: enabled && state_ !== invert
                    status: !enabled ? "Not found" : state_ ? "On" : "Off"
                    onClicked: backend.setSwitch(key, !state_)
                }
                Switch { key: "wifi"; glyph: "wifi"; text: "Wi-Fi" }
                Switch { key: "bluetooth"; glyph: "bluetooth"; text: "Bluetooth" }
                Switch { key: "airplane"; glyph: "airplane"; text: "Airplane" }
                Switch { key: "touchpad"; glyph: "touchpad"; text: "Touchpad" }
                Switch { key: "micMuted"; glyph: state_ ? "micOff" : "mic"; text: "Mic"; invert: true; status: !enabled ? "Not found" : state_ ? "Muted" : "On" }
                QuickTile { glyph: "keyboard"; text: "Keyboard"; status: "Show"; onClicked: if (backend.keyboardReady()) { app.close(); backend.showKeyboard() } else app.message = "The on-screen keyboard isn't set up. Install plasma-keyboard, then choose it in System Settings under Virtual Keyboard." }
            }
            Label2 { visible: text !== ""; text: app.message; color: Theme.warn; font.pixelSize: 13; wrapMode: Text.Wrap; Layout.fillWidth: true }
            Action { glyph: "expand"; text: "Open full controls"; primary: true; onClicked: { app.close(); backend.openMain() } }
        }
        }
    }
    Connections { target: backend; function onToast(text, bad) { app.message = bad ? text : "" } }
}
