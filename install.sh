#!/bin/bash
# Install Z13 Command for the current user, without root:   ./install.sh
# Packagers: ./install.sh --package DESTDIR   (stages into DESTDIR/usr, no checks)
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

copy_files() { # root, value for Exec=
    install -d "$1/lib/z13-command/qml"
    install -m644 backend.py desktop.py hardware.py sensors.py icon.svg "$1/lib/z13-command/"
    install -m755 main.py "$1/lib/z13-command/"
    install -m644 qml/*.qml qml/qmldir "$1/lib/z13-command/qml/"
    install -d "$1/bin"
    ln -sfn ../lib/z13-command/main.py "$1/bin/z13-command"
    install -Dm644 icon.svg "$1/share/icons/hicolor/scalable/apps/z13-command.svg"
    install -Dm644 z13-command.desktop "$1/share/applications/z13-command.desktop"
    sed -i "s|^Exec=.*|Exec=$2|" "$1/share/applications/z13-command.desktop"
}

if [[ ${1:-} == --package ]]; then
    copy_files "${2:?usage: install.sh --package DESTDIR}/usr" z13-command
    exit
fi
if [[ $EUID == 0 ]]; then
    echo "Run this as your normal user, not root." >&2
    exit 1
fi

ask() { # question; default no, and no when not interactive
    [[ -t 0 ]] || return 1
    local reply
    read -rp "$1 [y/N] " reply
    [[ $reply == [yY]* ]]
}

# Required parts: what to show, and the Arch package that provides it.
find_missing() {
    missing=() packages=()
    command -v z13ctl >/dev/null || { missing+=("z13ctl       https://github.com/dahui/z13ctl"); packages+=(z13ctl-bin); }
    /usr/bin/python3 -c 'import PySide6.QtQuick, PySide6.QtDBus, PySide6.QtWidgets' 2>/dev/null ||
        { missing+=("PySide6      for /usr/bin/python3"); packages+=(pyside6); }
    compgen -G '/usr/lib*/qt6/qml/org/kde/layershell/qmldir' >/dev/null || compgen -G '/usr/lib/*/qt6/qml/org/kde/layershell/qmldir' >/dev/null ||
        { missing+=("LayerShellQt QML module"); packages+=(layer-shell-qt); }
}

# paru and yay can also install from the AUR; plain pacman can't.
helper=
if command -v pacman >/dev/null; then
    for h in paru yay; do command -v $h >/dev/null && { helper=$h; break; }; done
fi

find_missing
if ((${#missing[@]})); then
    echo "Z13 Command needs these, and they aren't installed:"
    printf '  %s\n' "${missing[@]}"
    if [[ -n $helper ]] && ask "Install them now with $helper (${packages[*]})?"; then
        "$helper" -S --needed "${packages[@]}" || true
        find_missing
    fi
    if ((${#missing[@]})); then
        echo "Still missing, so nothing was installed. Install these, then run this again:"
        printf '  %s\n' "${missing[@]}"
        exit 1
    fi
fi

has_driver() { modinfo ryzen_smu >/dev/null 2>&1; }
without_driver() {
    cat <<'END'
Continuing without ryzen_smu. These parts of the app won't work:
  - real-time temperature of each CPU core
  - real-time voltage of each CPU core, and graphics voltage
  - the sustained power reading and the power limits the chip is really using
  - Dashboard core bars colored by each core's own temperature (they use the whole CPU's instead)
Overall temperatures, fans, power modes and everything else still work.
To add it later, install ryzen_smu and restart: https://github.com/amkillam/ryzen_smu (AUR: ryzen_smu-dkms-git)
END
}
# The app knows this driver's data only on Strix Halo (family 26, model 112).
if grep -qE '^cpu family\s*: 26$' /proc/cpuinfo && grep -qE '^model\s*: 112$' /proc/cpuinfo && ! has_driver; then
    echo
    echo "The ryzen_smu driver adds live temperature and voltage for each CPU core."
    echo "It is a separate open-source kernel driver, rebuilt automatically after kernel updates."
    if [[ -n $helper ]]; then
        driver=(ryzen_smu-dkms-git)
        # It is built for every installed kernel, which needs that kernel's headers.
        for k in /usr/lib/modules/*/pkgbase; do
            [[ -e $k && ! -e ${k%/pkgbase}/build/Makefile ]] && driver+=("$(<"$k")-headers")
        done
        echo "If you decline, some parts of the app won't work, such as real-time core temperatures."
        if ask "Install it now with $helper (${driver[*]})?"; then
            "$helper" -S --needed "${driver[@]}" || true
            if has_driver; then
                sudo modprobe ryzen_smu || echo "The driver is installed but didn't load. Restart to try again."
            else
                echo "The driver couldn't be installed."
                without_driver
            fi
        else
            without_driver
        fi
    else
        without_driver
    fi
    echo
fi

board=$(cat /sys/class/dmi/id/board_name 2>/dev/null || echo unknown)
[[ $board == GZ302* ]] || echo "Note: this was tested only on the 2025 Flow Z13 (GZ302). Yours is $board, so controls start turned off."

copy_files "$HOME/.local" "$HOME/.local/bin/z13-command"
echo "Installed. Open Z13 Command from the application menu."

systemctl --user is-active --quiet z13ctl.socket || systemctl --user is-active --quiet z13ctl.service ||
    echo "The z13ctl service isn't running. Set it up with: sudo z13ctl setup && systemctl --user enable --now z13ctl.socket z13ctl.service"

if systemctl --user is-active --quiet z13gui.service || [[ $(systemctl --user is-enabled z13gui.service 2>/dev/null) == enabled ]]; then
    echo "z13gui is set to run in the background. It opens on the side button too, so both would appear."
    if ask "Stop z13gui from running in the background?"; then
        systemctl --user mask --now z13gui.service
        echo "To undo: systemctl --user unmask z13gui.service"
    fi
fi

autostart="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/z13-command.desktop"
if [[ ! -e $autostart ]] && ask "Start in the tray at login? The side button needs this."; then
    install -Dm644 z13-command.desktop "$autostart"
    sed -i "s|^Exec=.*|Exec=$HOME/.local/bin/z13-command --tray|" "$autostart"
fi
