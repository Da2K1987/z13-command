import QtQuick

// Canvas that stays sharp when the interface is enlarged: it draws at the enlarged
// resolution. Handle onDraw with ordinary, unscaled coordinates.
Item {
    id: root
    signal draw(var c)
    function requestPaint() { cv.requestPaint() }
    Canvas {
        id: cv
        readonly property real k: Theme.sharp
        width: Math.ceil(root.width * k); height: Math.ceil(root.height * k)
        scale: 1 / k; transformOrigin: Item.TopLeft
        onKChanged: requestPaint()
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: { const c = getContext("2d"); c.reset(); c.scale(k, k); root.draw(c) }
    }
}
