import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

ColumnLayout {
    id: page
    spacing: 34
    property var points: [[30, 1], [53, 9], [57, 12], [60, 17], [65, 27], [70, 35], [76, 45], [88, 80]]
    property string picked: ""
    readonly property string modeName: ({ silent: "Silent", balanced: "Balanced", performance: "Performance", turbo: "Turbo" })[app.v.curveMode] ?? (app.v.low ? "Custom below " + app.v.pl1Min + " W" : "Custom")
    readonly property bool active: (app.v.curve ?? []).length === 8
    readonly property string saved: JSON.stringify(app.v.curve ?? [])
    readonly property bool stopped: !active && backend.sensors.fan1 === 0 && backend.sensors.fan2 === 0 && backend.sensors.cpuTemp < 60
    readonly property bool hot: points.some(p => p[0] >= 85 && p[1] < 50) || points[7][1] < 50
    onSavedChanged: if (active) { points = app.v.curve; picked = "" }
    function use(p) { points = JSON.parse(JSON.stringify(p)) }

    Card {
        title: "Fan profiles"; note: page.active ? "Your curve is on for " + page.modeName : app.v.fanFloor ? "Fans run at 50% or more" : "Fans are automatic"
        Flow {
            Layout.fillWidth: true; spacing: 8
            Repeater {
                model: app.v.curves ?? []
                Btn { required property var modelData; text: modelData.name; selected: page.picked === modelData.name; onClicked: { page.use(modelData.points); page.picked = modelData.name } }
            }
        }
        FanEditor {
            points: page.points
            temp: backend.sensors.cpuTemp ?? 0
            Layout.fillWidth: true; Layout.preferredHeight: 300
            onEdited: p => { page.points = p; page.picked = "" }
        }
        Label2 {
            Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: 13; color: page.hot || app.v.fanFloor ? Theme.warn : Theme.muted
            text: app.v.fanFloor ? "Above 75 W, the fans run at 50% or more, rising to 100% at 80 °C, even where this curve is lower. The curve applies as drawn at 75 W or less."
                : page.hot ? "This curve keeps fans slow at high temperatures. The chip will run hot and slow itself down."
                           : "Drag the points to shape the curve. Both fans follow it. The dashed line is the CPU temperature now."
        }
        GridLayout {
            Layout.fillWidth: true; columns: app.narrow ? 1 : 2; rowSpacing: 10; columnSpacing: 10
            RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Btn { text: "Apply"; primary: true; enabled: app.v.ready; onClicked: backend.applyCurve(page.points) }
            Btn { text: "Use automatic fans"; enabled: page.active; onClicked: backend.resetCurve() }
            Item { Layout.fillWidth: true }
            }
            RowLayout {
            spacing: 10
            Layout.fillWidth: false; Layout.alignment: app.narrow ? Qt.AlignLeft : Qt.AlignRight
            Btn {
                readonly property bool own: (app.v.curves ?? []).some(c => c.own && c.name === page.picked)
                visible: own; text: "Delete profile"; onClicked: { backend.deleteCurve(page.picked); page.picked = "" }
            }
            TextField {
                id: name
                implicitWidth: 190; implicitHeight: 36; leftPadding: 12; maximumLength: 24
                placeholderText: "Profile name"; placeholderTextColor: Theme.muted; color: Theme.text; font.pixelSize: 14
                background: Rectangle { color: Theme.raised; border.width: name.activeFocus ? 1 : 0; border.color: Theme.accent }
                onAccepted: save.clicked()
            }
            Btn { id: save; text: "Save"; enabled: name.text.trim() !== ""; onClicked: { backend.saveCurve(name.text, page.points); page.picked = name.text.trim(); name.clear() } }
            }
        }
    }
    Card {
        title: "Fan speed now"
        RowLayout {
            spacing: 40
            Column { Label2 { text: (backend.sensors.fan1 ?? 0) + " RPM"; font.pixelSize: 24; font.weight: Font.DemiBold } Label2 { text: "CPU fan"; color: Theme.muted } }
            Column { Label2 { text: (backend.sensors.fan2 ?? 0) + " RPM"; font.pixelSize: 24; font.weight: Font.DemiBold } Label2 { text: "GPU fan"; color: Theme.muted } }
        }
        Label2 {
            Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: 13
            text: (page.active ? "With your own curve, the fans keep turning at about 3,400 RPM even at 0%. Automatic fans can stop.\n" : page.stopped ? "The fans are stopped because the chip is cool. They start on their own as it warms up.\n" : "") + "Each mode keeps its own fan curve. Apply sets the curve for " + page.modeName + "."
        }
    }
}
