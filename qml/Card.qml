import QtQuick
import QtQuick.Layouts

// A titled section. Spacing and the heading set it apart, not a box.
Item {
    property string title
    property string note
    default property alias content: body.data
    Layout.fillWidth: true
    implicitHeight: col.implicitHeight
    ColumnLayout {
        id: col
        anchors { left: parent.left; right: parent.right; top: parent.top }
        spacing: 14
        RowLayout {
            visible: title !== ""
            spacing: 10
            Rectangle { width: 4; height: 15; color: Theme.accent }
            Heading { text: title; Layout.fillWidth: true }
            Label2 { text: note; color: Theme.muted; font.pixelSize: 13 }
        }
        ColumnLayout { id: body; spacing: 12; Layout.fillWidth: true }
    }
}
