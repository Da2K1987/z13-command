import QtQuick
import QtQuick.Controls.Basic

ComboBox {
    id: c
    implicitHeight: 36; implicitWidth: 230
    leftPadding: 12
    contentItem: Text { text: c.displayText; color: Theme.text; font.pixelSize: 14; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
    indicator: Text { text: "▾"; color: Theme.muted; font.pixelSize: 16; x: c.width - width - 12; anchors.verticalCenter: parent.verticalCenter }
    background: Rectangle { color: c.hovered ? Theme.hover : Theme.raised; border.width: c.visualFocus ? 2 : 0; border.color: Theme.text }
    delegate: ItemDelegate {
        required property int index
        width: c.width; height: 34
        highlighted: c.highlightedIndex === index
        contentItem: Text { text: c.textAt(index); color: Theme.text; font.pixelSize: 14; verticalAlignment: Text.AlignVCenter }
        background: Rectangle { color: highlighted ? Theme.line : "transparent" }
    }
    popup: Popup {
        // The list lives outside the scaled interface, so it has to scale and place itself:
        // below the box, or above it when there isn't room.
        property bool above: false
        onAboutToShow: above = c.mapToItem(null, 0, c.height + 4).y + (c.count * 34 + 8) * app.zoom > app.height
        y: above ? -(c.count * 34 + 8) - 4 : c.height + 4
        scale: app.zoom; transformOrigin: Popup.TopLeft; width: c.width; padding: 4
        implicitHeight: contentItem.implicitHeight + 8
        contentItem: ListView { implicitHeight: contentHeight; model: c.popup.visible ? c.delegateModel : null; clip: true }
        background: Rectangle { color: Theme.raised; border.color: Theme.line }
    }
}
