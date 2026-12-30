import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: page
    spacing: 14
    property bool linked: true
    readonly property bool dirty: app.v.ready && (pl1.value !== app.v.custom[0] || pl2.value !== app.v.custom[1] || pl3.value !== app.v.custom[2])
    function load() {
        if (!app.v.custom) return
        linked = app.v.custom[0] === app.v.custom[1] && app.v.custom[1] === app.v.custom[2]
        pl1.value = app.v.custom[0]; pl2.value = app.v.custom[1]; pl3.value = app.v.custom[2]
    }
    // Reload only when the saved limits change, so background refreshes keep unsaved edits.
    readonly property string saved: JSON.stringify(app.v.custom ?? [])
    onSavedChanged: load()
    Component.onCompleted: load()
    function sync() {
        if (linked) { pl2.value = pl1.value; pl3.value = pl1.value }
        else { pl2.value = Math.max(pl1.value, pl2.value); pl3.value = Math.max(pl2.value, pl3.value) }
    }

    ModeBar {}
    Card {
        title: "Custom power limit"
        note: app.v.mode === "custom" ? "In use" : ""
        ZSlider { id: pl1; label: "Sustained power"; unit: " W"; from: 5; to: app.v.pl1Max ?? 80; onMoved: page.sync() }
        Toggle {
            label: "Hold short bursts to the same limit"
            help: "Turn off to allow boosts above the sustained limit."
            checked: page.linked
            onToggled: on => { page.linked = on; if (!on) { pl2.value = Math.min(pl2.to, pl1.value + 12); pl3.value = Math.min(pl3.to, pl1.value + 20) } page.sync() }
        }
        ZSlider { id: pl2; visible: !page.linked; label: "Boost, up to 2 minutes"; unit: " W"; from: 5; to: app.v.pl2Max ?? 92; onMoved: page.sync() }
        ZSlider { id: pl3; visible: !page.linked; label: "Boost, up to 10 seconds"; unit: " W"; from: 5; to: app.v.pl3Max ?? 93; onMoved: page.sync() }
        Label2 {
            Layout.fillWidth: true; wrapMode: Text.Wrap; color: pl1.value > 75 ? Theme.warn : Theme.muted; font.pixelSize: 13
            visible: text !== ""
            text: pl1.value > 75 ? "Above 75 W the fans are held at 50% or higher for safety."
                : pl1.value < 10 ? "The chip can't go much below 8 W under heavy load, and the system will feel slow."
                : pl1.value < app.v.pl1Min ? "Below " + app.v.pl1Min + " W, fans follow the Silent curve. Keep this app running in the tray so the limit survives sleep and charger changes."
                : pl2.value > pl1.value ? "Long heavy loads settle between the sustained and 2-minute limits. For an exact limit, turn boosts back off."
                : pl1.value < app.v.pl3Min ? "The firmware allows short bursts up to " + app.v.pl3Min + " W at this setting." : ""
        }
        RowLayout {
            spacing: 10
            Btn { text: "Apply"; primary: true; enabled: app.v.ready && (page.dirty || app.v.mode !== "custom"); onClicked: backend.applyCustom(pl1.value, pl2.value, pl3.value) }
            Btn { text: "Undo changes"; visible: page.dirty; onClicked: page.load() }
        }
    }
    Card {
        id: auto
        title: "Switch mode with the charger"
        readonly property var a: app.v.autoswitch ?? ({ enabled: false, ac: "", battery: "" })
        readonly property var names: ({ "": "Leave as is", "z13-silent": "Silent", "z13-balanced": "Balanced", "z13-performance": "Performance", "z13-turbo": "Turbo", custom: "Custom (28 W and up)" })
        readonly property var opts: app.v.profiles ?? [""]
        function label(p) { return names[p] ?? p }
        Toggle { label: "Change mode automatically"; checked: auto.a.enabled; onToggled: on => backend.setAutoswitch(on, auto.a.ac, auto.a.battery) }
        RowLayout {
            enabled: auto.a.enabled; opacity: enabled ? 1 : 0.4
            Label2 { text: "When plugged in"; Layout.fillWidth: true }
            Pick { model: auto.opts.map(auto.label); currentIndex: Math.max(0, auto.opts.indexOf(auto.a.ac)); onActivated: i => backend.setAutoswitch(true, auto.opts[i], auto.a.battery) }
        }
        RowLayout {
            enabled: auto.a.enabled; opacity: enabled ? 1 : 0.4
            Label2 { text: "When on battery"; Layout.fillWidth: true }
            Pick { model: auto.opts.map(auto.label); currentIndex: Math.max(0, auto.opts.indexOf(auto.a.battery)); onActivated: i => backend.setAutoswitch(true, auto.a.ac, auto.opts[i]) }
        }
    }
}
