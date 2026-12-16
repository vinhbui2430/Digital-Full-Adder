"""Generate all 10 LTspice-ready SPICE testbenches (.cir) and waveform plot
configs (.plt) for Group 5 VLSI Design Final Project (TSMC 180nm / MOSIS T58F).

Matches 100% the methodology in Tex/VLSI_20261 (Chapters 2-6):
  - Typical corner: tsmc180.lib (T58F, LEVEL=49), .temp 27, VDD = 1.8 V
  - Separate supply rails: VTB (INV4X drivers + LOAD4 loads) vs VDD1 (DUT only)
  - Ideal PWL sources (tr = tf = 50 ps, inverted logic) -> INV4X -> DUT -> LOAD4
  - Uncompressed waveforms (.options plotwinsize=0) + built-in .meas directives
"""

from __future__ import annotations

import json
import random
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent
VDD = 1.8
TR_NS = 0.05  # 50 ps ideal stimulus rise/fall before INV4X


def format_pwl(name: str, node: str, bits: list[int], period_ns: float, invert: bool = True) -> str:
    """Build a multi-line LTspice PWL voltage source for a bit sequence."""
    pts: list[tuple[float, float]] = []
    for k, b in enumerate(bits):
        val = (1 - b) if invert else b
        v = VDD if val else 0.0
        t0 = k * period_ns
        if k == 0:
            pts.append((0.0, v))
        else:
            prev_val = (1 - bits[k - 1]) if invert else bits[k - 1]
            if prev_val != val:
                pts.append((t0, VDD if prev_val else 0.0))
                pts.append((t0 + TR_NS, v))
    pts.append((len(bits) * period_ns, pts[-1][1]))

    lines = [f"{name} {node} 0 PWL("]
    chunk: list[str] = []
    for t, v in pts:
        chunk.append(f"{t:.4f}n {v:.1f}")
        if len(chunk) >= 6:
            lines.append("+ " + " ".join(chunk))
            chunk = []
    if chunk:
        lines.append("+ " + " ".join(chunk))
    lines[-1] += ")"
    return "\n".join(lines)


def euler_tour_k8() -> list[int]:
    """Deterministic Hierholzer Euler tour over all 56 directed transitions of 3-bit K8."""
    adj = {u: [v for v in range(8) if v != u] for u in range(8)}
    stack = [0]
    tour: list[int] = []
    while stack:
        u = stack[-1]
        if adj[u]:
            stack.append(adj[u].pop(0))
        else:
            tour.append(stack.pop())
    tour.reverse()
    assert len(tour) == 57, f"Expected 57 vectors, got {len(tour)}"
    edges = {(tour[i], tour[i + 1]) for i in range(56)}
    assert len(edges) == 56, "Euler tour did not cover all 56 directed transitions"
    return tour


def write_text(path: Path, text: str) -> None:
    path.write_text(text.strip() + "\n", encoding="utf-8")
    print(f"[GEN] {path.name}")


def gen_01_fo4() -> None:
    cir = """
* ============================================================================
* 01_fo4_tb.cir - Standard 3-Stage FO4 Delay Measurement (TSMC 180nm, TT, 27C)
* X1, X2 shape realistic FO4 edges (each loaded by next stage + 3 parallel INV);
* XD is the Device-Under-Test INV1x driving LOAD4 (4 parallel INV1x).
* Expected (Chapter 2, Table 2.2): t_pHL ~ 103.7 ps, t_pLH ~ 105.5 ps, 1 FO4 ~ 104.5 ps
* ============================================================================
.include ../models/tsmc180.lib
.lib cells.lib
.temp 27
.options plotwinsize=0

VDD vdd 0 1.8
VIN in 0 PULSE(0 1.8 1n 50p 50p 2n 4n)

* Stage 1 (FO4 loaded: X2 + 3 dummy INV)
X1    in n1  vdd INV
XP1a  n1 d1a vdd INV
XP1b  n1 d1b vdd INV
XP1c  n1 d1c vdd INV

* Stage 2 (FO4 loaded: XD + 3 dummy INV)
X2    n1 n2  vdd INV
XP2a  n2 d2a vdd INV
XP2b  n2 d2b vdd INV
XP2c  n2 d2c vdd INV

* Stage 3: Measured reference inverter XD driving LOAD4
XD    n2 n3  vdd INV
XL    n3     vdd LOAD4

.tran 0 6n 0 1p

.meas tran tphl TRIG V(n2) VAL=0.9 RISE=1 TARG V(n3) VAL=0.9 FALL=1
.meas tran tplh TRIG V(n2) VAL=0.9 FALL=1 TARG V(n3) VAL=0.9 RISE=1
.meas tran fo4  PARAM (tphl+tplh)/2
.meas tran trise_10_90 TRIG V(n3) VAL=0.18 RISE=1 TARG V(n3) VAL=1.62 RISE=1
.meas tran tfall_10_90 TRIG V(n3) VAL=1.62 FALL=1 TARG V(n3) VAL=0.18 FALL=1
.end
"""
    plt = """
[Transient Analysis]
{
   Npanes: 1
   {
      traces: 2 {524290,0,"V(n2)"} {524291,0,"V(n3)"}
      X: ('n',1,0,5e-10,6e-9)
      Y[0]: (' ',1,-0.2,0.4,2.0)
      Y[1]: ('_',0,1e+308,0,-1e+308)
      Volts: (' ',0,0,1,-0.2,0.4,2.0)
      Log: 0 0 0
      GridStyle: 1
   }
}
"""
    write_text(SIM_DIR / "01_fo4_tb.cir", cir)
    write_text(SIM_DIR / "01_fo4_tb.plt", plt)


def gen_02_cells_char() -> None:
    # Single-input transitions covering all arcs of AND2, HA14, NAND2 (period = 2 ns)
    # States (A, B): 00 -> 01 -> 11 -> 01 -> 11 -> 10 -> 11 -> 10 -> 00 -> 10 -> 00 -> 01 -> 00
    seq = [(0, 0), (0, 1), (1, 1), (0, 1), (1, 1), (1, 0), (1, 1), (1, 0), (0, 0), (1, 0), (0, 0), (0, 1), (0, 0)]
    a_bits = [p[0] for p in seq]
    b_bits = [p[1] for p in seq]
    T = 2.0
    t_stop = len(seq) * T

    cir = f"""
* ============================================================================
* 02_cells_char_tb.cir - Characterization of AND2 (6T), HA14 (14T), NAND2 (4T)
* Driver: INV4X, Load: LOAD4 (FO4), TT, 27C, VDD = 1.8 V
* Expected (Chapter 3, Table 3.4):
*   AND2: A->Y ~ 109.5 ps, B->Y ~ 113.6 ps
*   HA14: A->C ~ 138.3 ps, B->C ~ 141.6 ps, A->S ~ 280.1 ps, B->S ~ 283.0 ps
* ============================================================================
.include ../models/tsmc180.lib
.lib cells.lib
.temp 27
.options plotwinsize=0

VTB  vtb  0 1.8
VDD1 vdd1 0 1.8

{format_pwl("VA", "in_a", a_bits, T, invert=True)}
{format_pwl("VB", "in_b", b_bits, T, invert=True)}

XDA in_a a vtb INV4X
XDB in_b b vtb INV4X

* DUT 1: AND2
XAND a b y_and vdd1 AND2
XLA  y_and vtb LOAD4

* DUT 2: NAND2
XNAND a b y_nand vdd1 NAND2
XLN   y_nand vtb LOAD4

* DUT 3: HA14
XHA  a b s_ha c_ha vdd1 HA14
XLHS s_ha vtb LOAD4
XLHC c_ha vtb LOAD4

.tran 0 {t_stop:.1f}n 0 2p

* Key single-input transition measurements
.meas tran and_a_rise  TRIG V(a) VAL=0.9 RISE=1 TARG V(y_and) VAL=0.9 RISE=1
.meas tran and_a_fall  TRIG V(a) VAL=0.9 FALL=1 TARG V(y_and) VAL=0.9 FALL=1
.meas tran and_b_rise  TRIG V(b) VAL=0.9 RISE=2 TARG V(y_and) VAL=0.9 RISE=3
.meas tran and_b_fall  TRIG V(b) VAL=0.9 FALL=1 TARG V(y_and) VAL=0.9 FALL=2
.meas tran ha_ac_rise  TRIG V(a) VAL=0.9 RISE=1 TARG V(c_ha)  VAL=0.9 RISE=1
.meas tran ha_bc_rise  TRIG V(b) VAL=0.9 RISE=2 TARG V(c_ha)  VAL=0.9 RISE=3
.meas tran ha_as_fall  TRIG V(a) VAL=0.9 RISE=1 TARG V(s_ha)  VAL=0.9 FALL=1
.meas tran ha_bs_fall  TRIG V(b) VAL=0.9 RISE=2 TARG V(s_ha)  VAL=0.9 FALL=3
.end
"""
    write_text(SIM_DIR / "02_cells_char_tb.cir", cir)


def gen_03_fa_euler57() -> list[int]:
    tour = euler_tour_k8()
    T = 2.0
    t_stop = len(tour) * T
    a_bits = [(v >> 2) & 1 for v in tour]
    b_bits = [(v >> 1) & 1 for v in tour]
    c_bits = [v & 1 for v in tour]

    cir = f"""
* ============================================================================
* 03_fa28_vs_fa34_euler57_tb.cir - Full 57-Vector Euler Tour (56 Transitions)
* Parallel comparison of FA28 (28T Mirror) vs FA34 (34T HA+HA+OR) at f=500 MHz
* Expected (Chapter 3, Table 3.3 & 3.4):
*   FA28: 57/57, P_avg ~ 60.1 uW, E_op ~ 120.1 fJ, tp_max(S) ~ 316 ps, Ci->Co ~ 184 ps
*   FA34: 57/57, P_avg ~ 94.1 uW, E_op ~ 188.2 fJ, tp_max(S) ~ 417 ps, Co ~ 386 ps
* ============================================================================
.include ../models/tsmc180.lib
.lib cells.lib
.temp 27
.options plotwinsize=0

VTB      vtb      0 1.8
VDD_FA28 vdd_fa28 0 1.8
VDD_FA34 vdd_fa34 0 1.8

{format_pwl("VA",  "in_a",  a_bits, T, invert=True)}
{format_pwl("VB",  "in_b",  b_bits, T, invert=True)}
{format_pwl("VCI", "in_ci", c_bits, T, invert=True)}

XDA  in_a  a  vtb INV4X
XDB  in_b  b  vtb INV4X
XDCI in_ci ci vtb INV4X

* DUT A: Mirror Full Adder 28T
XFA28 a b ci s28 co28 vdd_fa28 FA28
XL28S s28  vtb LOAD4
XL28C co28 vtb LOAD4

* DUT B: Baseline Reference FA34 (2xHA14 + OR2)
XFA34 a b ci s34 co34 vdd_fa34 FA34
XL34S s34  vtb LOAD4
XL34C co34 vtb LOAD4

.tran 0 {t_stop:.1f}n 0 2p

* Average dynamic power on each independent DUT rail (excluding initial settle cycle)
.meas tran p_avg_fa28 AVG (-V(vdd_fa28)*I(VDD_FA28)) FROM 2n TO {t_stop:.1f}n
.meas tran p_avg_fa34 AVG (-V(vdd_fa34)*I(VDD_FA34)) FROM 2n TO {t_stop:.1f}n
.meas tran e_op_fa28  PARAM p_avg_fa28*2n
.meas tran e_op_fa34  PARAM p_avg_fa34*2n
.end
"""
    plt = """
[Transient Analysis]
{
   Npanes: 4
   {
      traces: 3 {524290,0,"V(a)"} {524291,0,"V(b)"} {524292,0,"V(ci)"}
      X: ('n',1,0,2e-9,3.2e-8)
      Y[0]: (' ',1,-0.2,0.5,2.0)
      Y[1]: ('_',0,1e+308,0,-1e+308)
      Volts: (' ',0,0,1,-0.2,0.5,2.0)
      Log: 0 0 0
      GridStyle: 1
   }
   {
      traces: 2 {524290,0,"V(s28)"} {524291,0,"V(s34)"}
      X: ('n',1,0,2e-9,3.2e-8)
      Y[0]: (' ',1,-0.2,0.5,2.0)
      Y[1]: ('_',0,1e+308,0,-1e+308)
      Volts: (' ',0,0,1,-0.2,0.5,2.0)
      Log: 0 0 0
      GridStyle: 1
   }
   {
      traces: 2 {524290,0,"V(co28)"} {524291,0,"V(co34)"}
      X: ('n',1,0,2e-9,3.2e-8)
      Y[0]: (' ',1,-0.2,0.5,2.0)
      Y[1]: ('_',0,1e+308,0,-1e+308)
      Volts: (' ',0,0,1,-0.2,0.5,2.0)
      Log: 0 0 0
      GridStyle: 1
   }
   {
      traces: 2 {524290,0,"-V(vdd_fa28)*I(VDD_FA28)"} {524291,0,"-V(vdd_fa34)*I(VDD_FA34)"}
      X: ('n',1,0,2e-9,3.2e-8)
      Y[0]: ('m',1,0,5e-4,2e-3)
      Y[1]: ('_',0,1e+308,0,-1e+308)
      Watts: ('m',0,0,1,0,5e-4,2e-3)
      Log: 0 0 0
      GridStyle: 1
   }
}
"""
    write_text(SIM_DIR / "03_fa28_vs_fa34_euler57_tb.cir", cir)
    write_text(SIM_DIR / "03_fa28_vs_fa34_euler57_tb.plt", plt)
    return tour


def _mul_harness(
    subckt: str,
    vectors: list[tuple[int, int]],
    period_ns: float,
    header_comment: str,
    extra_meas: str = "",
    max_step: str = "5p",
) -> str:
    t_stop = len(vectors) * period_ns
    pwl_blocks = []
    for i in range(4):
        bits = [(a >> i) & 1 for a, _ in vectors]
        pwl_blocks.append(format_pwl(f"VA{i}", f"in_a{i}", bits, period_ns, invert=True))
    for j in range(4):
        bits = [(b >> j) & 1 for _, b in vectors]
        pwl_blocks.append(format_pwl(f"VB{j}", f"in_b{j}", bits, period_ns, invert=True))

    drivers = "\n".join(
        [f"XDA{i} in_a{i} a{i} vtb INV4X" for i in range(4)]
        + [f"XDB{j} in_b{j} b{j} vtb INV4X" for j in range(4)]
    )
    loads = "\n".join([f"XLP{k} p{k} vtb LOAD4" for k in range(8)])

    return f"""
{header_comment}
.include ../models/tsmc180.lib
.lib cells.lib
.temp 27
.options plotwinsize=0

VTB  vtb  0 1.8
VDD1 vdd1 0 1.8

{chr(10).join(pwl_blocks)}

* 8 input drivers (INV4X on VTB)
{drivers}

* Device Under Test ({subckt} on isolated VDD1)
XDUT a0 a1 a2 a3 b0 b1 b2 b3 p0 p1 p2 p3 p4 p5 p6 p7 vdd1 {subckt}

* 8 FO4 output loads (LOAD4 on VTB)
{loads}

.tran 0 {t_stop:.1f}n 0 {max_step}

.meas tran p_dyn AVG (-V(vdd1)*I(VDD1)) FROM {period_ns:.1f}n TO {t_stop - 0.05:.2f}n
.meas tran e_op  PARAM p_dyn*{period_ns:.1f}n
{extra_meas}
.end
"""


def gen_04_mul4_rand() -> list[tuple[int, int]]:
    rng = random.Random(2026)
    vecs = [(a, b) for a in range(16) for b in range(16)]
    rng.shuffle(vecs)
    # Put (0,0) first so initial settle starts cleanly
    vecs.remove((0, 0))
    vecs.insert(0, (0, 0))
    hdr = """* ============================================================================
* 04_mul4_256_rand_tb.cir - MUL4 (376T) Exhaustive 256/256 Random Test (seed=2026)
* Period T = 4 ns (f = 250 MHz), total 1024 ns, TT 27C, INV4X drivers, FO4 loads
* Expected (Chapter 4, Table 4.7): 256/256 PASS, P_dyn ~ 404.6 uW, E_op ~ 1.62 pJ
* ============================================================================"""
    write_text(SIM_DIR / "04_mul4_256_rand_tb.cir", _mul_harness("MUL4", vecs, 4.0, hdr, max_step="10p"))
    return vecs


def gen_05_mul4_crit() -> list[tuple[int, int]]:
    # Top 6 slowest transition pairs from Chapter 4 Table 4.3
    pairs = [
        ((0, 0), (11, 11)),   # worst-case: 1965 ps at P6 (t = 4n -> ~5.965n)
        ((3, 3), (10, 14)),   # 1855 ps at P7 (t = 12n)
        ((3, 3), (14, 9)),    # 1700 ps at P6 (t = 20n)
        ((3, 3), (10, 15)),   # 1698 ps at P7 (t = 28n)
        ((3, 3), (10, 7)),    # 1694 ps at P6 (t = 36n)
        ((0, 0), (11, 15)),   # 1660 ps at P5 (t = 44n)
    ]
    vecs: list[tuple[int, int]] = []
    for v1, v2 in pairs:
        vecs.extend([v1, v2])
    hdr = """* ============================================================================
* 05_mul4_crit_tb.cir - MUL4 Top-6 Worst-Case Critical Path Transitions
* Pair 1 (t=4ns): (0,0) -> (11,11) -> Expected tp_max ~ 1965 ps (18.8 FO4) at P6
* Pair 2 (t=12ns): (3,3) -> (10,14) -> Expected tp ~ 1855 ps at P7
* ============================================================================"""
    extra = """
* Pair 1: (0,0) -> (11,11) at t = 4ns (a0 rises first at DUT input; P6 rises last around 6.0ns)
.meas tran t_in1      WHEN V(a0)=0.9 RISE=1 TD=3.8n
.meas tran t_p6_1     WHEN V(p6)=0.9 RISE=1 TD=5.5n
.meas tran tp_crit_p6 PARAM t_p6_1 - t_in1
.meas tran slew_p6    TRIG V(p6) VAL=0.18 RISE=1 TD=5.5n TARG V(p6) VAL=1.62 RISE=1 TD=5.5n
"""
    write_text(SIM_DIR / "05_mul4_crit_tb.cir", _mul_harness("MUL4", vecs, 4.0, hdr, extra_meas=extra, max_step="2p"))
    plt = """
[Transient Analysis]
{
   Npanes: 2
   {
      traces: 4 {524290,0,"V(a0)"} {524291,0,"V(a1)"} {524292,0,"V(b0)"} {524293,0,"V(b1)"}
      X: ('n',1,3.5e-9,5e-10,8e-9)
      Y[0]: (' ',1,-0.2,0.5,2.0)
      Y[1]: ('_',0,1e+308,0,-1e+308)
      Volts: (' ',0,0,1,-0.2,0.5,2.0)
      Log: 0 0 0
      GridStyle: 1
   }
   {
      traces: 4 {524290,0,"V(p4)"} {524291,0,"V(p5)"} {524292,0,"V(p6)"} {524293,0,"V(p7)"}
      X: ('n',1,3.5e-9,5e-10,8e-9)
      Y[0]: (' ',1,-0.2,0.5,2.0)
      Y[1]: ('_',0,1e+308,0,-1e+308)
      Volts: (' ',0,0,1,-0.2,0.5,2.0)
      Log: 0 0 0
      GridStyle: 1
   }
}
"""
    write_text(SIM_DIR / "05_mul4_crit_tb.plt", plt)
    return vecs


def _u4(signed_val: int) -> int:
    return signed_val & 0xF


def gen_06_mul4s_rand() -> list[tuple[int, int]]:
    # 6 key signed corner cases placed first (Chapter 5, Section 5.3.1):
    # (-8)x(-8)=+64, (-8)x7=-56, 7x(-8)=-56, 7x7=+49, (-1)x(-1)=+1, (-8)x0=0
    corners = [
        (_u4(-8), _u4(-8)),
        (_u4(-8), _u4(7)),
        (_u4(7), _u4(-8)),
        (_u4(7), _u4(7)),
        (_u4(-1), _u4(-1)),
        (_u4(-8), _u4(0)),
    ]
    rest = [(a, b) for a in range(16) for b in range(16) if (a, b) not in corners]
    rng = random.Random(2026)
    rng.shuffle(rest)
    vecs = corners + rest
    hdr = """* ============================================================================
* 06_mul4s_256_rand_tb.cir - MUL4S (380T Baugh-Wooley) 256/256 Signed Test
* First 6 vectors test critical signed corners:
*   t=0..4ns:  (-8)x(-8) = +64 (0100_0000) | t=4..8ns:   (-8)x(+7) = -56 (1100_1000)
*   t=8..12ns: (+7)x(-8) = -56 (1100_1000) | t=12..16ns: (+7)x(+7) = +49 (0011_0001)
*   t=16..20n: (-1)x(-1) = +1  (0000_0001) | t=20..24ns: (-8)x0    =  0  (0000_0000)
* Expected (Chapter 5, Table 5.7): 256/256 PASS, P_dyn ~ 542.9 uW, E_op ~ 2.17 pJ
* ============================================================================"""
    write_text(SIM_DIR / "06_mul4s_256_rand_tb.cir", _mul_harness("MUL4S", vecs, 4.0, hdr, max_step="10p"))
    return vecs


def gen_07_mul4s_crit() -> list[tuple[int, int]]:
    # Top 6 slowest signed transitions from Chapter 5 Table 5.3
    pairs = [
        ((_u4(3), _u4(3)), (_u4(2), _u4(-1))),   # worst-case: 2013 ps at P6 (P7 ~ 1930 ps)
        ((_u4(3), _u4(3)), (_u4(2), _u4(-2))),   # 1996 ps at P6
        ((_u4(3), _u4(3)), (_u4(2), _u4(-4))),   # 1878 ps at P6
        ((_u4(0), _u4(0)), (_u4(-1), _u4(7))),   # 1840 ps at P6
        ((_u4(3), _u4(3)), (_u4(1), _u4(-4))),   # 1709 ps at P6
        ((_u4(3), _u4(3)), (_u4(1), _u4(-1))),   # 1698 ps at P6
    ]
    vecs: list[tuple[int, int]] = []
    for v1, v2 in pairs:
        vecs.extend([v1, v2])
    hdr = """* ============================================================================
* 07_mul4s_crit_tb.cir - MUL4S (Baugh-Wooley) Top-6 Critical Path Transitions
* Pair 1 (t=4ns): 3x3 -> 2x(-1) -> Expected tp_max ~ 2013 ps (19.24 FO4) at P6
* ============================================================================"""
    extra = """
* Pair 1: 3x3 (0011, 0011) -> 2x(-1) (0010, 1111) at t = 4ns (P6 & P7 finish around 6.0ns)
.meas tran t_in1      WHEN V(a0)=0.9 FALL=1 TD=3.8n
.meas tran t_p6_1     WHEN V(p6)=0.9 RISE=1 TD=5.5n
.meas tran t_p7_1     WHEN V(p7)=0.9 RISE=1 TD=5.5n
.meas tran tp_crit_p6 PARAM t_p6_1 - t_in1
.meas tran tp_p7_1    PARAM t_p7_1 - t_in1
"""
    write_text(SIM_DIR / "07_mul4s_crit_tb.cir", _mul_harness("MUL4S", vecs, 4.0, hdr, extra_meas=extra, max_step="2p"))
    plt = """
[Transient Analysis]
{
   Npanes: 2
   {
      traces: 4 {524290,0,"V(a0)"} {524291,0,"V(b2)"} {524292,0,"V(b3)"} {524293,0,"V(a1)"}
      X: ('n',1,3.5e-9,5e-10,8e-9)
      Y[0]: (' ',1,-0.2,0.5,2.0)
      Y[1]: ('_',0,1e+308,0,-1e+308)
      Volts: (' ',0,0,1,-0.2,0.5,2.0)
      Log: 0 0 0
      GridStyle: 1
   }
   {
      traces: 4 {524290,0,"V(p4)"} {524291,0,"V(p5)"} {524292,0,"V(p6)"} {524293,0,"V(p7)"}
      X: ('n',1,3.5e-9,5e-10,8e-9)
      Y[0]: (' ',1,-0.2,0.5,2.0)
      Y[1]: ('_',0,1e+308,0,-1e+308)
      Volts: (' ',0,0,1,-0.2,0.5,2.0)
      Log: 0 0 0
      GridStyle: 1
   }
}
"""
    write_text(SIM_DIR / "07_mul4s_crit_tb.plt", plt)
    return vecs


def gen_08_leakage_dc() -> None:
    # True DC operating point (.op) stepped over 5 states: 0x0, 15x15, 10x5, 15x0, 8x8
    states = [(0, 0), (15, 15), (10, 5), (15, 0), (8, 8)]
    srcs = []
    for i in range(4):
        tbl = ",".join(f"{k},{VDD if ((a >> i) & 1) else 0.0:.1f}" for k, (a, _) in enumerate(states))
        srcs.append(f"VA{i} a{i} 0 {{table(st,{tbl})}}")
    for j in range(4):
        tbl = ",".join(f"{k},{VDD if ((b >> j) & 1) else 0.0:.1f}" for k, (_, b) in enumerate(states))
        srcs.append(f"VB{j} b{j} 0 {{table(st,{tbl})}}")

    cir = f"""
* ============================================================================
* 08_leakage_dc_tb.cir - True DC Operating-Point Static Leakage (.op + .step)
* States: 0=(0x0), 1=(15x15), 2=(10x5), 3=(15x0), 4=(8x8) at TT, 27C, 1.8V
* Expected (Tables 4.6 & 5.6): MUL4 avg ~ 3.70 nW | MUL4S avg ~ 3.72 nW
* ============================================================================
.include ../models/tsmc180.lib
.lib cells.lib
.temp 27

.step param st list 0 1 2 3 4

VTB   vtb   0 1.8
VDD_U vdd_u 0 1.8
VDD_S vdd_s 0 1.8

{chr(10).join(srcs)}

XMUL4  a0 a1 a2 a3 b0 b1 b2 b3 pu0 pu1 pu2 pu3 pu4 pu5 pu6 pu7 vdd_u MUL4
XMUL4S a0 a1 a2 a3 b0 b1 b2 b3 ps0 ps1 ps2 ps3 ps4 ps5 ps6 ps7 vdd_s MUL4S

{chr(10).join([f"XLU{k} pu{k} vtb LOAD4" for k in range(8)])}
{chr(10).join([f"XLS{k} ps{k} vtb LOAD4" for k in range(8)])}

.op
.meas op pstat_mul4  PARAM -V(vdd_u)*I(VDD_U)
.meas op pstat_mul4s PARAM -V(vdd_s)*I(VDD_S)
.end
"""
    write_text(SIM_DIR / "08_leakage_dc_tb.cir", cir)


def gen_09_10_counters() -> list[tuple[int, int]]:
    # 256-vector binary counter matching Chapter 6 Table 6.1 cross-verification
    vecs = [(k & 0xF, (k >> 4) & 0xF) for k in range(256)]
    hdr_u = """* ============================================================================
* 09_mul4_counter256_tb.cir - MUL4 256-Vector Binary Counter Cross-Check
* Matches Chapter 6 Table 6.1: Expected 256/256, P ~ 209.6 uW, tp_max ~ 1595 ps
* ============================================================================"""
    hdr_s = """* ============================================================================
* 10_mul4s_counter256_tb.cir - MUL4S 256-Vector Binary Counter Cross-Check
* Matches Chapter 6 Table 6.1: Expected 256/256, P ~ 266.5 uW, tp_max ~ 1660 ps
* ============================================================================"""
    write_text(SIM_DIR / "09_mul4_counter256_tb.cir", _mul_harness("MUL4", vecs, 4.0, hdr_u, max_step="10p"))
    write_text(SIM_DIR / "10_mul4s_counter256_tb.cir", _mul_harness("MUL4S", vecs, 4.0, hdr_s, max_step="10p"))
    return vecs


def main() -> None:
    gen_01_fo4()
    gen_02_cells_char()
    fa_tour = gen_03_fa_euler57()
    mul4_rand = gen_04_mul4_rand()
    mul4_crit = gen_05_mul4_crit()
    mul4s_rand = gen_06_mul4s_rand()
    mul4s_crit = gen_07_mul4s_crit()
    gen_08_leakage_dc()
    counter_vecs = gen_09_10_counters()

    meta = {
        "fa_tour": fa_tour,
        "mul4_rand": mul4_rand,
        "mul4_crit": mul4_crit,
        "mul4s_rand": mul4s_rand,
        "mul4s_crit": mul4s_crit,
        "counter_vecs": counter_vecs,
    }
    (SIM_DIR / "stimulus_meta.json").write_text(json.dumps(meta), encoding="utf-8")
    print("[DONE] Generated all 10 LTspice .cir testbenches + .plt configs + stimulus_meta.json.")


if __name__ == "__main__":
    main()
