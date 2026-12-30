import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

RowLayout {
    id: root
    property string label
    property string unit
    property alias from: s.from
    property alias to: s.to
    property alias value: s.value
    property alias stepSize: s.stepSize
    property alias pressed: s.pressed
    property var format: v => Math.round(v) + unit
    signal moved()
    signal released()
    spacing: 16
    Layout.fillWidth: true
    opacity: enabled ? 1 : 0.4
    Label2 { text: root.label; wrapMode: Text.Wrap; Layout.preferredWidth: app.tiny ? 110 : 170 }
    Slider {
        id: s
        Layout.fillWidth: true
        stepSize: 1
        snapMode: Slider.SnapAlways
        onMoved: root.moved()
        onPressedChanged: if (!pressed) root.released()
        background: Rectangle {
            x: s.leftPadding; y: s.topPadding + s.availableHeight / 2 - 2
            width: s.availableWidth; height: 4; radius: 2; color: Theme.line
            Rectangle { width: s.visualPosition * parent.width; height: 4; radius: 2; color: Theme.accent }
        }
        handle: Rectangle {
            x: s.leftPadding + s.visualPosition * (s.availableWidth - width)
            y: s.topPadding + s.availableHeight / 2 - 11
            width: 12; height: 22; radius: 2; color: Theme.text
            border.width: s.visualFocus || s.pressed ? 3 : 0; border.color: Theme.accent
        }
    }
    Label2 { text: root.format(s.value); Layout.preferredWidth: 58; horizontalAlignment: Text.AlignRight; font.weight: Font.DemiBold }
}
