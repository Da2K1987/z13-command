import QtQuick
import QtQuick.Layouts

ColumnLayout {
    spacing: 14
    Card {
        title: "Battery"
        ZSlider {
            id: lim
            label: "Stop charging at"; unit: "%"; from: 40; to: 100; stepSize: 5
            readonly property int saved: app.v.batteryLimit ?? 100
            onSavedChanged: value = saved
            Component.onCompleted: value = saved
            onReleased: if (value !== saved) backend.setBatteryLimit(value)
        }
        Label2 { Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: 13; text: "Stopping at 80% helps the battery last longer if you're usually plugged in." }
    }
    Card {
        title: "Screen and sound"
        Toggle { label: "Panel overdrive"; help: "Speeds up pixel response to reduce ghosting."; checked: app.v.overdrive ?? false; onToggled: on => backend.setOverdrive(on) }
        Toggle { label: "Startup sound"; checked: app.v.bootSound ?? false; onToggled: on => backend.setBootSound(on) }
    }
    Card {
        title: "CPU undervolt"
        ZSlider {
            visible: app.v.undervoltAvailable ?? false
            label: "Voltage offset"; from: -40; to: 0
            readonly property int saved: app.v.undervolt ?? 0
            onSavedChanged: value = saved
            Component.onCompleted: value = saved
            onReleased: if (value !== saved) backend.setUndervolt(value)
        }
        Label2 {
            Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: 13
            text: app.v.undervoltAvailable ? "Applies in Custom mode. Go down a few steps at a time; too low can crash the system."
                                           : "Not available. It needs the optional ryzen_smu kernel module."
        }
    }
    Card {
        title: "App"
        Toggle { label: "Start in the tray at login"; help: "Needed for the side button, and to restore limits below 28 W after a restart."; checked: app.v.autostart ?? false; onToggled: on => backend.setAutostart(on) }
    }
    Card {
        title: "System information"
        GridLayout {
            columns: 2; columnSpacing: 40; rowSpacing: 20
            Layout.fillWidth: true
            Repeater {
                model: backend.systemInfo()
                ColumnLayout {
                    id: section
                    required property var modelData
                    Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop
                    spacing: 7
                    Label2 { text: section.modelData[0]; font.weight: Font.DemiBold }
                    Repeater {
                        model: section.modelData[1]
                        RowLayout {
                            id: row
                            required property var modelData
                            spacing: 16
                            Label2 { text: row.modelData[0]; color: Theme.muted }
                            Label2 { text: row.modelData[1]; Layout.fillWidth: true; horizontalAlignment: Text.AlignRight }
                        }
                    }
                }
            }
        }
    }
}
