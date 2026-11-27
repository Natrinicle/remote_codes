#!/usr/bin/env python3
"""Encode Phomemo P12 / Print Master ESC/POS raster jobs.

Print Master 5.24.1 (`com.project.aimotech.printmaster`) class
`P12Printer` extends `P1000Printer`. Connect is classic RFCOMM SPP
`00001101-0000-1000-8000-00805f9b34fb` (BluetoothSPP). This APK has no
GATT UUID table for the print path. Helpers print payloads. They do
not scan, GATT-connect, or open an RFCOMM socket.

P12Printer.g1 handshake: `1F 11 38`, `11`, `12`, `09`, `13`
(`InsGet.r/e/f/c/g`). Print (`k1`): rotate 180, `XNvUtil.img2Nv(bitmap)`
→ `img2Nv(..., 128, false)` (top-left to bottom-right), `ESC @`
(`InsOther.a`) then `GS v 0` (`InsSet.Y`) plus raster per copy. No
`ESC d` in this override. Printhead 96 dots / 12 mm at 8 dots/mm.

Example:
    ./encode_phomemo.py self-test
    ./encode_phomemo.py handshake
    ./encode_phomemo.py print-seq --width-bytes 12 --height 1
    ./encode_phomemo.py devices --list
    ./encode_phomemo.py devices match P12
"""

from __future__ import annotations

import argparse
import sys

ESC = 0x1B
GS = 0x1D
US = 0x1F

CMD_INIT = bytes((ESC, 0x40))  # ESC @  InsOther.a
CMD_GS_V0 = bytes((GS, 0x76, 0x30, 0x00))  # GS v 0 m=0  InsSet.Y
PRINTHEAD_BYTES = 12  # 12 mm at 8 dots/mm; P12Printer.q() = 1.0f
SPP_UUID = "00001101-0000-1000-8000-00805f9b34fb"

# InsGet after P12Printer.g1 connect.
GET_38 = bytes((US, 0x11, 0x38))
GET_11 = bytes((US, 0x11, 0x11))
GET_12 = bytes((US, 0x11, 0x12))
GET_09 = bytes((US, 0x11, 0x09))
GET_13 = bytes((US, 0x11, 0x13))

GET_NAMES = {
    0x09: "get-09",
    0x11: "get-11",
    0x12: "get-12",
    0x13: "get-13",
    0x38: "get-38",
}

# Print Master DefaultPrinter.json series P12 / P12Pro plus FCC 2ASRB-12P.
DEVICE_CATALOG = (
    "P12",
    "P12 PRO",
    "P12Pro",
    "P12N",
    "P12S",
    "P12DN",
    "P12D",
    "P12L",
    "P12C",
    "P12CN",
    "P12A",
    "P12SN",
    "CP-P12",
    "12P",
    "P10",
    "P13",
    "P14",
)

VEC_INIT = "1b40"
VEC_GET_38 = "1f1138"
VEC_GET_11 = "1f1111"
VEC_GET_12 = "1f1112"
VEC_GET_09 = "1f1109"
VEC_GET_13 = "1f1113"
VEC_RASTER_EMPTY = "1d7630000c000100000000000000000000000000"
VEC_RASTER_BLACK_MSB = "1d7630000100010080"


def _hex(data: bytes) -> str:
    return data.hex()


def parse_hex(raw: str) -> bytes:
    text = raw.strip().replace(" ", "").replace(":", "")
    if len(text) % 2:
        raise ValueError("hex length must be even")
    return bytes.fromhex(text)


def init_cmd() -> bytes:
    return CMD_INIT


def get_cmd(code: int) -> bytes:
    if not 0 <= code <= 255:
        raise ValueError("get code 0-255")
    return bytes((US, 0x11, code))


def handshake_frames() -> list[bytes]:
    return [GET_38, GET_11, GET_12, GET_09, GET_13]


def raster_cmd(payload: bytes, *, width_bytes: int, height: int) -> bytes:
    if width_bytes < 1 or height < 1:
        raise ValueError("raster geometry must be positive")
    if width_bytes > PRINTHEAD_BYTES:
        raise ValueError(f"width_bytes {width_bytes} exceeds P12 {PRINTHEAD_BYTES}")
    if len(payload) != width_bytes * height:
        raise ValueError("payload length must be width_bytes * height")
    header = CMD_GS_V0 + bytes(
        (width_bytes & 0xFF, width_bytes >> 8, height & 0xFF, height >> 8)
    )
    return header + payload


def pack(rows: list[list[int]], threshold: int = 128) -> bytes:
    """Pack 1bpp like XNvUtil.img2Nv invert=false (top-left to bottom-right)."""
    if not rows:
        raise ValueError("no rows")
    height = len(rows)
    width = len(rows[0])
    if width % 8:
        raise ValueError("width must be a multiple of 8")
    width_bytes = width // 8
    out = bytearray(width_bytes * height)
    idx = 0
    bit_count = 0
    acc = 0
    for y in range(height):
        row = rows[y]
        if len(row) != width:
            raise ValueError("ragged rows")
        for x in range(width):
            if row[x] < threshold:
                acc += 1
            bit_count += 1
            if bit_count == 8:
                out[idx] = acc
                idx += 1
                bit_count = 0
                acc = 0
            else:
                acc <<= 1
    return bytes(out)


def empty_payload(width_bytes: int, height: int) -> bytes:
    return bytes(width_bytes * height)


def print_seq_frames(
    *,
    width_bytes: int = PRINTHEAD_BYTES,
    height: int = 1,
    payload: bytes | None = None,
    copies: int = 1,
) -> list[bytes]:
    if not 1 <= copies <= 255:
        raise ValueError("copies 1-255")
    body = payload if payload is not None else empty_payload(width_bytes, height)
    frames = [init_cmd()]
    for _ in range(copies):
        frames.append(raster_cmd(body, width_bytes=width_bytes, height=height))
    return frames


def job_bytes(
    *,
    width_bytes: int = PRINTHEAD_BYTES,
    height: int = 1,
    payload: bytes | None = None,
    copies: int = 1,
) -> bytes:
    """Concatenated ESC @ + GS v 0 job for an RFCOMM write. No ESC d."""
    return b"".join(
        print_seq_frames(
            width_bytes=width_bytes,
            height=height,
            payload=payload,
            copies=copies,
        )
    )


def _catalog_key(name: str) -> str:
    return name.strip().lower().replace("_", "").replace("-", "").replace(" ", "")


def match_device(name: str, mac: str | None = None) -> dict[str, object]:
    del mac  # catalog is names only; never store a live MAC here
    key = _catalog_key(name)
    tokens = name.strip().lower().replace("_", " ").replace("-", " ").split()
    if "d30" in tokens or key.endswith("d30") or key == "d30":
        accepted = False
    else:
        accepted = False
        for item in DEVICE_CATALOG:
            item_key = _catalog_key(item)
            if (
                key == item_key
                or key.startswith(item_key)
                or key.endswith(item_key)
                or item_key in tokens
            ):
                accepted = True
                break
        if key.startswith("p12") or key.endswith("p12") or "p12" in tokens:
            accepted = True
        if key in {"12p", "p10", "p13", "p14", "cpp12"} or any(
            tok in {"12p", "p10", "p13", "p14"} for tok in tokens
        ):
            accepted = True
    return {
        "name": name.strip(),
        "accepted": accepted,
        "spp": SPP_UUID,
    }


def format_device_catalog() -> str:
    lines = [
        "Phomemo P12 Print Master SPP " + SPP_UUID,
        "handshake 1f1138 1f1111 1f1112 1f1109 1f1113",
        "print 1b40 + 1d763000 img2Nv invert=false rotate 180",
        "printhead 96 dots / 12 mm; no ESC d in P12Printer.k1",
        "names:",
    ]
    for item in DEVICE_CATALOG:
        lines.append(f"  {item}")
    return "\n".join(lines) + "\n"


def format_device_match(hit: dict[str, object]) -> str:
    flag = "accept" if hit["accepted"] else "reject"
    return f"{flag} {hit['name']} spp={hit['spp']}"


def self_test() -> None:
    assert _hex(init_cmd()) == VEC_INIT
    assert _hex(get_cmd(0x38)) == VEC_GET_38
    assert _hex(get_cmd(0x11)) == VEC_GET_11
    assert _hex(get_cmd(0x12)) == VEC_GET_12
    assert _hex(get_cmd(0x09)) == VEC_GET_09
    assert _hex(get_cmd(0x13)) == VEC_GET_13
    assert handshake_frames() == [GET_38, GET_11, GET_12, GET_09, GET_13]
    empty = raster_cmd(bytes(12), width_bytes=12, height=1)
    assert _hex(empty) == VEC_RASTER_EMPTY
    packed = pack([[0, 255, 255, 255, 255, 255, 255, 255]])
    assert packed == bytes((0x80,))
    assert _hex(raster_cmd(packed, width_bytes=1, height=1)) == VEC_RASTER_BLACK_MSB
    seq = print_seq_frames(width_bytes=12, height=1)
    assert seq[0] == init_cmd()
    assert seq[1] == empty
    assert len(seq) == 2
    joined = job_bytes(width_bytes=12, height=1)
    assert joined == init_cmd() + empty
    two = job_bytes(width_bytes=12, height=1, copies=2)
    assert two == init_cmd() + empty + empty
    assert match_device("P12")["accepted"] is True
    assert match_device("Phomemo P12")["accepted"] is True
    assert match_device("P12 PRO")["accepted"] is True
    assert match_device("D30")["accepted"] is False
    assert match_device("Phomemo D30")["accepted"] is False
    catalog = format_device_catalog()
    assert "P12" in catalog
    assert "1f1138" in catalog
    assert "AA:BB" not in catalog


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("self-test")
    sub.add_parser("init")
    sub.add_parser("handshake")
    p_get = sub.add_parser("get")
    p_get.add_argument("code", help="hex byte after 1F 11, e.g. 38")
    p_rs = sub.add_parser("raster")
    p_rs.add_argument("--width-bytes", type=int, default=PRINTHEAD_BYTES)
    p_rs.add_argument("--height", type=int, default=1)
    p_rs.add_argument("--payload", help="row bytes as hex; default zeros")
    p_seq = sub.add_parser("print-seq")
    p_seq.add_argument("--width-bytes", type=int, default=PRINTHEAD_BYTES)
    p_seq.add_argument("--height", type=int, default=1)
    p_seq.add_argument("--copies", type=int, default=1)
    p_seq.add_argument("--payload", help="row bytes as hex; default zeros")
    p_dec = sub.add_parser("decode")
    p_dec.add_argument("hex")
    dev_p = sub.add_parser(
        "devices",
        help="print-only P12 name catalog (no scan, no MAC)",
    )
    dev_p.add_argument(
        "--list",
        action="store_true",
        help="print name gate, SPP UUID, and handshake",
    )
    dev_sub = dev_p.add_subparsers(dest="devices_cmd")
    match_p = dev_sub.add_parser("match", help="accept/reject advertised NAME")
    match_p.add_argument("name")
    match_p.add_argument("mac", nargs="?", default=None)
    args = parser.parse_args(argv)

    if args.cmd == "self-test":
        self_test()
        print("ok")
        return 0
    if args.cmd == "init":
        print(_hex(init_cmd()))
        return 0
    if args.cmd == "handshake":
        for pkt in handshake_frames():
            print(_hex(pkt))
        return 0
    if args.cmd == "get":
        print(_hex(get_cmd(int(args.code, 16))))
        return 0
    if args.cmd == "raster":
        payload = (
            parse_hex(args.payload)
            if args.payload
            else empty_payload(args.width_bytes, args.height)
        )
        print(
            _hex(raster_cmd(payload, width_bytes=args.width_bytes, height=args.height))
        )
        return 0
    if args.cmd == "print-seq":
        payload = parse_hex(args.payload) if args.payload else None
        for pkt in print_seq_frames(
            width_bytes=args.width_bytes,
            height=args.height,
            payload=payload,
            copies=args.copies,
        ):
            print(_hex(pkt))
        return 0
    if args.cmd == "decode":
        data = parse_hex(args.hex)
        if data.startswith(CMD_INIT) and len(data) == 2:
            print("init ESC @")
            return 0
        if data[:2] == bytes((US, 0x11)) and len(data) == 3:
            code = data[2]
            print(f"get 1F 11 {code:02x} {GET_NAMES.get(code, '')}".rstrip())
            return 0
        if data[:4] == CMD_GS_V0 and len(data) >= 8:
            width = data[4] | (data[5] << 8)
            height = data[6] | (data[7] << 8)
            print(f"GS v 0 raster {width}x{height} payload {len(data) - 8} B")
            return 0
        print(_hex(data))
        return 0
    if args.cmd == "devices":
        if args.list:
            print(format_device_catalog(), end="")
            return 0
        if args.devices_cmd == "match":
            print(format_device_match(match_device(args.name, args.mac)))
            return 0
        print("devices needs --list or match NAME", file=sys.stderr)
        return 1
    raise AssertionError(args.cmd)


if __name__ == "__main__":
    sys.exit(main())
