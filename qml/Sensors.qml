import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

ColumnLayout {
    id: page
    spacing: 26
    readonly property var groups: backend.readings
    readonly property bool stacked: width < 640  // values go below the names
    readonly property int valueWidth: page.stacked ? 84 : app.narrow ? 92 : 120
    Component.onCompleted: backend.watchReadings()

    // The four values of a row; below the name when there's no room beside it.
    component Values: RowLayout {
        id: vals
        property var texts
        property bool heading
        signal picked(int column)
        spacing: 8
        Layout.fillWidth: page.stacked
        Repeater {
            model: 4
            Value {
                id: cell
                required property int index
                text: vals.texts[index]; Layout.fillWidth: page.stacked
                color: spot.containsMouse ? Theme.text : index || vals.heading ? Theme.muted : Theme.text; font.pixelSize: vals.heading ? 12 : 14
                MouseArea {
                    id: spot
                    anchors { fill: parent; margins: -8; leftMargin: 0; rightMargin: 0 }
                    enabled: vals.heading && cell.index > 0; visible: enabled; hoverEnabled: true
                    onClicked: vals.picked(cell.index - 1)
                }
            }
        }
    }
    component Value: Label2 { Layout.preferredWidth: page.valueWidth; horizontalAlignment: Text.AlignRight; font.features: ({ "tnum": 1 }) }

    RowLayout {
        Layout.fillWidth: true; spacing: 16
        Label2 {
            Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.muted
            text: page.groups.length ? "Recording since " + backend.readingsSince + ", while this window is open." : "Reading sensors…"
        }
        Btn { text: "Reset"; Accessible.name: "Reset lowest, highest and average"; enabled: page.groups.length > 0; onClicked: backend.resetReadings() }
    }
    Repeater {
        model: page.groups
        ColumnLayout {
            id: group
            required property var modelData
            readonly property bool open: !app.folded[modelData.name]
            Layout.fillWidth: true; spacing: 0
            AbstractButton {
                id: head
                Layout.fillWidth: true; implicitHeight: Math.max(34, headGrid.implicitHeight + 10)
                padding: 0; bottomPadding: 3
                Accessible.name: group.modelData.name + (group.open ? ", hide" : ", show")
                onClicked: app.folded = Object.assign({}, app.folded, { [group.modelData.name]: group.open })
                background: Rectangle {
                    color: head.hovered ? Theme.panel : "transparent"; border.width: head.visualFocus ? 2 : 0; border.color: Theme.text
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.line }
                }
                contentItem: GridLayout {
                    id: headGrid
                    columns: page.stacked ? 1 : 2; columnSpacing: 8; rowSpacing: 2
                    RowLayout {
                        spacing: 8; Layout.fillWidth: true
                        Icon { name: group.open ? "minus" : "plus"; size: 14; color: Theme.muted }
                        Heading { text: group.modelData.name; font.pixelSize: 18; Layout.fillWidth: true; wrapMode: Text.Wrap }
                    }
                    Values { visible: group.open; heading: true; texts: ["Now", "Lowest", "Highest", "Average"]; onPicked: column => backend.resetColumn(group.modelData.name, column) }
                }
            }
            Repeater {
                model: group.open ? group.modelData.model : null
                Rectangle {
                    id: row
                    required property int index
                    required property string name
                    required property string now
                    required property string low
                    required property string high
                    required property string mean
                    Layout.fillWidth: true; implicitHeight: cells.implicitHeight + 8
                    color: index % 2 ? Theme.side : "transparent"
                    GridLayout {
                        id: cells
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter }
                        columns: page.stacked ? 1 : 2; columnSpacing: 8; rowSpacing: 2
                        Label2 { text: row.name; Layout.fillWidth: true; Layout.leftMargin: page.stacked ? 0 : 22 }
                        Values { texts: [row.now, row.low, row.high, row.mean] }
                    }
                }
            }
        }
    }
    Label2 {
        visible: page.groups.length > 0 && !page.groups.some(g => g.name === "CPU core temperatures")
        Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: 13
        text: "To see the temperature and voltage of each CPU core, install the ryzen_smu driver."
    }
}
