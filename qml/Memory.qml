import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: page
    spacing: 14
    readonly property var m: app.v.vram ?? ({ supported: false, options: [], active: 0, next: 0, installed: 0 })
    readonly property var s: backend.sensors
    property real pick: m.next
    readonly property var choice: m.options.find(o => o.gb === pick)
    readonly property bool listed: m.options.some(o => o.gb === m.active)
    readonly property var sizes: listed || !m.active ? m.options.map(o => o.gb) : m.options.map(o => o.gb).concat([m.active]).sort((a, b) => a - b)
    function label(v) { return v < 1 ? Math.round(v * 1024) + " MB" : v + " GB" }
    function gb(v) { return (v ?? 0).toFixed(1) + " GB" }

    component Part: Rectangle {
        property real size
        property string who
        width: Math.max(0, parent.width * size / Math.max(1, page.m.installed)); height: 46; clip: true
        Behavior on width { NumberAnimation { duration: 160 } }
        Label2 { anchors.centerIn: parent; visible: parent.width > implicitWidth + 12; font.weight: Font.DemiBold; text: (parent.width > 130 ? parent.who + "  " : "") + page.label(parent.size) }
    }
    component Split: ColumnLayout {
        id: sp
        property string label
        property real vram
        spacing: 8
        Layout.fillWidth: true
        Label2 { text: sp.label; color: Theme.muted }
        Row {
            Layout.fillWidth: true; Layout.preferredHeight: 46
            Part { size: page.m.installed - sp.vram; who: "System"; color: "#3a3a43" }
            Part { size: sp.vram; who: "Graphics"; color: Theme.accent }
        }
    }

    Card {
        title: "Memory split"; note: page.m.installed + " GB installed"
        visible: page.m.active > 0
        Split { label: "Now"; vram: page.m.active }
        Split { label: "After you restart"; vram: page.pick; visible: page.pick !== page.m.active }
        GridLayout {
            columns: app.tiny ? 1 : 2; columnSpacing: 40; rowSpacing: 6
            Label2 { text: "System memory in use: " + page.gb(page.s.mem); Layout.preferredWidth: 1; Layout.fillWidth: true; color: Theme.muted }
            Label2 { text: "Video memory in use: " + page.gb(page.s.vram); Layout.preferredWidth: 1; Layout.fillWidth: true; color: Theme.muted }
        }
    }
    Card {
        title: "Video memory"
        Label2 {
            visible: !page.m.supported
            Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.muted
            text: "This BIOS or kernel doesn't let Linux change the video memory size. You can still change it in BIOS setup."
        }
        Flow {
            visible: page.m.supported
            Layout.fillWidth: true; spacing: 8
            Repeater {
                model: page.sizes
                Btn {
                    required property real modelData
                    text: page.label(modelData); implicitWidth: 92; implicitHeight: 46
                    selected: page.pick === modelData
                    enabled: modelData !== page.m.active || page.listed || page.m.next === page.m.active
                    onClicked: page.pick = modelData
                }
            }
        }
        Label2 {
            visible: page.m.supported && !page.listed && page.m.next === page.m.active
            Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.warn
            text: "You can't return to " + page.label(page.m.active) + " from this app. The BIOS doesn't offer it to Linux, so you'd have to choose it again in BIOS setup."
        }
        Label2 {
            visible: page.m.supported
            Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: 13
            text: page.m.next !== page.m.active ? page.label(page.m.next) + " is set. It takes effect when you restart."
                : "The BIOS applies the change on the next restart. You'll be asked for your password."
        }
        RowLayout {
            visible: page.m.supported
            spacing: 10
            Btn { text: page.choice && page.pick !== page.m.next ? "Set " + page.label(page.pick) + " for next restart" : "Set for next restart"; primary: true; enabled: page.choice !== undefined && page.pick !== page.m.next; onClicked: backend.setVram(page.choice.index) }
            Btn { text: "Restart…"; visible: page.m.next !== page.m.active; onClicked: backend.promptRestart() }
        }
    }
}
