# CUPS driver for Phomemo P12 (Print Master)

Package name **printer-driver-phomemo**. Userspace backend + filter +
PPD/drv. The backend opens **RFCOMM channel 1**, sends the Print Master
handshake (`1F 11 38` / `11` / `12` / `09` / `13`), then writes `ESC @`
+ `GS v 0`. Same framing as `encode_phomemo.py`. **No `ESC d`.**

This is the native CUPS path. The label-bridge IPP server on :8631 is
a phone/LAN path and is not this driver. This is not a Windows WHQL
or kernel module. Do not send Nelko `SIZE`/`GAP` TSPL here. Do not
invent GATT `FFE0`. Do not send D30 `ESC d 23`.

URI: `phomemo://AA-BB-CC-DD-EE-FF` (dash-separated MAC). CUPS treats
colons in the host as a port, so `lpadmin` rejects colon-form URIs.
The backend still parses colon, dash, and 12-hex forms; RFCOMM uses
colon MACs. Do not put a live MAC in the pack. Match BLE name **P12**
/ P12 PRO / FCC `2ASRB-12P` series. Do not offer a D30 or Nelko P21
this URI.

Frames are recovered from Print Master 5.24.1 `P12Printer`. **Live
P12 eject is unproven** in this pack revision.

## Who does what

| Step | Who | Interface |
|------|-----|-----------|
| Install the driver | root, once | `dpkg -i`, `make install`, or rpm |
| Add the queue | `lpadmin` group | CUPS web, GNOME, KDE, system-config-printer, `lpadmin`, `phomemo-setup-printer` |
| Print | anyone CUPS allows to print | `lp`, `lpr`, Print dialogs |

The backend installs mode **0700** owned by root so cupsd runs it as
root. Job submitters do not need `sudo` and do not need the
`bluetooth` group. On Debian the default cupsd policy allows local
`lp` / `lpr` for Create-Job/Print-Job. `cups-files.conf` `SystemGroup
root lpadmin` is for adding printers, not for printing.

Keep the printer **unpaired** in bluetoothctl. A raw RFCOMM socket
does not need a pair.

## Files

| File | Installs as |
|------|-------------|
| `backend-phomemo` | `/usr/lib/cups/backend/phomemo` (mode **0700**, owner root) |
| `rastertophomemo.py` | `/usr/lib/cups/filter/rastertophomemo` (mode 0755) |
| `phomemo_bt.py` | `/usr/share/printer-driver-phomemo/phomemo_bt.py` |
| `encode_phomemo.py` | `/usr/share/printer-driver-phomemo/encode_phomemo.py` |
| `phomemo.drv` | `/usr/share/cups/drv/phomemo.drv` (`lpinfo -m` → `drv:///phomemo.drv/phomemop12.ppd`) |
| `Phomemo_P12.ppd` | `/usr/share/ppd/phomemo/Phomemo_P12.ppd` |
| `phomemo-setup-printer` | `/usr/bin/phomemo-setup-printer` |
| `printer-driver-phomemo.ppd-updater` | `/usr/share/cups/ppd-updaters/` |

Filter needs Python 3 and Pillow (`python3-pil`). Backend is stdlib
(`AF_BLUETOOTH`). PDF: `poppler-utils` (`pdftoppm`) or `pypdfium2`.
Do not ship a global `mime.convs` that would steal PNG/raster jobs
from other printers; filters bind through the PPD/`drv` only.

## Install the driver (root, once)

From this directory:

```
make check
make deb
sudo dpkg -i printer-driver-phomemo_0.3.7_all.deb
sudo apt-get install -f
```

Generic prefix:

```
sudo make install PREFIX=/usr
```

RPM spec: `rpm/printer-driver-phomemo.spec` (`python3-pillow` on Fedora).

Debian Depends: `cups` `python3-pil`. Recommends: `bluez`
`poppler-utils`. Suggests: `cups-bsd` `system-config-printer`.

The `.deb` is a **build artifact**. Commit `debian/` source, the
Makefile, drv, PPD, backend, filter, and setup helper. Do not commit
`*.deb`.

After install, `lpinfo -m` lists `drv:///phomemo.drv/phomemop12.ppd`.
Power the P12; `lpinfo -v` lists `phomemo://` for BlueZ names in the
P12 family (never d30/p21 or ogrphy/jbd). After a successful
discover, the backend writes `/var/cache/cups/phomemo.devices` so
`lpinfo -v` still lists that printer when it is off.

## Add the queue (lpadmin, once)

The CUPS dest is what KDE System Settings → Printers shows. It stays
when the P12 is powered off. **Add Printer** is live Get-Devices; that
list is empty until BlueZ has seen the printer this boot (or the
last-seen cache exists). Prefer the setup helper, including while the
printer is off:

```
phomemo-setup-printer --list
phomemo-setup-printer
phomemo-setup-printer --mac 01:23:45:67:89:AB
```

```
lpadmin -p PhomemoP12 -E -v phomemo://01-23-45-67-89-AB \
  -m drv:///phomemo.drv/phomemop12.ppd \
  -D PhomemoP12 -o printer-error-policy=retry-job
```

`retry-job` keeps jobs in the queue until the printer is back.
Description (`-D`) is the title in KDE's printer list.

Common UIs (same driver, same backend):

- CUPS web: http://localhost:631/admin → Add Printer
- GNOME Settings → Printers
- KDE System Settings → Printers (the queue list, not Add Printer)
- `system-config-printer`

Pick the discovered `phomemo://` device (or type the URI) and the
**Phomemo P12 Print Master SPP** driver. KDE 6.7's Add Printer
connection page has no `phomemo` scheme; if that UI says the feature
is not available, use `phomemo-setup-printer` then reopen System
Settings. The list title is Description (for example **P12 Print
Master SPP**), not only the queue name.

## Print (LPR permissions, no root)

```
lp -d PhomemoP12 photo.png
lpr -P PhomemoP12 photo.png
```

Media is 12×40 mm at 203 dpi (96×320 dots on a 12 mm head). The filter
contain-fits the page onto one label, rotates 180°, then packs
img2Nv invert=false (top-left to bottom-right).

## Dry-run from the pack (no root)

```
make check
./rastertophomemo.py 1 user title 1 '' /path/to/label.png > /tmp/p12-cups.bin
./phomemo-setup-printer --list
./phomemo-setup-printer --dry-run --mac 01:23:45:67:89:AB
```

`DEVICE_URI=phomemo://01-23-45-67-89-AB ./backend-phomemo 1 user title 1 '' /tmp/p12-cups.bin`
sends that job. Ask before a live send; the backend writes RFCOMM.

## Checks

```
make check
./phomemo_bt.py self-test
./rastertophomemo.py self-test
./backend-phomemo self-test
../encode_phomemo.py self-test
```

## Troubleshooting

CUPS ignores a world-executable backend. Keep `phomemo` mode 0700.

`lpadmin` rejects colon MACs as a port. Advertise dash hosts
(`phomemo://AA-BB-CC-DD-EE-FF`). The backend still parses colon, dash,
and 12-hex forms.

If Add Printer shows no `phomemo://` device, the printer is off and
there is no last-seen cache yet, BlueZ has not seen it this boot, or
the name is not in the P12 family. Pass `--mac` to
`phomemo-setup-printer`. Discovery never prints the placeholder MAC.
The backend (root) also reads `/var/lib/bluetooth` and
`/var/cache/cups/phomemo.devices` when those paths are listable.

If jobs fail after packaging, check `/var/log/cups/error_log`. An
AppArmor `cupsd` profile that blocks Bluetooth may need a local
exception. Do not `bluetoothctl pair`. Do not TSPL this printer. Do
not TSPL OGRPHY.
