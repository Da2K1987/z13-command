import QtQuick

// Segmented ring gauge.
Item {
    id: r
    property real value: 0
    property real max: 100
    property string unit
    property int decimals: 0
    implicitWidth: 124; implicitHeight: 124
    onValueChanged: cv.requestPaint()
    Canvas {
        id: cv
        anchors.fill: parent
        onPaint: {
            const c = getContext("2d"), n = 44, m = width / 2, on = Math.round(n * Math.max(0, Math.min(1, r.value / r.max)))
            c.reset(); c.lineWidth = 3
            for (let i = 0; i < n; i++) {
                const a = (135 + 270 * i / (n - 1)) * Math.PI / 180
                c.beginPath(); c.moveTo(m + Math.cos(a) * (m - 12), m + Math.sin(a) * (m - 12)); c.lineTo(m + Math.cos(a) * (m - 2), m + Math.sin(a) * (m - 2))
                c.strokeStyle = i < on ? Theme.accent : Theme.line; c.stroke()
            }
        }
    }
    Column {
        anchors.centerIn: parent
        spacing: -4
        Text { anchors.horizontalCenter: parent.horizontalCenter; text: r.value.toFixed(r.decimals); color: Theme.text; font.family: Theme.display; font.pixelSize: 40; font.weight: Font.Bold }
        Label2 { anchors.horizontalCenter: parent.horizontalCenter; text: r.unit; color: Theme.muted; font.pixelSize: 13 }
    }
}
