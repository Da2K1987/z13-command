#!/bin/bash
# Remove a per-user install made by install.sh. Settings and z13ctl are kept.
set -euo pipefail
config="${XDG_CONFIG_HOME:-$HOME/.config}"
rm -rf "$HOME/.local/lib/z13-command"
rm -f "$HOME/.local/bin/z13-command" \
      "$HOME/.local/share/applications/z13-command.desktop" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/z13-command.svg" \
      "$config/autostart/z13-command.desktop"
echo "Z13 Command is removed. If it's still in the tray, quit it there."
[[ -d $config/z13-command ]] && echo "Settings are still in $config/z13-command; delete that folder to remove them."
[[ $(readlink "$config/systemd/user/z13gui.service" 2>/dev/null) == /dev/null ]] &&
    echo "To let z13gui run again: systemctl --user unmask z13gui.service"
exit 0
