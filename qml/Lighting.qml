import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

ColumnLayout {
    id: page
    spacing: 34
    property string device: "both"
    property string mode: "static"
    property color c1: "#ff0000"
    property color c2: "#0000ff"
    property string speed: "normal"
    property int level: 3
    readonly property bool usesColor: mode === "static" || mode === "breathe" || mode === "strobe"
    function load() {
        const l = app.v.lighting?.[device === "lightbar" ? "lightbar" : "keyboard"]
        if (!l?.mode) return
        mode = l.mode; c1 = "#" + l.color; c2 = "#" + l.color2; speed = l.speed || "normal"; level = l.enabled ? l.brightness : 0
    }
    function push() { send.restart() }
    onDeviceChanged: load()
    Component.onCompleted: load()
    Connections { target: app; function onReadyChanged() { page.load() } }
    Timer { id: send; interval: 180; onTriggered: backend.setLighting(page.device, page.mode, page.c1.toString(), page.c2.toString(), page.speed, page.level) }

    component Choice: RowLayout {
        id: ch
        property string label
        property var opts
        property var current
        signal picked(var v)
        spacing: 8
        Label2 { text: ch.label; Layout.preferredWidth: app.tiny ? 96 : 130; Layout.preferredHeight: 38; Layout.alignment: Qt.AlignTop; verticalAlignment: Text.AlignVCenter }
        Flow { Layout.fillWidth: true; spacing: 8; Repeater { model: ch.opts; Btn { required property var modelData; text: modelData[1]; selected: ch.current === modelData[0]; onClicked: ch.picked(modelData[0]) } } }
    }
    component ColorEdit: ColumnLayout {
        id: ed
        property string label
        property color value
        signal picked(color c)
        spacing: 10
        RowLayout {
            spacing: 8
            Label2 { text: ed.label; Layout.preferredWidth: app.tiny ? 96 : 130; Layout.preferredHeight: 36; Layout.alignment: Qt.AlignTop; verticalAlignment: Text.AlignVCenter }
            Flow {
            Layout.fillWidth: true; spacing: 8
            Repeater {
                model: ["#ff0000", "#ff6a00", "#ffd000", "#30ff40", "#00ffd0", "#0090ff", "#3030ff", "#a020ff", "#ff20a0", "#ffffff"]
                AbstractButton {
                    id: sw
                    required property color modelData
                    implicitWidth: 32; implicitHeight: 32
                    Accessible.name: modelData.toString()
                    onClicked: ed.picked(modelData)
                    background: Rectangle { radius: 16; color: sw.modelData; border.width: Qt.colorEqual(sw.modelData, ed.value) || sw.visualFocus ? 3 : 0; border.color: Theme.panel
                        Rectangle { anchors { fill: parent; margins: -3 } radius: 19; color: "transparent"; border.width: 2; border.color: Theme.text; visible: parent.border.width > 0 } }
                }
            }
            TextField {
                id: hex
                implicitWidth: 100; implicitHeight: 36; leftPadding: 12; color: Theme.text; font.pixelSize: 14
                text: ed.value.toString().toUpperCase()
                validator: RegularExpressionValidator { regularExpression: /#?[0-9a-fA-F]{6}/ }
                onEditingFinished: { ed.picked("#" + text.replace("#", "")); text = Qt.binding(() => ed.value.toString().toUpperCase()) }
                background: Rectangle { color: Theme.raised; border.width: hex.activeFocus ? 1 : 0; border.color: Theme.accent }
            }
            }
        }
        Slider {
            id: hue
            Layout.leftMargin: app.tiny ? 104 : 138; Layout.fillWidth: true; Layout.maximumWidth: 510
            value: Math.max(0, ed.value.hsvHue)
            Accessible.name: ed.label + " hue"
            onMoved: ed.picked(Qt.hsva(value, 1, 1, 1))
            background: Rectangle {
                y: hue.height / 2 - 5; width: hue.width; height: 10; radius: 5
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: "#f00" } GradientStop { position: 0.167; color: "#ff0" } GradientStop { position: 0.333; color: "#0f0" }
                    GradientStop { position: 0.5; color: "#0ff" } GradientStop { position: 0.667; color: "#00f" } GradientStop { position: 0.833; color: "#f0f" } GradientStop { position: 1; color: "#f00" }
                }
            }
            handle: Rectangle { x: hue.visualPosition * (hue.width - 20); y: hue.height / 2 - 10; width: 20; height: 20; radius: 10; color: ed.value; border.width: 3; border.color: "white" }
        }
    }

    Card {
        title: "Lights"
        Choice { label: "Change"; opts: [["both", "Both"], ["keyboard", "Keyboard"], ["lightbar", "Rear window"]]; current: page.device; onPicked: v => page.device = v }
        Choice { label: "Effect"; opts: [["static", "Solid"], ["breathe", "Breathe"], ["cycle", "Color cycle"], ["rainbow", "Rainbow"], ["strobe", "Strobe"]]; current: page.mode; onPicked: v => { page.mode = v; page.push() } }
        Choice { label: "Brightness"; opts: [[0, "Off"], [1, "Low"], [2, "Medium"], [3, "High"]]; current: page.level; onPicked: v => { page.level = v; page.push() } }
        Choice { label: "Speed"; visible: page.mode !== "static"; opts: [["slow", "Slow"], ["normal", "Normal"], ["fast", "Fast"]]; current: page.speed; onPicked: v => { page.speed = v; page.push() } }
    }
    Card {
        visible: page.usesColor
        title: "Color"
        ColorEdit { label: page.mode === "breathe" ? "First color" : "Color"; value: page.c1; onPicked: c => { page.c1 = c; page.push() } }
        ColorEdit { visible: page.mode === "breathe"; label: "Second color"; value: page.c2; onPicked: c => { page.c2 = c; page.push() } }
    }
    Label2 { Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: 13; text: "Changes apply right away and come back after a restart. The keyboard needs to be attached." }
}
