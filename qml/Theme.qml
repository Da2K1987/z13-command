pragma Singleton
import QtQuick

QtObject {
    readonly property color accent: "#e8002d"
    readonly property color accentBright: "#ff3355"
    readonly property color bg: "#09090b"
    readonly property color side: "#0f0f12"
    readonly property color panel: "#141417"
    readonly property color raised: "#1f1f24"
    readonly property color hover: "#2a2a30"
    readonly property color line: "#2e2e35"
    readonly property color text: "#f2f2f4"
    readonly property color muted: "#a0a0aa"
    readonly property color warn: "#ffab3d"
    readonly property color cool: "#35c46a"
    readonly property color warm: "#f2d024"
    readonly property color hot: "#ff8a1f"
    // The chip slows itself down at 95 °C, so red is kept for the last few degrees.
    function heat(t) { return !t ? muted : t < 60 ? cool : t < 80 ? warm : t < 93 ? hot : accentBright }
    property real sharp: 1  // how much Crisp canvases oversample; follows the interface size
    readonly property string display: "Open Sans Condensed"
}
