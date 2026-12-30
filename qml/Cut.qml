import QtQuick

// Panel with angled top-left and bottom-right corners.
// Canvas rather than Shape: Shape's curve renderer dropped items on pages with many panels.
Crisp {
    id: r
    property real cut: 12
    property color fill: Theme.panel
    property color edge: Theme.line
    property real edgeWidth: 1
    onFillChanged: requestPaint()
    onEdgeChanged: requestPaint()
    onEdgeWidthChanged: requestPaint()
    onDraw: c => {
        const o = edgeWidth / 2, w = width - o, h = height - o
        c.beginPath(); c.moveTo(cut, o); c.lineTo(w, o); c.lineTo(w, height - cut); c.lineTo(width - cut, h); c.lineTo(o, h); c.lineTo(o, cut); c.closePath()
        c.fillStyle = fill; c.fill()
        if (edge.a > 0) { c.strokeStyle = edge; c.lineWidth = edgeWidth; c.stroke() }
    }
}
