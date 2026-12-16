"""Generate clean, on-grid hierarchical LTspice schematics (.asc) and symbols (.asy)
for all 13 cells + 4 top-level GUI testbenches in C:\\Users\\ADMIN\\Desktop\\code\\FA\\ltspice\\.

Uses built-in LTspice symbols (nmos4, pmos4, voltage) so every schematic opens
out-of-the-box on ANY LTspice installation (Windows/macOS) without custom symbol setup!
"""

from __future__ import annotations

from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent


class AscBuilder:
    """Helper to construct clean, 16-grid-aligned LTspice .asc schematics."""

    def __init__(self, width: int = 1600, height: int = 1000) -> None:
        self.lines: list[str] = ["Version 4", f"SHEET 1 {width} {height}"]

    def wire(self, x1: int, y1: int, x2: int, y2: int) -> None:
        if (x1, y1) != (x2, y2):
            self.lines.append(f"WIRE {x1} {y1} {x2} {y2}")

    def flag(self, x: int, y: int, name: str) -> None:
        self.lines.append(f"FLAG {x} {y} {name}")

    def iopin(self, x: int, y: int, direction: str) -> None:
        # direction: In | Out | BiDir
        self.lines.append(f"IOPIN {x} {y} {direction}")

    def port(self, x: int, y: int, name: str, direction: str = "BiDir") -> None:
        self.flag(x, y, name)
        self.iopin(x, y, direction)

    def text(self, x: int, y: int, content: str, *, spice: bool = False) -> None:
        prefix = "!" if spice else ";"
        safe = content.replace("\n", "\\n")
        self.lines.append(f"TEXT {x} {y} Left 2 {prefix}{safe}")

    def mos4(
        self,
        kind: str,  # "nmos4" or "pmos4"
        inst: str,
        x: int,
        y: int,
        *,
        model: str,
        w: str,
        l: str = "180n",
        d_net: str,
        g_net: str,
        s_net: str,
        b_net: str,
    ) -> None:
        """Place nmos4/pmos4 at (x, y) in R0 and attach short labeled stubs to all 4 pins.
        Verified pin offsets (R0): D=(48,0), G=(0,80), S=(48,96), B=(48,48).
        """
        self.lines.append(f"SYMBOL {kind} {x} {y} R0")
        self.lines.append(f"SYMATTR InstName {inst}")
        self.lines.append(f"SYMATTR Value {model}")
        self.lines.append(f"SYMATTR Value2 l={l} w={w}")

        # Drain stub up
        self.wire(x + 48, y, x + 48, y - 16)
        self.flag(x + 48, y - 16, d_net)
        # Gate stub left
        self.wire(x, y + 80, x - 16, y + 80)
        self.flag(x - 16, y + 80, g_net)
        # Source stub down
        self.wire(x + 48, y + 96, x + 48, y + 112)
        self.flag(x + 48, y + 112, s_net)
        # Bulk stub right
        self.wire(x + 48, y + 48, x + 80, y + 48)
        self.flag(x + 80, y + 48, b_net)

    def voltage(self, inst: str, x: int, y: int, value: str, pos_net: str, neg_net: str = "0") -> None:
        """Place voltage source at (x, y) in R0. Pins: + =(0,16), - =(0,96)."""
        self.lines.append(f"SYMBOL voltage {x} {y} R0")
        self.lines.append(f"SYMATTR InstName {inst}")
        self.lines.append(f"SYMATTR Value {value}")
        self.wire(x, y + 16, x, y)
        self.flag(x, y, pos_net)
        self.wire(x, y + 96, x, y + 112)
        self.flag(x, y + 112, neg_net)

    def block(
        self,
        sym_name: str,
        inst: str,
        x: int,
        y: int,
        pin_offsets: dict[str, tuple[int, int, str]],
        net_map: dict[str, str],
    ) -> None:
        """Place hierarchical block symbol and attach labeled short stubs to every pin."""
        self.lines.append(f"SYMBOL {sym_name} {x} {y} R0")
        self.lines.append(f"SYMATTR InstName {inst}")
        for pname, (px, py, side) in pin_offsets.items():
            net = net_map[pname]
            gx, gy = x + px, y + py
            if side == "L":
                tx, ty = gx - 16, gy
            elif side == "R":
                tx, ty = gx + 16, gy
            elif side == "T":
                tx, ty = gx, gy - 16
            else:
                tx, ty = gx, gy + 16
            self.wire(gx, gy, tx, ty)
            self.flag(tx, ty, net)

    def save(self, filename: str) -> None:
        (OUT_DIR / filename).write_text("\n".join(self.lines) + "\n", encoding="utf-8")


def make_block_symbol(
    name: str,
    left_pins: list[str],
    right_pins: list[str],
    *,
    top_pins: list[str] | None = None,
    half_w: int = 64,
) -> dict[str, tuple[int, int, str]]:
    """Create a clean SymbolType BLOCK .asy file and return exact pin offsets."""
    top_pins = top_pins or ["vdd"]
    n_rows = max(len(left_pins), len(right_pins), 1)
    pitch = 32
    half_h = max(48, ((n_rows + 1) * pitch) // 2)
    # Snap half_h to multiple of 16
    half_h = ((half_h + 15) // 16) * 16

    lines = [
        "Version 4",
        "SymbolType BLOCK",
        f"RECTANGLE Normal {-half_w} {-half_h} {half_w} {half_h}",
        f"TEXT 0 0 Center 2 {name}",
        f"WINDOW 0 0 {-half_h - 16} Center 2",
    ]
    offsets: dict[str, tuple[int, int, str]] = {}
    order = 1

    def add_pin(pname: str, px: int, py: int, just: str, side: str) -> None:
        nonlocal order
        lines.append(f"PIN {px} {py} {just} 8")
        lines.append(f"PINATTR PinName {pname}")
        lines.append(f"PINATTR SpiceOrder {order}")
        offsets[pname] = (px, py, side)
        order += 1

    # Left pins centered vertically
    start_l = -((len(left_pins) - 1) * pitch) // 2
    start_l = (start_l // 16) * 16
    for idx, p in enumerate(left_pins):
        add_pin(p, -half_w, start_l + idx * pitch, "LEFT", "L")

    # Right pins centered vertically
    start_r = -((len(right_pins) - 1) * pitch) // 2
    start_r = (start_r // 16) * 16
    for idx, p in enumerate(right_pins):
        add_pin(p, half_w, start_r + idx * pitch, "RIGHT", "R")

    # Top pins (e.g., vdd)
    for idx, p in enumerate(top_pins):
        add_pin(p, idx * 32, -half_h, "TOP", "T")

    (OUT_DIR / f"{name}.asy").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return offsets


def build_all() -> None:
    pins: dict[str, dict[str, tuple[int, int, str]]] = {}

    # 1-3. INV, INV2, INV4X
    for cname, wp, wn in [("INV", "1.5u", "360n"), ("INV2", "3u", "720n"), ("INV4X", "6u", "1.44u")]:
        pins[cname] = make_block_symbol(cname, ["in"], ["out"])
        a = AscBuilder(800, 560)
        a.text(48, 32, f"{cname}: Wp={wp}, Wn={wn}, L=180n")
        a.port(80, 128, "in", "In")
        a.port(368, 128, "out", "Out")
        a.port(224, 64, "vdd", "BiDir")
        a.mos4("pmos4", "M1", 176, 128, model="CMOSP", w=wp, d_net="out", g_net="in", s_net="vdd", b_net="vdd")
        a.mos4("nmos4", "M2", 176, 304, model="CMOSN", w=wn, d_net="out", g_net="in", s_net="0", b_net="0")
        a.save(f"{cname}.asc")

    # 4. LOAD4 (4 parallel INV)
    pins["LOAD4"] = make_block_symbol("LOAD4", ["in"], [])
    a = AscBuilder(960, 480)
    a.text(48, 32, "LOAD4: 4 parallel reference inverters (FO4 load)")
    a.port(64, 160, "in", "In")
    a.port(64, 96, "vdd", "BiDir")
    for k in range(1, 5):
        a.block("INV", f"X{k}", 160 + (k - 1) * 208, 192, pins["INV"], {"in": "in", "out": f"o{k}", "vdd": "vdd"})
    a.save("LOAD4.asc")

    # 5. NAND2 (4T)
    pins["NAND2"] = make_block_symbol("NAND2", ["a", "b"], ["out"])
    a = AscBuilder(960, 640)
    a.text(48, 32, "NAND2 (4T): Wp=1.5u, Wn=700n, L=180n")
    a.port(64, 112, "a", "In")
    a.port(64, 176, "b", "In")
    a.port(64, 240, "out", "Out")
    a.port(64, 304, "vdd", "BiDir")
    a.mos4("pmos4", "MP1", 224, 112, model="CMOSP", w="1.5u", d_net="out", g_net="a", s_net="vdd", b_net="vdd")
    a.mos4("pmos4", "MP2", 432, 112, model="CMOSP", w="1.5u", d_net="out", g_net="b", s_net="vdd", b_net="vdd")
    a.mos4("nmos4", "MN1", 224, 304, model="CMOSN", w="700n", d_net="out", g_net="a", s_net="x", b_net="0")
    a.mos4("nmos4", "MN2", 432, 304, model="CMOSN", w="700n", d_net="x", g_net="b", s_net="0", b_net="0")
    a.save("NAND2.asc")

    # 6. NOR2 (4T)
    pins["NOR2"] = make_block_symbol("NOR2", ["a", "b"], ["out"])
    a = AscBuilder(960, 640)
    a.text(48, 32, "NOR2 (4T): Wp=3u, Wn=360n, L=180n")
    a.port(64, 112, "a", "In")
    a.port(64, 176, "b", "In")
    a.port(64, 240, "out", "Out")
    a.port(64, 304, "vdd", "BiDir")
    a.mos4("pmos4", "MP1", 224, 112, model="CMOSP", w="3u", d_net="y", g_net="a", s_net="vdd", b_net="vdd")
    a.mos4("pmos4", "MP2", 432, 112, model="CMOSP", w="3u", d_net="out", g_net="b", s_net="y", b_net="vdd")
    a.mos4("nmos4", "MN1", 224, 304, model="CMOSN", w="360n", d_net="out", g_net="a", s_net="0", b_net="0")
    a.mos4("nmos4", "MN2", 432, 304, model="CMOSN", w="360n", d_net="out", g_net="b", s_net="0", b_net="0")
    a.save("NOR2.asc")

    # 7. AND2 (6T)
    pins["AND2"] = make_block_symbol("AND2", ["a", "b"], ["out"])
    a = AscBuilder(800, 400)
    a.text(48, 32, "AND2 (6T) = NAND2 + INV")
    a.port(64, 144, "a", "In")
    a.port(64, 192, "b", "In")
    a.port(64, 240, "vdd", "BiDir")
    a.port(640, 176, "out", "Out")
    a.block("NAND2", "X1", 256, 176, pins["NAND2"], {"a": "a", "b": "b", "out": "nd", "vdd": "vdd"})
    a.block("INV", "X2", 480, 176, pins["INV"], {"in": "nd", "out": "out", "vdd": "vdd"})
    a.save("AND2.asc")

    # 8. OR2 (6T)
    pins["OR2"] = make_block_symbol("OR2", ["a", "b"], ["out"])
    a = AscBuilder(800, 400)
    a.text(48, 32, "OR2 (6T) = NOR2 + INV")
    a.port(64, 144, "a", "In")
    a.port(64, 192, "b", "In")
    a.port(64, 240, "vdd", "BiDir")
    a.port(640, 176, "out", "Out")
    a.block("NOR2", "X1", 256, 176, pins["NOR2"], {"a": "a", "b": "b", "out": "nr", "vdd": "vdd"})
    a.block("INV", "X2", 480, 176, pins["INV"], {"in": "nr", "out": "out", "vdd": "vdd"})
    a.save("OR2.asc")

    # 9. HA14 (14T)
    pins["HA14"] = make_block_symbol("HA14", ["a", "b"], ["s", "c"])
    a = AscBuilder(960, 560)
    a.text(48, 32, "HA14 (14T): C=INV(NAND2), S=NOR2(C, NOR2)")
    a.port(64, 128, "a", "In")
    a.port(64, 176, "b", "In")
    a.port(64, 224, "vdd", "BiDir")
    a.port(720, 160, "c", "Out")
    a.port(720, 352, "s", "Out")
    a.block("NAND2", "XN", 256, 160, pins["NAND2"], {"a": "a", "b": "b", "out": "nd", "vdd": "vdd"})
    a.block("INV", "XI", 496, 160, pins["INV"], {"in": "nd", "out": "c", "vdd": "vdd"})
    a.block("NOR2", "XR1", 256, 352, pins["NOR2"], {"a": "a", "b": "b", "out": "nr", "vdd": "vdd"})
    a.block("NOR2", "XR2", 496, 352, pins["NOR2"], {"a": "c", "b": "nr", "out": "s", "vdd": "vdd"})
    a.save("HA14.asc")

    # 10. FA28 (28T Mirror Full Adder - exact 1-to-1 with code/FA28.sp)
    pins["FA28"] = make_block_symbol("FA28", ["a", "b", "ci"], ["s", "co"])
    a = AscBuilder(2400, 1120)
    a.text(48, 32, "FA28 (28T Mirror Full Adder) - Exact match with Tex/VLSI_20261/code/FA28.sp")
    a.port(64, 112, "a", "In")
    a.port(64, 160, "b", "In")
    a.port(64, 208, "ci", "In")
    a.port(64, 256, "vdd", "BiDir")
    a.port(2160, 224, "co", "Out")
    a.port(2160, 448, "s", "Out")

    # Carry PUN (row y=112) & PDN (row y=336)
    carry_p = [
        ("MP1", "x", "a", "vdd", "3u"),
        ("MP2", "x", "b", "vdd", "3u"),
        ("MP3", "cob", "ci", "x", "3u"),
        ("MP4", "y", "b", "vdd", "3u"),
        ("MP5", "cob", "a", "y", "3u"),
    ]
    carry_n = [
        ("MN1", "xn", "a", "0", "720n"),
        ("MN2", "xn", "b", "0", "720n"),
        ("MN3", "cob", "ci", "xn", "720n"),
        ("MN4", "yn", "b", "0", "720n"),
        ("MN5", "cob", "a", "yn", "720n"),
    ]
    for i, (m, d, g, s, w) in enumerate(carry_p):
        a.mos4("pmos4", m, 224 + i * 192, 112, model="CMOSP", w=w, d_net=d, g_net=g, s_net=s, b_net="vdd")
    for i, (m, d, g, s, w) in enumerate(carry_n):
        a.mos4("nmos4", m, 224 + i * 192, 336, model="CMOSN", w=w, d_net=d, g_net=g, s_net=s, b_net="0")

    # Sum PUN (row y=592) & PDN (row y=816)
    sum_p = [
        ("MP6", "z", "a", "vdd", "3u"),
        ("MP7", "z", "b", "vdd", "3u"),
        ("MP8", "z", "ci", "vdd", "3u"),
        ("MP9", "sb", "cob", "z", "3u"),
        ("MP10", "w1", "a", "vdd", "4.5u"),
        ("MP11", "w2", "b", "w1", "4.5u"),
        ("MP12", "sb", "ci", "w2", "4.5u"),
    ]
    sum_n = [
        ("MN6", "zn", "a", "0", "720n"),
        ("MN7", "zn", "b", "0", "720n"),
        ("MN8", "zn", "ci", "0", "720n"),
        ("MN9", "sb", "cob", "zn", "720n"),
        ("MN10", "w1n", "a", "0", "1.08u"),
        ("MN11", "w2n", "b", "w1n", "1.08u"),
        ("MN12", "sb", "ci", "w2n", "1.08u"),
    ]
    for i, (m, d, g, s, w) in enumerate(sum_p):
        a.mos4("pmos4", m, 224 + i * 192, 592, model="CMOSP", w=w, d_net=d, g_net=g, s_net=s, b_net="vdd")
    for i, (m, d, g, s, w) in enumerate(sum_n):
        a.mos4("nmos4", m, 224 + i * 192, 816, model="CMOSN", w=w, d_net=d, g_net=g, s_net=s, b_net="0")

    # Output buffers INV2
    a.block("INV2", "XIC", 1840, 224, pins["INV2"], {"in": "cob", "out": "co", "vdd": "vdd"})
    a.block("INV2", "XIS", 1840, 448, pins["INV2"], {"in": "sb", "out": "s", "vdd": "vdd"})
    a.save("FA28.asc")

    # 11. FA34 (34T reference = HA14 + HA14 + OR2)
    pins["FA34"] = make_block_symbol("FA34", ["a", "b", "ci"], ["s", "co"])
    a = AscBuilder(1024, 560)
    a.text(48, 32, "FA34 (34T Reference) = HA14 + HA14 + OR2")
    a.port(64, 128, "a", "In")
    a.port(64, 176, "b", "In")
    a.port(64, 224, "ci", "In")
    a.port(64, 272, "vdd", "BiDir")
    a.port(832, 160, "s", "Out")
    a.port(832, 352, "co", "Out")
    a.block("HA14", "XH1", 256, 176, pins["HA14"], {"a": "a", "b": "b", "s": "s1", "c": "c1", "vdd": "vdd"})
    a.block("HA14", "XH2", 512, 176, pins["HA14"], {"a": "s1", "b": "ci", "s": "s", "c": "c2", "vdd": "vdd"})
    a.block("OR2", "XO", 512, 368, pins["OR2"], {"a": "c1", "b": "c2", "out": "co", "vdd": "vdd"})
    a.save("FA34.asc")

    # 12 & 13. MUL4 (376T) and MUL4S (380T Baugh-Wooley)
    in_pins = ["a0", "a1", "a2", "a3", "b0", "b1", "b2", "b3"]
    out_pins = ["p0", "p1", "p2", "p3", "p4", "p5", "p6", "p7"]
    for signed, cname in [(False, "MUL4"), (True, "MUL4S")]:
        pins[cname] = make_block_symbol(cname, in_pins, out_pins, half_w=96)
        a = AscBuilder(2400, 1440)
        title = (
            "MUL4S (380T Signed 4x4 Baugh-Wooley): 6 NAND2 + XF13(B=vdd) + XI7(P7)"
            if signed
            else "MUL4 (376T Unsigned 4x4 Array Multiplier): 16 AND2 + 4 HA14 + 8 FA28"
        )
        a.text(48, 32, title)
        for idx, p in enumerate(in_pins):
            a.port(64, 112 + idx * 48, p, "In")
        a.port(64, 528, "vdd", "BiDir")
        for idx, p in enumerate(out_pins):
            a.port(2240, 112 + idx * 48, p, "Out")

        neg_pp = {(0, 3), (1, 3), (2, 3), (3, 0), (3, 1), (3, 2)}
        # 16 partial product gates (4x4 grid on left)
        for i in range(4):  # b_i row
            for j in range(4):  # a_j col
                gate = "NAND2" if (signed and (i, j) in neg_pp) else "AND2"
                out_net = "p0" if (i == 0 and j == 0) else f"pp{i}{j}"
                gx = 272 + j * 224
                gy = 160 + i * 208
                a.block(gate, f"XG{i}{j}", gx, gy, pins[gate], {"a": f"a{j}", "b": f"b{i}", "out": out_net, "vdd": "vdd"})

        # Row 1 adders (right side, y=192)
        rx = 1280
        a.block("HA14", "XH10", rx, 192, pins["HA14"], {"a": "pp01", "b": "pp10", "s": "p1", "c": "c10", "vdd": "vdd"})
        a.block("FA28", "XF11", rx + 240, 192, pins["FA28"], {"a": "pp02", "b": "pp11", "ci": "c10", "s": "s11", "co": "c11", "vdd": "vdd"})
        a.block("FA28", "XF12", rx + 480, 192, pins["FA28"], {"a": "pp03", "b": "pp12", "ci": "c11", "s": "s12", "co": "c12", "vdd": "vdd"})
        if signed:
            a.block("FA28", "XF13", rx + 720, 192, pins["FA28"], {"a": "pp13", "b": "vdd", "ci": "c12", "s": "s13", "co": "c13", "vdd": "vdd"})
        else:
            a.block("HA14", "XH13", rx + 720, 192, pins["HA14"], {"a": "pp13", "b": "c12", "s": "s13", "c": "c13", "vdd": "vdd"})

        # Row 2 adders (y=464)
        a.block("HA14", "XH20", rx, 464, pins["HA14"], {"a": "s11", "b": "pp20", "s": "p2", "c": "c20", "vdd": "vdd"})
        a.block("FA28", "XF21", rx + 240, 464, pins["FA28"], {"a": "s12", "b": "pp21", "ci": "c20", "s": "s21", "co": "c21", "vdd": "vdd"})
        a.block("FA28", "XF22", rx + 480, 464, pins["FA28"], {"a": "s13", "b": "pp22", "ci": "c21", "s": "s22", "co": "c22", "vdd": "vdd"})
        a.block("FA28", "XF23", rx + 720, 464, pins["FA28"], {"a": "c13", "b": "pp23", "ci": "c22", "s": "s23", "co": "c23", "vdd": "vdd"})

        # Row 3 adders (y=736)
        a.block("HA14", "XH30", rx, 736, pins["HA14"], {"a": "s21", "b": "pp30", "s": "p3", "c": "c30", "vdd": "vdd"})
        a.block("FA28", "XF31", rx + 240, 736, pins["FA28"], {"a": "s22", "b": "pp31", "ci": "c30", "s": "p4", "co": "c31", "vdd": "vdd"})
        a.block("FA28", "XF32", rx + 480, 736, pins["FA28"], {"a": "s23", "b": "pp32", "ci": "c31", "s": "p5", "co": "c32", "vdd": "vdd"})
        if signed:
            a.block("FA28", "XF33", rx + 720, 736, pins["FA28"], {"a": "c23", "b": "pp33", "ci": "c32", "s": "p6", "co": "c33", "vdd": "vdd"})
            a.block("INV", "XI7", rx + 720, 992, pins["INV"], {"in": "c33", "out": "p7", "vdd": "vdd"})
        else:
            a.block("FA28", "XF33", rx + 720, 736, pins["FA28"], {"a": "c23", "b": "pp33", "ci": "c32", "s": "p6", "co": "p7", "vdd": "vdd"})

        a.save(f"{cname}.asc")

    # ========================================================================
    # 4 Top-Level GUI Schematic Testbenches (.asc + .plt)
    # ========================================================================

    # TB 1: FO4_tb.asc
    a = AscBuilder(1440, 800)
    a.text(48, 32, "FO4_tb.asc - 3-Stage FO4 Delay Measurement (Click Run -> Ctrl+L for .meas)")
    a.voltage("VDD", 80, 128, "1.8", "vdd")
    a.voltage("VIN", 80, 304, "PULSE(0 1.8 1n 50p 50p 2n 4n)", "in")
    # Stage 1 + 3 dummies
    a.block("INV", "X1", 320, 160, pins["INV"], {"in": "in", "out": "n1", "vdd": "vdd"})
    for idx, tag in enumerate(["a", "b", "c"]):
        a.block("INV", f"XP1{tag}", 320, 320 + idx * 144, pins["INV"], {"in": "n1", "out": f"d1{tag}", "vdd": "vdd"})
    # Stage 2 + 3 dummies
    a.block("INV", "X2", 624, 160, pins["INV"], {"in": "n1", "out": "n2", "vdd": "vdd"})
    for idx, tag in enumerate(["a", "b", "c"]):
        a.block("INV", f"XP2{tag}", 624, 320 + idx * 144, pins["INV"], {"in": "n2", "out": f"d2{tag}", "vdd": "vdd"})
    # Stage 3 DUT + LOAD4
    a.block("INV", "XD", 928, 160, pins["INV"], {"in": "n2", "out": "n3", "vdd": "vdd"})
    a.block("LOAD4", "XL", 1184, 160, pins["LOAD4"], {"in": "n3", "vdd": "vdd"})
    a.text(
        624,
        688,
        ".include tsmc180.lib\n.temp 27\n.options plotwinsize=0\n.tran 0 6n 0 1p\n"
        ".meas tran tphl TRIG V(n2) VAL=0.9 RISE=1 TARG V(n3) VAL=0.9 FALL=1\n"
        ".meas tran tplh TRIG V(n2) VAL=0.9 FALL=1 TARG V(n3) VAL=0.9 RISE=1\n"
        ".meas tran fo4 PARAM (tphl+tplh)/2",
        spice=True,
    )
    a.save("FO4_tb.asc")

    # TB 2: FA28_tb.asc (16 vectors covering all 8/8 states cleanly via PULSE sources)
    a = AscBuilder(1440, 800)
    a.text(48, 32, "FA28_tb.asc - 1-bit Mirror Full Adder GUI Testbench (8/8 states, T=2ns)")
    a.voltage("VTB", 80, 112, "1.8", "vtb")
    a.voltage("VDD1", 80, 272, "1.8", "vdd1")
    # Inverted PULSE sources before INV4X so DUT sees clean 000..111 binary sweep x2
    a.voltage("VCI", 240, 112, "PULSE(1.8 0 2n 50p 50p 2n 4n)", "in_ci")
    a.voltage("VB", 240, 272, "PULSE(1.8 0 4n 50p 50p 4n 8n)", "in_b")
    a.voltage("VA", 240, 432, "PULSE(1.8 0 8n 50p 50p 8n 16n)", "in_a")
    a.block("INV4X", "XDA", 480, 448, pins["INV4X"], {"in": "in_a", "out": "a", "vdd": "vtb"})
    a.block("INV4X", "XDB", 480, 288, pins["INV4X"], {"in": "in_b", "out": "b", "vdd": "vtb"})
    a.block("INV4X", "XDCI", 480, 128, pins["INV4X"], {"in": "in_ci", "out": "ci", "vdd": "vtb"})
    a.block("FA28", "XDUT", 768, 288, pins["FA28"], {"a": "a", "b": "b", "ci": "ci", "s": "s", "co": "co", "vdd": "vdd1"})
    a.block("LOAD4", "XLS", 1056, 208, pins["LOAD4"], {"in": "s", "vdd": "vtb"})
    a.block("LOAD4", "XLC", 1056, 368, pins["LOAD4"], {"in": "co", "vdd": "vtb"})
    a.text(
        80,
        608,
        ".include tsmc180.lib\n.temp 27\n.options plotwinsize=0\n.tran 0 32n 0 2p\n"
        ".meas tran p_avg_fa28 AVG (-V(vdd1)*I(VDD1)) FROM 2n TO 32n",
        spice=True,
    )
    a.save("FA28_tb.asc")

    # TB 3 & TB 4: MUL4_tb.asc & MUL4S_tb.asc (256-vector binary counter GUI testbenches)
    for cname, tb_name, desc in [
        ("MUL4", "MUL4_tb.asc", "MUL4_tb.asc - 4x4 Unsigned Array Multiplier (256/256 binary counter, T=4ns)"),
        ("MUL4S", "MUL4S_tb.asc", "MUL4S_tb.asc - 4x4 Signed Baugh-Wooley Multiplier (256/256 counter, T=4ns)"),
    ]:
        a = AscBuilder(1760, 1440)
        a.text(48, 32, desc)
        a.voltage("VTB", 80, 112, "1.8", "vtb")
        a.voltage("VDD1", 80, 272, "1.8", "vdd1")

        # 8 inverted PULSE sources (bit 0 = a0 .. bit 7 = b3), step = 4 ns -> 256 states in 1024 ns
        bit_names = ["a0", "a1", "a2", "a3", "b0", "b1", "b2", "b3"]
        for k, bn in enumerate(bit_names):
            half_p = 4 * (1 << k)
            full_p = 2 * half_p
            y_pos = 112 + k * 144
            a.voltage(f"V{bn.upper()}", 256, y_pos, f"PULSE(1.8 0 {half_p}n 50p 50p {half_p}n {full_p}n)", f"in_{bn}")
            a.block("INV4X", f"XD{bn.upper()}", 528, y_pos + 16, pins["INV4X"], {"in": f"in_{bn}", "out": bn, "vdd": "vtb"})

        net_map = {bn: bn for bn in bit_names}
        net_map.update({f"p{k}": f"p{k}" for k in range(8)})
        net_map["vdd"] = "vdd1"
        a.block(cname, "XDUT", 944, 624, pins[cname], net_map)

        for k in range(8):
            a.block("LOAD4", f"XLP{k}", 1344, 128 + k * 144, pins["LOAD4"], {"in": f"p{k}", "vdd": "vtb"})

        a.text(
            752,
            1072,
            ".include tsmc180.lib\n.temp 27\n.options plotwinsize=0\n.tran 0 1024n 0 10p\n"
            ".meas tran p_avg_counter AVG (-V(vdd1)*I(VDD1)) FROM 4n TO 1024n",
            spice=True,
        )
        a.save(tb_name)

    print(f"[DONE] Generated 13 hierarchical .asc/.asy cells + 4 GUI testbenches in {OUT_DIR}")


if __name__ == "__main__":
    build_all()
