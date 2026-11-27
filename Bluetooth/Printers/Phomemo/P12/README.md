# Phomemo P12 (Bluetooth SPP)

12 mm 203 dpi thermal / thermal-transfer tape printer with a built-in
cutter. Official Android app is **Print Master**
(`com.project.aimotech.printmaster` 5.24.1). The printer class is
`com.project.aimotech.printer.P12Printer` extending `P1000Printer`.

Print Master HOME list and [phomemo.com/pages/drivers](https://phomemo.com/pages/drivers)
name this SKU. Pair **in the app**, not in phone Bluetooth settings.

Helpers print payloads. They do not scan, GATT-connect, or open
RFCOMM. Frames are **unproven on a live P12 this session**.

This APK's connect path is **classic SPP**, not GATT. Dual-mode BLE
ads show `0000af30` plus HID `00001812`; SPP `00001101` is absent from
ads until SDP. Do not invent `FFE0`. Do not `ble_connect` the HID
ad. LAN IPP / phone web upload (PC holds the RFCOMM socket):
[label-bridge](../../label-bridge/). Native CUPS:
[cups](cups/) (`printer-driver-phomemo`, `phomemo://`).

## Identification

| Field | Value |
|-------|--------|
| Brand | Phomemo |
| Model | P12 (Print Master HOME tape) |
| FCC ID | [`2ASRB-12P`](https://fcc.report/FCC-ID/2ASRB-12P) |
| FCC grantee | Zhuhai Quin Technology Co., Ltd. |
| FCC series | P12, P12N, P12S, P13, P10, P12DN, P12D, P12L, P12C, P12CN, P14, P12A, P12SN, CP-P12, 12P |
| Hardware | Q245_A (DefaultPrinter.json sn Q245) |
| BT | 5.3 GFSK |
| App | Print Master `com.project.aimotech.printmaster` 5.24.1 |
| Class | `P12Printer` extends `P1000Printer` |
| Printhead | 96 dots / 12 mm (`P12Printer.q()` = 1.0f) |
| Catalog | DefaultPrinter.json series P12 / P12Pro; `pcIsEnabled` false |
| BLE ads | name `P12`, class `0x00100680`, mfr `0x7262`, unpaired |

TSPL ASCII in the same APK is a different family. This folder is the
P12 `GS v 0` path. Do not send NIIMBOT `55 55` XOR or Nelko
`SIZE`/`GAP` TSPL here.

Sibling SPP unit with a **different** handshake and feed:
[Aimotech D30](../../Aimotech/D30/) (`D30Printer`, `ESC d 23`,
img2Nv invert=true). Do not copy that print sequence onto P12.

## Bluetooth

Print Master `BluetoothKit.m` constructs `BluetoothSPP`. Discovery is
classic `startDiscovery` / `ACTION_FOUND`.

| | UUID | Role |
|--|------|------|
| RFCOMM SPP | `00001101-0000-1000-8000-00805f9b34fb` | default socket |

Writes go `QueueBluetooth` → `BluetoothKit.B` → `BluetoothSPP.k`.
Keep the printer unpaired; a raw RFCOMM socket does not need a pair.

## Frames

After connect (`P12Printer.g1`, InsGet `r/e/f/c/g`):

```
1F 11 38
1F 11 11
1F 11 12
1F 11 09
1F 11 13
```

Print (`P12Printer.k1`): rotate 180°, `XNvUtil.img2Nv(bitmap, 128, false)`
(top-left to bottom-right; dark is red `< 128`; first pixel is MSB),
then:

```
1B 40          ESC @
1D 76 30 00    GS v 0 m=0  + xL xH yL yH + 1bpp payload
```

once per copy. **No `ESC d`.** Do not send `P1000Printer.M` (`1B 64 02`)
or D30 `ESC d 23`.

## Encoder

Print-only helper. No scan, no GATT, no socket.

```
./encode_phomemo.py self-test
./encode_phomemo.py handshake
./encode_phomemo.py print-seq --width-bytes 12 --height 1
./encode_phomemo.py devices --list
./encode_phomemo.py devices match P12
```

## CUPS

[cups](cups/) is `printer-driver-phomemo`. URI `phomemo://` dash-MAC.
Backend mode 0700. Last-seen `/var/cache/cups/phomemo.devices` writes
only when live BlueZ returned names. Setup helper sets Description
and `printer-error-policy=retry-job`. Host packages stay at the
installed revision until a named `dpkg -i`.

## Do not

- Commit APKs, live MACs, or `.deb` builds.
- `bluetoothctl pair`.
- Invent GATT `FFE0`.
- Send TSPL or D30 `ESC d 23`.
- Treat live RFCOMM as proven until a job ejects.
