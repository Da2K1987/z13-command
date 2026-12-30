import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

AbstractButton {
    id: tile
    property string glyph
    property string status
    property bool on
    Layout.fillWidth: true; Layout.preferredWidth: 1
    implicitHeight: 76
    opacity: enabled ? 1 : 0.4
    Accessible.name: text + (status ? ", " + status : "")
    background: Cut {
        cut: 10
        fill: tile.on ? Qt.alpha(Theme.accent, 0.2) : tile.hovered || tile.down ? Theme.hover : Theme.raised
        edge: tile.visualFocus ? Theme.text : tile.on ? Theme.accent : "transparent"
        edgeWidth: tile.visualFocus ? 2 : 1
    }
    contentItem: Item {
        Column {
            anchors.centerIn: parent; spacing: 3
            Icon { name: tile.glyph; size: 22; color: tile.on ? Theme.accentBright : Theme.muted; anchors.horizontalCenter: parent.horizontalCenter }
            Label2 { text: tile.text; font.pixelSize: 13; font.weight: Font.DemiBold; anchors.horizontalCenter: parent.horizontalCenter }
            Label2 { visible: text !== ""; text: tile.status; font.pixelSize: 11; color: Theme.muted; anchors.horizontalCenter: parent.horizontalCenter }
        }
    }
}
