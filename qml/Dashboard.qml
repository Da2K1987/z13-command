import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: page
    readonly property var s: backend.sensors
    readonly property var h: backend.history
    function n(v, d = 0) { return (v ?? 0).toFixed(d) }
    spacing: 34

    component Stat: RowLayout {
        property string k
        property string val
        Layout.fillWidth: true
        Label2 { text: k; color: Theme.muted; Layout.fillWidth: true }
        Label2 { text: val; font.weight: Font.Medium }
    }
    component Meter: Rectangle {
        property real f
        Layout.fillWidth: true
        height: 6; color: Theme.line
        Rectangle { width: parent.width * Math.max(0, Math.min(1, f || 0)); height: 6; color: Theme.accent }
    }
    component Tile: Card {
        id: tile
        property real value: 0
        property string unit
        property var values: []
        property real max: 100
        default property alias rows: more.data
        Layout.preferredWidth: 1
        Layout.fillHeight: true
        RowLayout {
            spacing: 18
            Dial { value: tile.value; max: tile.max; unit: tile.unit }
            ColumnLayout { id: more; spacing: 9; Layout.fillWidth: true }
        }
        Graph { values: tile.values; max: tile.max; Layout.fillWidth: true; height: 48 }
    }

    Card { title: "Screen and sound"; Levels { wide: !app.tiny } }
    GridLayout {
        columns: app.narrow ? 1 : 3; rowSpacing: 34; columnSpacing: 44
        Tile {
            title: "CPU"; value: s.cpu ?? 0; unit: "%"; values: page.h.cpu.slice()
            Stat { k: "Top speed"; val: page.n(s.freq, 2) + " GHz" }
            Stat { k: "Temp"; val: page.n(s.cpuTemp) + " °C" }
            Stat { k: "Power"; val: s.cpuPower >= 0 ? page.n(s.cpuPower, 1) + " W" : "Not reported" }
        }
        Tile {
            title: "GPU"; value: s.gpu ?? 0; unit: "%"; values: page.h.gpu.slice()
            Stat { k: "Clock"; val: page.n(s.gpuClock) + " MHz" }
            Stat { k: "Temp"; val: page.n(s.gpuTemp) + " °C" }
            Stat { k: "Power"; val: s.gpuPower >= 0 ? page.n(s.gpuPower, 1) + " W" : "Not reported" }
        }
        Tile {
            title: "Chip power"; note: ({ silent: "Silent", balanced: "Balanced", performance: "Performance", turbo: "Turbo", custom: "Custom" })[app.v.mode] ?? ""; value: s.power ?? 0; unit: "W"; values: page.h.power.slice(); max: 95
            Stat { k: "Limit"; val: (app.v.limitNow ?? 0) + " W" }
            Stat { k: "CPU fan"; val: page.n(s.fan1) + " RPM" }
            Stat { k: "GPU fan"; val: page.n(s.fan2) + " RPM" }
        }
    }
    Card {
        title: "CPU cores"; note: "Average " + page.n(s.freqAvg, 2) + " GHz"
        RowLayout {
            spacing: 6
            Layout.fillWidth: true
            Repeater {
                model: (s.cores ?? []).length / 2
                ColumnLayout {
                    id: core
                    required property int index
                    readonly property int half: s.cores.length / 2
                    // Without the ryzen_smu driver only the whole CPU's temperature is known.
                    readonly property color heat: Theme.heat((s.coreTemps ?? [])[index] ?? s.cpuTemp)
                    spacing: 5
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Row {
                        spacing: 3
                        Layout.fillWidth: true
                        Repeater {
                            model: 2
                            Rectangle {
                                required property int index
                                width: (core.width - 3) / 2; height: 56; color: "transparent"
                                Rectangle { width: parent.width; height: 1; color: Theme.line }
                                Rectangle { width: parent.width; height: 1; y: parent.height / 2; color: Theme.line }
                                Rectangle {
                                    objectName: "load"
                                    anchors.bottom: parent.bottom; width: parent.width; color: core.heat
                                    Behavior on color { ColorAnimation { duration: 400 } }
                                    height: Math.max(2, parent.height * s.cores[core.index + parent.index * core.half] / 100)
                                }
                            }
                        }
                    }
                    Label2 { text: page.n(Math.max(s.freqs[core.index], s.freqs[core.index + core.half]), 1); font.pixelSize: 12; color: Theme.muted; Layout.alignment: Qt.AlignHCenter }
                }
            }
        }
        Label2 { Layout.fillWidth: true; wrapMode: Text.Wrap; text: "Each pair of bars is one core's two threads; the number is its speed in GHz. Bars are green below 60 °C, yellow from 60, orange from 80 and red from 93." + ((s.coreTemps ?? []).length ? "" : " They all follow the CPU's overall temperature, because the ryzen_smu driver isn't installed."); color: Theme.muted; font.pixelSize: 13 }
    }
    GridLayout {
        columns: app.tiny ? 1 : 2; rowSpacing: 34; columnSpacing: 44
        Card {
            title: "Memory"; Layout.preferredWidth: 1; Layout.fillHeight: true
            Stat { k: "System RAM"; val: page.n(s.mem, 1) + " / " + page.n(s.memTotal, 1) + " GB" }
            Meter { f: s.mem / s.memTotal }
            Stat { k: "Video memory"; val: page.n(s.vram, 1) + " / " + page.n(s.vramTotal, 1) + " GB" }
            Meter { f: s.vram / s.vramTotal }
        }
        Card {
            title: "Battery and storage"; Layout.preferredWidth: 1; Layout.fillHeight: true
            Stat { k: "Battery"; val: page.n(s.battery) + "%" }
            Meter { f: s.battery / 100 }
            Stat { k: "Battery flow"; val: s.batteryRate === undefined || s.batteryRate === null ? "Measuring…" : s.batteryRate > 0.5 ? "Charging at " + page.n(s.batteryRate) + " W" : s.batteryRate < -0.5 ? "Draining at " + page.n(-s.batteryRate) + " W" : "Idle" }
            Stat { k: "SSD temperature"; val: page.n(s.ssdTemp) + " °C" }
        }
    }
}
