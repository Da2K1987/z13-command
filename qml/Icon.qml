import QtQuick
import QtQuick.Shapes

Item {
    id: r
    property string name
    property color color: Theme.text
    property real size: 24
    implicitWidth: size; implicitHeight: size
    readonly property var paths: ({
        dashboard: "M5 19a9 9 0 1 1 14 0 M12 14l4 -5",
        power: "M13 3L5 14h6l-1 7l8 -11h-6z",
        fans: "M10 12a2 2 0 1 0 4 0a2 2 0 1 0 -4 0 M12 10c-1 -4 1 -7 4 -6s1 5 -2.5 7 M14 12c4 -1 7 1 6 4s-5 1 -7 -2.5 M12 14c1 4 -1 7 -4 6s-1 -5 2.5 -7 M10 12c-4 1 -7 -1 -6 -4s5 -1 7 2.5",
        lighting: "M9 18h6 M10 21h4 M9.5 16c0 -1 -.4 -1.6 -1 -2.1a6 6 0 1 1 7 0c-.6 .5 -1 1.1 -1 2.1z",
        memory: "M7 7h10v10h-10z M10 7v-3 M14 7v-3 M10 20v-3 M14 20v-3 M7 10h-3 M7 14h-3 M20 10h-3 M20 14h-3",
        device: "M4 5h16v11h-16z M2 20h20",
        silent: "M20 14a8 8 0 1 1 -10 -10a6.5 6.5 0 0 0 10 10z",
        balanced: "M12 4v16 M7 20h10 M5 7h14 M5 7l-3 6a3 3 0 0 0 6 0z M19 7l-3 6a3 3 0 0 0 6 0z",
        performance: "M5 19a9 9 0 1 1 14 0 M12 14l4 -5",
        turbo: "M5 12l7 -7l7 7 M5 19l7 -7l7 7",
        custom: "M4 7h9 M17 7h3 M13 7a2 2 0 1 0 4 0a2 2 0 1 0 -4 0 M4 17h3 M11 17h9 M7 17a2 2 0 1 0 4 0a2 2 0 1 0 -4 0",
        keyboard: "M3 6h18v12h-18z M6.6 10h.8 M10.6 10h.8 M14.6 10h.8 M17.6 10h.8 M8 14.4h8",
        expand: "M14 4h6v6 M20 4l-8 8 M18 14v6h-14v-14h6",
        close: "M6 6l12 12 M18 6l-12 12", minus: "M6 12h12", plus: "M6 12h12 M12 6v12"
    })
    Shape {
        width: 24; height: 24; scale: r.size / 24; transformOrigin: Item.TopLeft
        preferredRendererType: Shape.CurveRenderer
        ShapePath { strokeColor: r.color; strokeWidth: 1.7; fillColor: "transparent"; capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin; PathSvg { path: r.paths[r.name] ?? "" } }
    }
}
