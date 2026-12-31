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
        sensors: "M3 12h4l2.5 -7l5 14l2.5 -7h4",
        silent: "M20 14a8 8 0 1 1 -10 -10a6.5 6.5 0 0 0 10 10z",
        balanced: "M12 4v16 M7 20h10 M5 7h14 M5 7l-3 6a3 3 0 0 0 6 0z M19 7l-3 6a3 3 0 0 0 6 0z",
        performance: "M5 19a9 9 0 1 1 14 0 M12 14l4 -5",
        turbo: "M5 12l7 -7l7 7 M5 19l7 -7l7 7",
        custom: "M4 7h9 M17 7h3 M13 7a2 2 0 1 0 4 0a2 2 0 1 0 -4 0 M4 17h3 M11 17h9 M7 17a2 2 0 1 0 4 0a2 2 0 1 0 -4 0",
        keyboard: "M3 6h18v12h-18z M6.6 10h.8 M10.6 10h.8 M14.6 10h.8 M17.6 10h.8 M8 14.4h8",
        expand: "M14 4h6v6 M20 4l-8 8 M18 14v6h-14v-14h6",
        brightness: "M8 12a4 4 0 1 0 8 0a4 4 0 1 0 -8 0 M12 3v2 M12 19v2 M3 12h2 M19 12h2 M5.6 5.6l1.4 1.4 M17 17l1.4 1.4 M5.6 18.4l1.4 -1.4 M17 7l1.4 -1.4",
        volume: "M15 8.5a5 5 0 0 1 0 7 M17.7 5.5a9 9 0 0 1 0 13 M3 9.5h3l5 -4v13l-5 -4h-3z",
        volumeOff: "M3 9.5h3l5 -4v13l-5 -4h-3z M15.5 9.5l5 5 M20.5 9.5l-5 5",
        mic: "M9 6a3 3 0 0 1 6 0v5a3 3 0 0 1 -6 0z M5.5 11a6.5 6.5 0 0 0 13 0 M12 17.5v3.5 M8.5 21h7",
        micOff: "M9 6a3 3 0 0 1 6 0v5a3 3 0 0 1 -6 0z M5.5 11a6.5 6.5 0 0 0 13 0 M12 17.5v3.5 M8.5 21h7 M4 3l16 18",
        wifi: "M3 9.5a13 13 0 0 1 18 0 M6 13a8.5 8.5 0 0 1 12 0 M9 16.4a4.2 4.2 0 0 1 6 0 M12 19.6h.01",
        bluetooth: "M7 8l10 8l-5 4v-16l5 4l-10 8",
        airplane: "M15.5 10h4.5a2 2 0 0 1 0 4h-4.5l-4 7h-3l2 -7h-4l-2 2h-2.5l1.5 -4l-1.5 -4h2.5l2 2h4l-2 -7h3z",
        touchpad: "M4 5h16v14h-16z M4 14.5h16 M12 14.5v4.5",
        close: "M6 6l12 12 M18 6l-12 12", minus: "M6 12h12", plus: "M6 12h12 M12 6v12"
    })
    Shape {
        width: 24; height: 24; scale: r.size / 24; transformOrigin: Item.TopLeft
        preferredRendererType: Shape.CurveRenderer
        ShapePath { strokeColor: r.color; strokeWidth: 1.7; fillColor: "transparent"; capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin; PathSvg { path: r.paths[r.name] ?? "" } }
    }
}
