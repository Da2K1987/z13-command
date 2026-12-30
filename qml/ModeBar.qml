import QtQuick
import QtQuick.Layouts

ColumnLayout {
    spacing: 10
    Layout.fillWidth: true
    GridLayout {
        columns: app.tiny ? 3 : 5; rowSpacing: 10; columnSpacing: 10
        Repeater {
            model: [["silent", "Silent"], ["balanced", "Balanced"], ["performance", "Performance"], ["turbo", "Turbo"], ["custom", "Custom"]]
            ModeTile {
                required property var modelData
                mode: modelData[0]; label: modelData[1]
                watts: ((mode === "custom" ? app.v.custom?.[0] : app.v.watts?.[mode]) ?? 0) + " W"
                Layout.fillWidth: true
                Layout.preferredWidth: 1
            }
        }
    }
    Label2 {
        readonly property bool draining: (app.v.onAC ?? false) && (backend.sensors.batteryRate ?? 0) < -3
        visible: text !== ""; Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: 13
        color: draining ? Theme.warn : Theme.muted
        text: draining ? "The battery is draining while plugged in. This charger can't keep up, so choose a lower mode."
            : app.v.otherProfile ? "Now using the “" + app.v.otherProfile + "” profile set outside this app (" + app.v.limitNow + " W). Pick a mode to switch."
            : app.v.mode === "turbo" && app.v.usbC ? "Turbo is limited to 50 W on USB-C power so the battery doesn't drain. The ASUS adapter allows 60 W." : ""
    }
}
