#!/usr/bin/env python3
"""Encode/decode SRNE Modbus RTU on USB UART (no EyeBond wrap).

Slave 1, function 3 reads, function 6 single-register writes. CRC-16-Modbus
(init 0xFFFF, poly 0xA001, CRC little-endian on the wire). Default UART
9600 8N1. Typical USB-UART is QinHeng CH340 (1a86:7523) → /dev/ttyUSB0.

Same inner RTU as the EyeBond FC=4 tunnel under Network/Inverters/EyeBond.
This helper prints the unwrapped frames.

Example:
    ./encode_srne.py read cfg
    ./encode_srne.py read e01b
    ./encode_srne.py write e01b 125
    ./encode_srne.py lcd
    ./encode_srne.py pack-v 50.0
    ./encode_srne.py parse 010302040027021e...
    ./encode_srne.py self-test
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from typing import NamedTuple

RTU_SLAVE = 1

SRNE_CFG_START = 256
SRNE_CFG_N = 18
SRNE_LIVE_START = 528
SRNE_LIVE_N = 18
SRNE_PHASE_START = 554
SRNE_PHASE_N = 14

# P05 battery voltages are 12 V-referenced at 0.1 V. On a 48 V pack the
# displayed volts are raw * 0.4 (raw = pack_V / 0.4). Live batt V at
# holding 0x0101 is actual 0.1 V (raw / 10). Do not mix the scales.


class LcdItem(NamedTuple):
    name: str
    reg: int
    lcd: str | None
    kind: str
    note: str
    writable: bool


# SPH / ABP-class LCD program numbers recovered on a split-phase SPH10048P
# (2026-10-21 / 2026-11-28). LCD 61/62 SOC are ABP-class and need BMS.
LCD_ITEMS: tuple[LcdItem, ...] = (
    LcdItem(
        "e204",
        0xE204,
        "01",
        "enum",
        "output priority 0 SOL 1 UTI 2 SBU",
        True,
    ),
    LcdItem(
        "e20b",
        0xE20B,
        "03",
        "enum",
        "AC input range 0 APL 1 UPS; do not write unless named",
        True,
    ),
    LcdItem(
        "e01b",
        0xE01B,
        "04",
        "p05_v",
        "battery-to-mains BatSwitchDcVolt",
        True,
    ),
    LcdItem(
        "e022",
        0xE022,
        "05",
        "p05_v",
        "mains-to-battery BattVoltSwToInv",
        True,
    ),
    LcdItem(
        "e20f",
        0xE20F,
        "06",
        "enum",
        "charge source 0 PV 1 AC 2 hybrid 3 PV-only",
        True,
    ),
    LcdItem(
        "e00d",
        0xE00D,
        "12",
        "p05_v",
        "over-discharge cutoff (delayed load-off)",
        True,
    ),
    LcdItem(
        "e00c",
        0xE00C,
        "14",
        "p05_v",
        "under-voltage alarm (no cut-off)",
        True,
    ),
    LcdItem(
        "e00e",
        0xE00E,
        "15",
        "p05_v",
        "discharge limit (immediate cut-off during delay)",
        True,
    ),
    LcdItem(
        "e205",
        0xE205,
        "28",
        "current_a",
        "AC-charge current limit 0.1 A",
        True,
    ),
    LcdItem(
        "e00b",
        0xE00B,
        None,
        "p05_v",
        "over-discharge return (pairs with LCD 12)",
        True,
    ),
    LcdItem(
        "e203",
        0xE203,
        None,
        "password",
        "password input; 0 unlocks when the unit password is 0",
        True,
    ),
    LcdItem(
        "e208",
        0xE208,
        None,
        "ac_v",
        "AC output voltage 0.1 V; NOT LCD 04; do not write unless named",
        False,
    ),
    LcdItem(
        "e209",
        0xE209,
        None,
        "hz",
        "AC output frequency 0.01 Hz; NOT LCD 05",
        False,
    ),
    LcdItem(
        "e01f",
        0xE01F,
        None,
        "soc",
        "SBU switch-to-mains SOC; LCD 61 on some ABP-class; needs BMS",
        True,
    ),
    LcdItem(
        "e020",
        0xE020,
        None,
        "soc",
        "SBU switch-to-battery SOC; LCD 62 on some ABP-class; needs BMS",
        True,
    ),
)

READ_BLOCKS = {
    "cfg": (SRNE_CFG_START, SRNE_CFG_N),
    "live": (SRNE_LIVE_START, SRNE_LIVE_N),
    "phase": (SRNE_PHASE_START, SRNE_PHASE_N),
    "e204": (0xE204, 2),
    "e20a": (0xE20A, 2),
    "e20f": (0xE20F, 1),
}
for _item in LCD_ITEMS:
    READ_BLOCKS.setdefault(_item.name, (_item.reg, 1))

WRITE_REGS = {
    "e205": 0xE205,  # AC-charge current limit, 0.1 A units
    "e204": 0xE204,  # output priority
    "e20a": 0xE20A,  # max charge A, 0.1 A units
    "e20b": 0xE20B,  # AC input range
    "e20f": 0xE20F,  # charge priority
}
for _item in LCD_ITEMS:
    if _item.writable:
        WRITE_REGS.setdefault(_item.name, _item.reg)

# Proven TX on a split-phase SRNE UART, 2026-10-21 / 2026-11-28.
PROVEN_CFG = bytes.fromhex("010301000012c43b")
PROVEN_LIVE = bytes.fromhex("010302100012c5ba")
PROVEN_PHASE = bytes.fromhex("0103022a000ee47e")
PROVEN_E204 = bytes.fromhex("0103e2040002b3b2")
PROVEN_E20A = bytes.fromhex("0103e20a0002d271")
PROVEN_E20F = bytes.fromhex("0103e20f00018271")
PROVEN_E205_ZERO = bytes.fromhex("0106e2050000afb3")

# n=1 LCD / P05 reads captured on the wire (slave 1).
PROVEN_LCD_READ = {
    0xE00B: bytes.fromhex("0103e00b0001c208"),
    0xE00C: bytes.fromhex("0103e00c000173c9"),
    0xE00D: bytes.fromhex("0103e00d00012209"),
    0xE00E: bytes.fromhex("0103e00e0001d209"),
    0xE01B: bytes.fromhex("0103e01b0001c3cd"),
    0xE022: bytes.fromhex("0103e022000113c0"),
    0xE204: bytes.fromhex("0103e2040001f3b3"),
    0xE208: bytes.fromhex("0103e208000133b0"),
    0xE209: bytes.fromhex("0103e20900016270"),
}

# FC6 echoes captured on the wire. Values are encoding fixtures (raw).
PROVEN_LCD_WRITE = {
    (0xE203, 0): bytes.fromhex("0106e20300004fb2"),
    (0xE204, 2): bytes.fromhex("0106e20400027fb2"),
    (0xE205, 200): bytes.fromhex("0106e20500c8ae25"),
    (0xE00B, 126): bytes.fromhex("0106e00b007e4fe8"),
    (0xE00C, 128): bytes.fromhex("0106e00c00807fa9"),
    (0xE00D, 120): bytes.fromhex("0106e00d00782feb"),
    (0xE00E, 118): bytes.fromhex("0106e00e00765e2f"),
    (0xE01B, 125): bytes.fromhex("0106e01b007d0e2c"),
}


def _hex(data: bytes) -> str:
    return data.hex()


def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc & 0xFFFF


def rtu_read_holding(start: int, qty: int, *, slave: int = RTU_SLAVE) -> bytes:
    body = bytes(
        (
            slave,
            3,
            (start >> 8) & 0xFF,
            start & 0xFF,
            (qty >> 8) & 0xFF,
            qty & 0xFF,
        )
    )
    crc = crc16_modbus(body)
    return body + bytes((crc & 0xFF, (crc >> 8) & 0xFF))


def rtu_write_single(reg: int, value: int, *, slave: int = RTU_SLAVE) -> bytes:
    if value < 0 or value > 0xFFFF:
        raise ValueError("value must be 0..65535 (raw register)")
    body = bytes(
        (
            slave,
            6,
            (reg >> 8) & 0xFF,
            reg & 0xFF,
            (value >> 8) & 0xFF,
            value & 0xFF,
        )
    )
    crc = crc16_modbus(body)
    return body + bytes((crc & 0xFF, (crc >> 8) & 0xFF))


def srne_read(block: str, *, slave: int = RTU_SLAVE) -> bytes:
    start, qty = READ_BLOCKS[block]
    return rtu_read_holding(start, qty, slave=slave)


def srne_write(name: str, value: int, *, slave: int = RTU_SLAVE) -> bytes:
    return rtu_write_single(WRITE_REGS[name], value, slave=slave)


def pack48_from_raw(raw: int) -> float:
    """P05 12 V-scale raw → 48 V pack volts."""
    return raw * 0.4


def raw_from_pack48(volts: float) -> int:
    """48 V pack volts → P05 12 V-scale raw."""
    return round(volts / 0.4)


def _s16(value: int) -> int:
    return value - 65536 if value >= 32768 else value


def parse_rtu(raw: bytes) -> dict[str, object]:
    data = raw
    if len(data) < 5:
        raise ValueError("short RTU")
    slave, fn = data[0], data[1]
    if fn & 0x80:
        return {
            "exception": True,
            "slave": slave,
            "fn": fn,
            "code": data[2] if len(data) > 2 else None,
        }
    if fn in (3, 4):
        byte_count = data[2]
        need = 3 + byte_count + 2
        if need > len(data) or byte_count & 1:
            raise ValueError("bad RTU length")
        payload = data[: 3 + byte_count]
        regs = [
            (data[3 + i * 2] << 8) | data[4 + i * 2] for i in range(byte_count // 2)
        ]
    elif fn == 6:
        need = 8
        if len(data) < need:
            raise ValueError("short FC6 echo")
        payload = data[:6]
        regs = [(data[2] << 8) | data[3], (data[4] << 8) | data[5]]
    else:
        raise ValueError(f"unexpected RTU fn {fn}")
    expect = crc16_modbus(payload)
    got = data[len(payload)] | (data[len(payload) + 1] << 8)
    if expect != got:
        raise ValueError(f"rtu crc fail expect={expect:04x} got={got:04x}")
    return {
        "exception": False,
        "slave": slave,
        "fn": fn,
        "regs": regs,
    }


def decode_cfg(regs: Sequence[int]) -> dict[str, float | int]:
    if len(regs) < 18:
        raise ValueError("cfg needs 18 registers")
    batt_a = _s16(regs[2]) / 10.0
    return {
        "soc": float(regs[0]),
        "batt_v": _s16(regs[1]) / 10.0,
        "batt_a": batt_a,
        "chg_a": -batt_a if batt_a <= -0.05 else 0.0,
        "dsg_a": batt_a if batt_a >= 0.05 else 0.0,
        "pv1_v": _s16(regs[7]) / 10.0,
        "pv1_w": float(_s16(regs[9])),
        "pv2_v": _s16(regs[15]) / 10.0,
        "pv2_w": float(_s16(regs[17])),
    }


def decode_live(regs: Sequence[int]) -> dict[str, float | int]:
    if len(regs) < 18:
        raise ValueError("live needs 18 registers")
    return {
        "mode": int(regs[0]),
        "ac_out_w_l1": float(_s16(regs[11])),
        "load_pct_l1": float(regs[15]),
        "inv_c": _s16(regs[17]) / 10.0,
    }


def decode_phase(regs: Sequence[int]) -> dict[str, float]:
    if len(regs) < 9:
        raise ValueError("phase needs at least 9 registers")
    out: dict[str, float] = {"ac_out_w_l2": float(regs[8])}
    if len(regs) > 12:
        out["load_pct_l2"] = float(regs[12])
    return out


def decode_e204(regs: Sequence[int]) -> dict[str, float | int]:
    if len(regs) < 2:
        raise ValueError("e204 needs 2 registers")
    return {"output_pri": int(regs[0]), "mains_limit_a": regs[1] / 10.0}


def decode_e20a(regs: Sequence[int]) -> dict[str, float | int]:
    if len(regs) < 2:
        raise ValueError("e20a needs 2 registers")
    return {"max_chg_a": regs[0] / 10.0, "ac_range": int(regs[1])}


def decode_e20f(regs: Sequence[int]) -> dict[str, int]:
    if len(regs) < 1:
        raise ValueError("e20f needs 1 register")
    return {"chg_pri": int(regs[0])}


def lcd_table(*, slave: int = RTU_SLAVE) -> list[str]:
    lines = [
        f"# LCD / P05 FC3 n=1 (slave {slave})",
        "lcd  name  reg    kind      read_tx          note",
    ]
    for item in LCD_ITEMS:
        lcd = item.lcd if item.lcd else "--"
        tx = rtu_read_holding(item.reg, 1, slave=slave)
        lines.append(
            f"{lcd:<4} {item.name:<5} 0x{item.reg:04X} {item.kind:<9} {_hex(tx)}  {item.note}"
        )
    lines.append("")
    lines.append("# Proven FC6 echoes (encoding fixtures, print only)")
    for (reg, val), frame in PROVEN_LCD_WRITE.items():
        lines.append(f"0x{reg:04X}={val:<3} {_hex(frame)}")
    return lines


def self_test() -> None:
    assert rtu_read_holding(SRNE_CFG_START, SRNE_CFG_N) == PROVEN_CFG
    assert rtu_read_holding(SRNE_LIVE_START, SRNE_LIVE_N) == PROVEN_LIVE
    assert rtu_read_holding(SRNE_PHASE_START, SRNE_PHASE_N) == PROVEN_PHASE
    assert rtu_read_holding(0xE204, 2) == PROVEN_E204
    assert rtu_read_holding(0xE20A, 2) == PROVEN_E20A
    assert rtu_read_holding(0xE20F, 1) == PROVEN_E20F
    assert rtu_write_single(0xE205, 0) == PROVEN_E205_ZERO

    echo = parse_rtu(PROVEN_E205_ZERO)
    assert echo["fn"] == 6
    assert echo["regs"] == [0xE205, 0]

    for reg, frame in PROVEN_LCD_READ.items():
        assert rtu_read_holding(reg, 1) == frame, f"read 0x{reg:04X}"
    for (reg, val), frame in PROVEN_LCD_WRITE.items():
        assert rtu_write_single(reg, val) == frame, f"write 0x{reg:04X}={val}"

    assert pack48_from_raw(125) == 50.0
    assert raw_from_pack48(50.0) == 125
    assert pack48_from_raw(110) == 44.0
    assert "e01b" in READ_BLOCKS and "e022" in WRITE_REGS
    assert "e208" not in WRITE_REGS

    cfg = decode_cfg(
        [
            47,
            542,
            0xFEE2,
            0,
            0,
            0,
            0,
            1200,
            0,
            611,
            0,
            0,
            0,
            0,
            0,
            800,
            0,
            1803,
        ]
    )
    assert cfg["soc"] == 47
    assert cfg["batt_v"] == 54.2
    assert abs(cfg["chg_a"] - 28.6) < 0.01
    assert cfg["pv1_w"] + cfg["pv2_w"] == 2414

    live = decode_live([3] + [0] * 10 + [1249] + [0, 0, 0, 40, 0, 350])
    assert live["mode"] == 3
    assert live["ac_out_w_l1"] == 1249
    assert live["inv_c"] == 35.0

    phase = decode_phase([0] * 8 + [826] + [0, 0, 0, 20])
    assert phase["ac_out_w_l2"] == 826
    assert decode_e204([1, 400])["mains_limit_a"] == 40.0
    assert decode_e20a([2000, 1])["ac_range"] == 1
    assert decode_e20f([2])["chg_pri"] == 2


def _print_map(info: dict[str, object]) -> None:
    for key, val in info.items():
        if isinstance(val, bytes):
            print(f"{key}: {_hex(val)}")
        else:
            print(f"{key}: {val}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_read = sub.add_parser("read", help="FC3 holding-register block")
    p_read.add_argument("block", choices=sorted(READ_BLOCKS))
    p_read.add_argument("--slave", type=int, default=RTU_SLAVE)
    p_write = sub.add_parser(
        "write",
        help="FC6 single register (print only; does not open the UART)",
    )
    p_write.add_argument("reg", choices=sorted(WRITE_REGS))
    p_write.add_argument(
        "value",
        type=int,
        help="raw register (P05 volts: pack_V/0.4 on 48 V; E205 0 = 0.0 A)",
    )
    p_write.add_argument("--slave", type=int, default=RTU_SLAVE)
    p_parse = sub.add_parser("parse", help="decode one RTU frame (hex)")
    p_parse.add_argument("hex")
    p_pack = sub.add_parser("pack-v", help="48 V pack volts <-> P05 raw (*0.4)")
    p_pack.add_argument("value", type=float)
    p_pack.add_argument(
        "--raw",
        action="store_true",
        help="value is P05 raw; print pack volts",
    )
    p_lcd = sub.add_parser("lcd", help="print LCD/P05 n=1 read frames")
    p_lcd.add_argument("--slave", type=int, default=RTU_SLAVE)
    sub.add_parser("self-test")
    args = parser.parse_args()
    if args.cmd == "read":
        print(_hex(srne_read(args.block, slave=args.slave)))
    elif args.cmd == "write":
        print(_hex(srne_write(args.reg, args.value, slave=args.slave)))
    elif args.cmd == "parse":
        raw = bytes.fromhex(args.hex.replace(" ", ""))
        _print_map(parse_rtu(raw))
    elif args.cmd == "pack-v":
        if args.raw:
            print(f"{pack48_from_raw(int(args.value)):.1f}")
        else:
            print(raw_from_pack48(args.value))
    elif args.cmd == "lcd":
        print("\n".join(lcd_table(slave=args.slave)))
    elif args.cmd == "self-test":
        self_test()
        print("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
