# Z13 Command

A control panel for the 2025 ASUS ROG Flow Z13 (GZ302) on Linux: power modes, fan curves,
lighting, brightness, sound, battery and live monitoring, with a quick controls flyout on the side
button that also switches Wi-Fi, Bluetooth, airplane mode, the microphone and the touchpad.

![Dashboard](docs/dashboard.png)

| Quick controls | Fan curves |
|---|---|
| ![Flyout](docs/flyout.png) | ![Fans](docs/fans.png) |

Unofficial. Not affiliated with or endorsed by ASUS. It changes power limits and fan behavior;
use it at your own risk.

## Requirements

- 2025 ROG Flow Z13 with 32, 64 or 128 GB. Only the 64 GB GZ302EA was tested on real hardware;
  the memory page was also tested against simulated 32 and 128 GB tablets. On other devices,
  controls stay off until you confirm.
- KDE Plasma on Wayland. Other desktops are untested.
- [z13ctl](https://github.com/dahui/z13ctl), with its service running. Tested with 1.4.5.
- [ryzen_smu](https://github.com/amkillam/ryzen_smu) for the temperature and voltage of each CPU core.
  The app runs without it.
- PySide6, the LayerShellQt QML module and Open Sans.
- Optional: `plasma-keyboard`, chosen in System Settings under Virtual Keyboard, for the
  on-screen keyboard button.

## Install

**Any distribution, for your user only:**

```sh
./install.sh
```

On Arch-based systems with `paru` or `yay`, it offers to install whatever is missing. Elsewhere it
lists what you need. It asks before stopping z13gui or starting at login. Remove the app with
`./uninstall.sh`, which leaves those other packages in place.

It also offers the `ryzen_smu` driver. You can decline and still use the app, but these parts won't
work without it:

- Real-time temperature and voltage of each CPU core, and graphics voltage
- The sustained power reading and the power limits the chip is really using
- Dashboard core bars colored by each core's own temperature. They use the whole CPU's instead.

**Arch package:** in the `packaging` folder, run `paru -Bi .`, which also installs `z13ctl` and
`ryzen_smu` from the AUR. Plain `makepkg -si` can't do that, so install `z13ctl-bin` and
`ryzen_smu-dkms-git` first. The driver also needs the headers package for your kernel. The package
always includes the driver; to go without it, use `install.sh`.

The side button works while the app is running. Turn on **Device > Start in the tray at login**
to keep it available. If z13gui is installed it opens on the same button; stop it with
`systemctl --user mask --now z13gui`.

## Update

**Device > About > Check for updates** compares your version with the latest GitHub release. It only
checks when you press it, and doesn't install anything. To update, run this in your copy of the
project, then quit the app from its tray icon and open it again:

```sh
git pull && ./install.sh
```

For the Arch package, run `git pull`, then `makepkg -si` in `packaging` again.

## Power modes

| Mode | Sustained limit | Applied through |
|---|---|---|
| Silent | 35 W | z13ctl profile `z13-silent` |
| Balanced | 40 W | z13ctl profile `z13-balanced` |
| Performance | 45 W | z13ctl profile `z13-performance` |
| Turbo | 60 W, or 50 W on USB-C power | z13ctl profile `z13-turbo` |
| Custom, 28 to 80 W | Yours | z13ctl profile `custom` |
| Custom, 5 to 27 W | Yours | Firmware `quiet` profile and direct `asus-nb-wmi` writes |

- Turbo is lower on USB-C because 60 W drained the battery on a 90 W dock.
- z13ctl can't go below 28 W, because the kernel's `asus-armoury` interface refuses it. For lower
  limits this app writes the older interface itself, and restores the limit after a charger
  change or resume, so it has to stay running. Custom below 28 W has its own fan curve; with
  automatic fans it follows the Silent curve, which stops the fans while the chip is cool.
- A fan curve of your own keeps the fans turning at about 3,400 RPM even at 0%. Only automatic
  fans can stop. The curve's first point covers every lower temperature, because the fan
  controller otherwise holds whatever speed the fans had.
- Above 75 W, z13ctl keeps the fans at 50% or more, rising to 100% at 80 °C. A slower fan curve is
  raised to that, and applies as drawn again at 75 W or less.
- With boosts above the sustained limit, long loads settle between the two.

## Video memory

![Memory](docs/memory.png)

The Memory page shows how memory is split between the system and graphics, and asks the BIOS for
another split on the next restart. It uses the amdgpu driver's `uma/carveout` file and needs your
password.

- Sizes come from the BIOS's own list, so they differ between the 32, 64 and 128 GB tablets.
- That list can be shorter than the BIOS setup menu. On the 64 GB tablet it stops at 32 GB, although
  setup offers 48 GB. If you leave a size that isn't listed, only BIOS setup can bring it back.
- Sizes that would leave the system less than 8 GB are hidden.
- To see the list on your tablet: `cat /sys/class/drm/card*/device/uma/carveout_options`

## Sensors

![Sensors](docs/sensors.png)

The Sensors page lists every reading Linux offers, grouped by component, with the lowest, highest
and average of each. It shows whatever your device has, so the list differs between models.

- Recording starts when you first open the page. It pauses while the main window is hidden.
- **Reset** starts every column over. Clicking **Lowest**, **Highest** or **Average** resets that
  column for one component.
- Linux itself doesn't report the temperature or voltage of each CPU core on this chip. They come from
  the [ryzen_smu](https://github.com/amkillam/ryzen_smu) kernel driver, which this app only reads.
  Without it the rest of the page still works, and the core bars on the Dashboard take their color
  from the CPU's overall temperature instead of each core's. The layout of its data comes from
  [RyzenAdj](https://github.com/FlyGoat/RyzenAdj) and was checked on the 16-core chip only.

## Interface size

The app follows your system's display scaling. To make it larger or smaller than that, use
**Device > App > Interface size** (75% to 200%), or Ctrl and +, - or 0. It applies to the quick
controls too. Pages rearrange to fit narrow windows and portrait screens, and a size too large for
the window is reduced to fit.

## Desktop controls

- Brightness uses Plasma, sound and microphone use PipeWire (`wpctl`), Wi-Fi uses NetworkManager
  (`nmcli`), and Bluetooth uses BlueZ. A control is grayed out if its service is missing.
- Airplane mode turns Wi-Fi and Bluetooth off, then brings back the ones that were on.
- Plasma remembers a touchpad that is turned off, even after a restart. Turn it back on with the
  touchscreen, or in System Settings.

## Development

- `tests/install_test.py`: runs the installer with stand-in commands. Installs nothing.
- `tests/ui_test.py`: clicks through the interface with a fake z13ctl. Safe anywhere.
- `tests/hardware_test.py`: tests every control on a real Z13, then restores your settings.
  Loads the CPU for about a minute.
- `tests/tray_test.py`: checks that the app keeps running when it starts before the system tray.
- `tests/desktop_test.py`: changes brightness, sound, radios and the touchpad for real, then puts
  them back. Wi-Fi and Bluetooth drop for a few seconds.
- `tests/shots.py OUTDIR`: saves a picture of each page. Changes nothing.

Settings are stored in `~/.config/z13-command/settings.json`.

## License

[Apache 2.0](LICENSE)
