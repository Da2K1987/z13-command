import QtQuick
import QtQuick.Controls.Basic

Button {
    id: b
    property bool primary: false
    property bool selected: false
    implicitHeight: 38
    leftPadding: 18; rightPadding: 18
    opacity: enabled ? 1 : 0.4
    contentItem: Text {
        text: b.text; font.pixelSize: 14; font.weight: b.primary || b.selected ? Font.DemiBold : Font.Normal
        color: Theme.text
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight
    }
    background: Cut {
        cut: 8
        fill: b.primary ? (b.hovered || b.down ? "#c40026" : Theme.accent) : b.selected ? Qt.alpha(Theme.accent, 0.2) : b.hovered || b.down ? Theme.hover : Theme.raised
        edge: b.visualFocus ? Theme.text : b.selected ? Theme.accent : "transparent"
        edgeWidth: b.visualFocus ? 2 : 1
    }
}
