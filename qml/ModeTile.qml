import QtQuick
import QtQuick.Controls.Basic

AbstractButton {
    id: m
    property string mode
    property string label
    property string watts
    readonly property bool on: app.v.mode === mode
    implicitHeight: 104
    enabled: app.v.ready ?? false
    Accessible.name: label
    onClicked: backend.setMode(mode)
    background: Cut {
        cut: 14
        fill: m.on ? Qt.alpha(Theme.accent, 0.16) : m.hovered || m.down ? Theme.raised : "transparent"
        edge: m.visualFocus ? Theme.text : m.on ? Theme.accent : "transparent"
        edgeWidth: m.on || m.visualFocus ? 2 : 1
    }
    contentItem: Item {
        Column {
            anchors.centerIn: parent
            spacing: 5
            Icon { name: m.mode; size: 28; color: m.on ? Theme.accentBright : Theme.muted; anchors.horizontalCenter: parent.horizontalCenter }
            Heading { text: m.label; font.pixelSize: 15; color: m.on ? Theme.text : "#d0d0d6"; anchors.horizontalCenter: parent.horizontalCenter }
            Label2 { text: m.watts; font.pixelSize: 13; color: Theme.muted; anchors.horizontalCenter: parent.horizontalCenter }
        }
    }
}
