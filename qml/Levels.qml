import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Brightness, sound and microphone sliders. The sound and microphone icons mute.
ColumnLayout {
    id: root
    property bool wide: true
    readonly property var d: backend.desk
    spacing: wide ? 6 : 2
    Layout.fillWidth: true

    Repeater {
        model: [
            { key: "brightness", label: "Screen brightness", icon: "brightness", off: "brightness", mute: "", from: 5 },
            { key: "volume", label: "Sound", icon: "volume", off: "volumeOff", mute: "muted", from: 0 },
            { key: "mic", label: "Microphone", icon: "mic", off: "micOff", mute: "micMuted", from: 0 }
        ]
        RowLayout {
            id: row
            required property var modelData
            readonly property var level: root.d[modelData.key]
            readonly property bool muted: modelData.mute !== "" && (root.d[modelData.mute] ?? false)
            readonly property bool available: level !== undefined && level !== null
            Layout.fillWidth: true
            spacing: 12
            enabled: available
            opacity: available ? 1 : 0.4
            AbstractButton {
                id: ico
                implicitWidth: 44; implicitHeight: 44
                enabled: row.modelData.mute !== "" && row.available
                Accessible.name: (row.muted ? "Unmute " : "Mute ") + row.modelData.label.toLowerCase()
                onClicked: backend.setSwitch(row.modelData.mute, !row.muted)
                background: Cut {
                    visible: row.modelData.mute !== ""; cut: 8
                    fill: row.muted ? Qt.alpha(Theme.accent, 0.2) : ico.hovered || ico.down ? Theme.hover : Theme.raised
                    edge: ico.visualFocus ? Theme.text : row.muted ? Theme.accent : "transparent"
                }
                contentItem: Item { Icon { anchors.centerIn: parent; size: 22; name: row.muted ? row.modelData.off : row.modelData.icon; color: row.muted ? Theme.accentBright : Theme.text } }
            }
            Label2 { visible: root.wide; text: row.modelData.label; Layout.preferredWidth: 150 }
            Slider {
                id: s
                Layout.fillWidth: true; implicitHeight: 44
                from: row.modelData.from; to: 100; stepSize: 1; snapMode: Slider.SnapAlways
                Accessible.name: row.modelData.label
                // Follow changes made elsewhere, except while being dragged.
                readonly property real level: row.available ? row.level : 0
                onLevelChanged: if (!pressed) value = level
                Component.onCompleted: value = level
                onMoved: backend.setLevel(row.modelData.key, value)
                background: Rectangle { y: s.height / 2 - 3; width: s.width; height: 6; color: Theme.line; Rectangle { width: s.visualPosition * parent.width; height: 6; color: row.muted ? Theme.muted : Theme.accent } }
                handle: Rectangle { x: s.visualPosition * (s.width - width); y: s.height / 2 - 14; width: 14; height: 28; radius: 2; color: Theme.text; border.width: s.pressed || s.visualFocus ? 3 : 0; border.color: Theme.accent }
            }
            Label2 {
                Layout.preferredWidth: 48; horizontalAlignment: Text.AlignRight; font.weight: Font.DemiBold
                text: !row.available ? "None" : row.muted ? "Muted" : Math.round(s.value) + "%"
                color: row.muted ? Theme.muted : Theme.text
            }
            Btn {
                visible: root.wide; Layout.preferredWidth: 120
                opacity: row.modelData.mute === "" ? 0 : 1
                enabled: ico.enabled
                text: row.muted ? "Unmute" : row.modelData.key === "mic" ? "Mute mic" : "Mute"
                selected: row.muted
                onClicked: ico.clicked()
            }
        }
    }
}
