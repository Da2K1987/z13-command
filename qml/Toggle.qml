import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

RowLayout {
    id: root
    property string label
    property string help
    property bool checked
    signal toggled(bool on)
    Layout.fillWidth: true
    spacing: 16
    opacity: enabled ? 1 : 0.4
    ColumnLayout {
        spacing: 2
        Layout.fillWidth: true
        Label2 { text: root.label; Layout.fillWidth: true }
        Label2 { text: root.help; visible: text !== ""; color: Theme.muted; font.pixelSize: 13; wrapMode: Text.Wrap; Layout.fillWidth: true }
    }
    Switch {
        id: sw
        padding: 0; spacing: 0; implicitWidth: 44; implicitHeight: 28
        contentItem: Item {}
        Accessible.name: root.label
        checked: root.checked
        onToggled: { const on = checked; checked = Qt.binding(() => root.checked); root.toggled(on) }
        indicator: Rectangle {
            implicitWidth: 44; implicitHeight: 24; radius: 12; y: (sw.height - height) / 2
            color: sw.checked ? Theme.accent : Theme.line
            border.width: sw.visualFocus ? 2 : 0; border.color: Theme.text
            Rectangle { x: sw.checked ? 23 : 3; y: 3; width: 18; height: 18; radius: 9; color: Theme.text; Behavior on x { NumberAnimation { duration: 100 } } }
        }
    }
}
