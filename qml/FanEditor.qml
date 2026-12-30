import QtQuick

Item {
    id: root
    property var points: []
    property real temp: 0
    property int drag: -1
    signal edited(var p)
    readonly property real ml: 44
    readonly property real mb: 26
    function px(t) { return ml + (t - 30) / 70 * (width - ml - 12) }
    function py(p) { return 10 + (100 - p) / 100 * (height - mb - 10) }
    onPointsChanged: cv.requestPaint()
    onTempChanged: cv.requestPaint()
    Canvas {
        id: cv
        anchors.fill: parent
        property color accent: Theme.accent
        onAccentChanged: requestPaint()
        onWidthChanged: requestPaint()
        onPaint: {
            const c = getContext("2d"), r = root
            c.reset(); c.font = "12px sans-serif"; c.lineWidth = 1
            for (let p = 0; p <= 100; p += 25) {
                c.strokeStyle = Theme.line; c.beginPath(); c.moveTo(r.ml, r.py(p)); c.lineTo(width - 12, r.py(p)); c.stroke()
                c.fillStyle = Theme.muted; c.textAlign = "right"; c.fillText(p + "%", r.ml - 8, r.py(p) + 4)
            }
            c.textAlign = "center"
            for (let t = 30; t <= 100; t += 10) c.fillText(t + "°", r.px(t), height - 6)
            const pts = r.points
            if (pts.length !== 8) return
            c.beginPath(); c.moveTo(r.px(30), r.py(pts[0][1]))
            for (const p of pts) c.lineTo(r.px(p[0]), r.py(p[1]))
            c.lineTo(r.px(100), r.py(pts[7][1]))
            c.strokeStyle = accent; c.lineWidth = 2.5; c.stroke()
            c.lineTo(r.px(100), r.py(0)); c.lineTo(r.px(30), r.py(0)); c.closePath(); c.fillStyle = Qt.alpha(accent, 0.12); c.fill()
            if (r.temp >= 30) {
                const x = r.px(Math.min(100, r.temp)); c.strokeStyle = Theme.muted; c.lineWidth = 1
                for (let y = 10; y < height - r.mb; y += 8) { c.beginPath(); c.moveTo(x, y); c.lineTo(x, y + 4); c.stroke() }
            }
        }
    }
    Repeater {
        model: 8
        Rectangle {
            required property int index
            readonly property var p: root.points[index] ?? [30, 0]
            x: root.px(p[0]) - 8; y: root.py(p[1]) - 8; width: 16; height: 16; radius: 8
            color: root.drag === index ? Theme.accent : Theme.bg; border.width: 3; border.color: Theme.accent
        }
    }
    Rectangle {
        visible: root.drag >= 0
        readonly property var p: root.points[root.drag] ?? [0, 0]
        width: tip.implicitWidth + 16; height: 26; radius: 6; color: Theme.raised
        x: Math.max(root.ml, Math.min(root.width - width, root.px(p[0]) - width / 2)); y: Math.max(0, root.py(p[1]) - 42)
        Label2 { id: tip; anchors.centerIn: parent; text: parent.p[0] + " °C, " + parent.p[1] + "%"; font.pixelSize: 13 }
    }
    MouseArea {
        anchors.fill: parent
        preventStealing: true
        cursorShape: root.drag >= 0 ? Qt.ClosedHandCursor : Qt.PointingHandCursor
        onPressed: e => {
            let best = -1, d = 900
            root.points.forEach((p, i) => { const q = (root.px(p[0]) - e.x) ** 2 + (root.py(p[1]) - e.y) ** 2; if (q < d) { d = q; best = i } })
            root.drag = best
        }
        onReleased: root.drag = -1
        onPositionChanged: e => {
            const i = root.drag
            if (i < 0) return
            const pts = root.points.map(p => [p[0], p[1]])
            const t = Math.round(30 + (e.x - root.ml) / (root.width - root.ml - 12) * 70)
            const s = Math.round(100 - (e.y - 10) / (root.height - root.mb - 10) * 100)
            // The controller ignores a curve below its first point, so that one stays at the left edge.
            if (i) pts[i][0] = Math.max(pts[i - 1][0] + 1, Math.min(i < 7 ? pts[i + 1][0] - 1 : 100, t))
            pts[i][1] = Math.max(0, Math.min(100, s))
            // Speeds may never fall as temperature rises, so carry neighbours along.
            for (let k = i + 1; k < 8; k++) pts[k][1] = Math.max(pts[k][1], pts[i][1])
            for (let k = i - 1; k >= 0; k--) pts[k][1] = Math.min(pts[k][1], pts[i][1])
            root.edited(pts)
        }
    }
}
