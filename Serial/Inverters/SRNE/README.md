# SRNE (USB UART Modbus RTU)

Direct USB serial to SRNE hybrid inverters (Sungoldpower SPH split-phase,
and other SRNE-labelled single/split/three-phase boxes). Typical adapter is
QinHeng CH340 (`1a86:7523`) → `/dev/ttyUSB0`.

This is **Modbus RTU**, not Voltronic QPIGS. A QPIGS poller on the same
stick is the wrong family.

LAN sibling: the same RTU rides inside EyeBond FC=4 on
[Network/Inverters/EyeBond/SmartESS](../../../Network/Inverters/EyeBond/SmartESS/).
Use this folder when the inverter USB port is attached to the host. Do not
open the UART and the EyeBond TCP session at the same time.

Helpers print payloads. They do not open the serial device.

## Identification

| | |
|--|--|
| OEM | SRNE |
| Proven unit | Sungoldpower SPH10048P split-phase |
| USB | CH340 `1a86:7523` → `/dev/ttyUSB0` |
| UART | **9600 8N1**, exclusive open, DSR/DTR off |
| Slave | **1** |
| Read | function **3** |
| Write | function **6** (print only here) |
| CRC | CRC-16-Modbus, init `0xFFFF`, poly `0xA001`, little-endian on the wire |
| Gap | ~0.35–0.55 s between frames; n=1 in the F-block (do not span E206/E207) |

## Holding-register blocks

| Name | Start | Count | Use |
|------|-------|-------|-----|
| cfg | 256 | 18 | SoC, batt V/A, PV1+PV2 |
| live | 528 | 18 | mode, L1 AC out, load %, inverter °C |
| phase | 554 | 14 | L2 watts / load % |
| e204 | 0xE204 | 2 | output priority + AC-charge limit (E205) |
| e20a | 0xE20A | 2 | max charge A + AC range (E20B) |
| e20f | 0xE20F | 1 | charge priority |
| e01b / e022 / e00b–e00e / … | LCD map | 1 | see below |

cfg (`@256`):

| Off | Scale | Notes |
|-----|-------|--------|
| 0 | 1 | SoC % |
| 1 | /10 | battery V (signed) |
| 2 | /10 | battery A (signed). **+discharge / −charge** on the proven box |
| 7 | /10 | PV1 V |
| 9 | 1 | PV1 W |
| 15 | /10 | PV2 V |
| 17 | 1 | PV2 W |

live (`@528`): mode, L1 watts at off 11, L1 load % at 15, inverter °C /10 at 17.

phase (`@554`): L2 watts at off 8; L2 load % at 12. Total AC out = L1 + L2
from the **same round**.

e204: reg0 output priority (`1` = LINE/UTI, `2` = SBU on the proven box).
reg1 E205 is AC-charge current limit in **0.1 A** (raw `0` = 0.0 A, raw
`400` = 40.0 A).

e20a: reg0 max charge A /10. reg1 E20B AC input range (`0` APL, `1` UPS).

e20f: charge priority.

## LCD program map (SPH)

P05 battery voltages are **12 V-referenced** at 0.1 V. On a 48 V pack,
display volts = `raw * 0.4` (`raw = pack_V / 0.4`). Live batt V at holding
`0x0101` is actual 0.1 V (`raw / 10`). Do not mix the scales.

| LCD | CLI | Reg | Kind | Read TX (slave 1 n=1) | Notes |
|-----|-----|-----|------|-----------------------|-------|
| 01 | `e204` | E204 | enum | `0103e2040001f3b3` | 0 SOL, 1 UTI, 2 SBU. `read e204` is still n=2 |
| 03 | `e20b` | E20B | enum | `0103e20b0001c3b0` | 0 APL, 1 UPS. Do not write unless named |
| 04 | `e01b` | E01B | p05_v | `0103e01b0001c3cd` | battery-to-mains. LCD max often 52 V |
| 05 | `e022` | E022 | p05_v | `0103e022000113c0` | mains-to-battery. Must stay above LCD 04 |
| 06 | `e20f` | E20F | enum | `0103e20f00018271` | charge source |
| 12 | `e00d` | E00D | p05_v | `0103e00d00012209` | delayed over-discharge load-off |
| 14 | `e00c` | E00C | p05_v | `0103e00c000173c9` | under-voltage alarm, no cut-off |
| 15 | `e00e` | E00E | p05_v | `0103e00e0001d209` | immediate cut-off during delay |
| 28 | `e205` | E205 | 0.1 A | `0103e2050001a273` | AC-charge current limit |
| — | `e00b` | E00B | p05_v | `0103e00b0001c208` | over-discharge return (with LCD 12) |
| — | `e203` | E203 | W | `0103e20300014272` | password input; write `0` unlocks when password is 0 |
| — | `e208` | E208 | 0.1 V | `0103e208000133b0` | **AC output voltage, not LCD 04** |
| — | `e209` | E209 | 0.01 Hz | `0103e20900016270` | **output frequency, not LCD 05** |
| — | `e01f` | E01F | SOC % | `0103e01f0001820c` | SBU switch-to-mains SOC; needs BMS |
| — | `e020` | E020 | SOC % | `0103e0200001b200` | SBU switch-to-battery SOC; needs BMS |

`./encode_srne.py lcd` reprints the n=1 table. `./encode_srne.py pack-v 50.0`
prints raw `125`.

Legal P05 order on the proven box: `E00E < E00D < E00B < E00C`, and
`E01B < E00C` and `E01B < E022`. Raise the higher neighbor first on
exception `03`. Exception `0B` is password lock — send `E203=0` first.
SOC writes (`e01f` / `e020` / `e00f`) returned exception `03` without BMS.
`E00E` may clamp about 5 raw (2.0 V pack) below `E00D` even when FC6
echoes the requested value.

Do not write `E208`, `E20B`, `E202` (password set), or `E004` (battery type)
unless the operator names those registers. Changing `E004` can rewrite the
voltage table.

## Proven TX (slave 1)

```text
./encode_srne.py read cfg     # 010301000012c43b
./encode_srne.py read live    # 010302100012c5ba
./encode_srne.py read phase   # 0103022a000ee47e
./encode_srne.py read e204    # 0103e2040002b3b2
./encode_srne.py read e20a    # 0103e20a0002d271
./encode_srne.py read e20f    # 0103e20f00018271
./encode_srne.py read e01b    # 0103e01b0001c3cd
./encode_srne.py read e022    # 0103e022000113c0
./encode_srne.py write e205 0 # 0106e2050000afb3  (print only)
./encode_srne.py write e203 0 # 0106e20300004fb2
./encode_srne.py write e01b 125  # 0106e01b007d0e2c  (raw 125 = 50.0 V pack)
./encode_srne.py lcd
./encode_srne.py self-test
```

Wire-captured FC6 fixtures (print only; raw values):

| Write | TX |
|-------|-----|
| E203=0 | `0106e20300004fb2` |
| E204=2 (SBU) | `0106e20400027fb2` |
| E205=200 (20.0 A) | `0106e20500c8ae25` |
| E00B=126 (50.4 V pack) | `0106e00b007e4fe8` |
| E00C=128 (51.2 V pack) | `0106e00c00807fa9` |
| E00D=120 (48.0 V pack) | `0106e00d00782feb` |
| E00E=118 (echo; stored 115) | `0106e00e00765e2f` |
| E01B=125 (50.0 V pack) | `0106e01b007d0e2c` |

FC6 writes are not sent by this helper. Do not write E208/E20B unless the
operator names those registers. Inter-frame gap ~0.35 s on the proven UART.

## Notes

- Own hardware / own USB only.
- Host `stty` may show 9600 but stay in cooked mode (`icanon`/`echo`); use a
  raw exclusive serial open for RTU.
- Do not commit site IPs, collector serials, or APKs.
