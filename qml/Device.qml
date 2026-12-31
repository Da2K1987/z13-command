import QtQuick
import QtQuick.Layouts

ColumnLayout {
    spacing: 34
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
        RowLayout {
            spacing: 10
            ColumnLayout {
                spacing: 2
                Label2 { text: "Interface size" }
                Label2 {
                    Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: 13
                    text: app.zoom < backend.uiSize / 100 - 0.01 ? "Shown at " + Math.round(app.zoom * 100) + "% to fit this window. Make the window wider for the full size."
                        : "Applies to this window and the quick controls, on top of your system's scaling."
                }
            }
            Btn { text: "−"; implicitWidth: 44; leftPadding: 0; rightPadding: 0; Accessible.name: "Smaller"; enabled: backend.uiSize > 75; onClicked: backend.stepUiSize(-1) }
            Label2 { text: backend.uiSize + "%"; Layout.preferredWidth: 46; horizontalAlignment: Text.AlignHCenter; font.weight: Font.DemiBold }
            Btn { text: "+"; implicitWidth: 44; leftPadding: 0; rightPadding: 0; Accessible.name: "Larger"; enabled: backend.uiSize < 200; onClicked: backend.stepUiSize(1) }
        }
    }
    Card {
        title: "System information"
        GridLayout {
            columns: app.narrow && ui.width < 760 ? 1 : 2; columnSpacing: 40; rowSpacing: 20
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
        Label2 { text: "Drives and SD cards"; font.weight: Font.DemiBold; Layout.topMargin: 8 }
        Timer { interval: 5000; running: app.visible; repeat: true; triggeredOnStart: true; onTriggered: backend.refreshDrives() }
        Label2 { visible: backend.drives.length === 0; text: "No drives found"; color: Theme.muted }
        Repeater {
            model: backend.drives
            ColumnLayout {
                id: drive
                required property var modelData
                Layout.fillWidth: true; spacing: 7
                RowLayout {
                    spacing: 16
                    Label2 { text: drive.modelData.name; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    Label2 { text: drive.modelData.kind + ", " + drive.modelData.size; color: Theme.muted }
                    Label2 { text: drive.modelData.free ? drive.modelData.free + " free" : "Not mounted"; font.weight: Font.DemiBold; horizontalAlignment: Text.AlignRight; Layout.preferredWidth: 120 }
                }
                Rectangle {
                    visible: drive.modelData.free !== ""
                    Layout.fillWidth: true; implicitHeight: 6; color: Theme.line
                    Rectangle { width: parent.width * drive.modelData.used; height: 6; color: drive.modelData.used > 0.9 ? Theme.warn : Theme.accent }
                }
            }
        }
    }
    Card {
        id: about
        title: "About"
        readonly property var up: backend.update
        GridLayout {
            Layout.fillWidth: true; rowSpacing: 12; columnSpacing: 10; columns: app.narrow ? 1 : 2
            ColumnLayout {
                Layout.fillWidth: true; spacing: 5
                Label2 { text: "Z13 Command " + backend.version; font.weight: Font.DemiBold }
                Label2 {
                    Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: 13
                    color: about.up.state === "available" || about.up.state === "failed" ? Theme.warn : Theme.muted
                    text: ({
                        checking: "Checking GitHub…",
                        current: "You have the latest version.",
                        available: "Version " + about.up.version + " is available. The README explains how to update.",
                        failed: "Couldn't check for updates. Check your internet connection, then try again."
                    })[about.up.state] ?? "Updates are only checked when you ask."
                }
            }
            Flow { Layout.fillWidth: app.narrow; Layout.preferredWidth: app.narrow ? -1 : implicitWidth; spacing: 10
            Btn { visible: about.up.state === "available"; primary: true; text: "View update"; onClicked: backend.openGitHub(about.up.version) }
            Btn { text: "Check for updates"; enabled: about.up.state !== "checking"; onClicked: backend.checkUpdate() }
            Btn { text: "Project page"; onClicked: backend.openGitHub("") }
            }
        }
    }
}
