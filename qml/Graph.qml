import QtQuick

Canvas {
    property var values: []
    property real max: 100
    property color stroke: Theme.accent
    onValuesChanged: requestPaint()
    onStrokeChanged: requestPaint()
    onWidthChanged: requestPaint()
    onPaint: {
        const c = getContext("2d"), w = width, h = height, n = 90
        c.reset()
        c.strokeStyle = Theme.line; c.lineWidth = 1
        for (const f of [0, 0.5, 1]) { const y = Math.round(f * (h - 2)) + 0.5; c.beginPath(); c.moveTo(0, y); c.lineTo(w, y); c.stroke() }
        if (!values || values.length < 2) return
        const x = i => w - (values.length - 1 - i) * w / (n - 1), y = v => h - 2 - Math.min(1, v / max) * (h - 4)
        c.beginPath(); c.moveTo(x(0), y(values[0]))
        for (let i = 1; i < values.length; i++) c.lineTo(x(i), y(values[i]))
        c.strokeStyle = stroke; c.lineWidth = 2; c.stroke()
        c.lineTo(w, h); c.lineTo(x(0), h); c.closePath(); c.fillStyle = Qt.alpha(stroke, 0.14); c.fill()
    }
}
