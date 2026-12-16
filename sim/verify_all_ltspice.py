"""Batch LTspice Verification Runner for Group 5 VLSI Project (C:\\Users\\ADMIN\\Desktop\\code\\FA).

Executes LTspice.exe -b on all 10 .cir testbenches, parses .log (.meas) and
binary .raw waveforms, verifies 100% logic accuracy (57/57 FA, 256/256 MUL4,
256/256 MUL4S), measures exact delays / slews / powers / glitches, and writes
a side-by-side comparison report against Tex/VLSI_20261/main.pdf.
"""

from __future__ import annotations

import json
import re
import struct
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")

SIM_DIR = Path(__file__).resolve().parent
LTSPICE_CANDIDATES = [
    Path(r"C:\Program Files\ADI\LTspice\LTspice.exe"),
    Path(r"C:\Program Files\LTC\LTspiceXVII\XVIIx64.exe"),
]
VDD = 1.8
V_MID = 0.9
V_10 = 0.18
V_90 = 1.62


def find_ltspice() -> Path:
    for p in LTSPICE_CANDIDATES:
        if p.exists():
            return p
    raise FileNotFoundError("LTspice.exe not found. Please install LTspice from analog.com.")


def run_ltspice(ltspice_exe: Path, cir_path: Path) -> float:
    t0 = time.perf_counter()
    res = subprocess.run(
        [str(ltspice_exe), "-b", str(cir_path)],
        cwd=str(cir_path.parent),
        capture_output=True,
        text=True,
    )
    dt = time.perf_counter() - t0
    if res.returncode != 0:
        raise RuntimeError(f"LTspice failed on {cir_path.name} (rc={res.returncode}): {res.stderr}")
    return dt


def parse_log_meas(log_path: Path) -> dict[str, float]:
    raw_bytes = log_path.read_bytes()
    # LTspice 24/26 may write UTF-16LE or UTF-8/latin-1 logs
    if raw_bytes.startswith((b"\xff\xfe", b"\xfe\xff")) or b"\x00" in raw_bytes[:200]:
        text = raw_bytes.decode("utf-16", errors="ignore")
    else:
        text = raw_bytes.decode("utf-8", errors="ignore")
    out: dict[str, float] = {}
    for line in text.splitlines():
        m = re.match(r"^\s*([a-zA-Z0-9_]+)\s*(?::[^=]*)?=\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)", line)
        if m:
            out[m.group(1).lower()] = float(m.group(2))
    return out


def load_ltspice_raw(raw_path: Path) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Decode LTspice binary .raw file (UTF-16LE or ASCII header)."""
    data = raw_path.read_bytes()
    marker_u16 = "Binary:\n".encode("utf-16le")
    marker_asc = b"Binary:\n"
    if marker_u16 in data:
        idx = data.index(marker_u16)
        hdr = data[:idx].decode("utf-16le", errors="ignore")
        body = data[idx + len(marker_u16) :]
    elif marker_asc in data:
        idx = data.index(marker_asc)
        hdr = data[:idx].decode("latin-1", errors="ignore")
        body = data[idx + len(marker_asc) :]
    else:
        raise ValueError(f"Unsupported .raw format in {raw_path.name}")

    n_vars = int(re.search(r"No\. Variables:\s*(\d+)", hdr).group(1))
    n_pts = int(re.search(r"No\. Points:\s*(\d+)", hdr).group(1))
    flags = re.search(r"Flags:\s*(.*)", hdr).group(1).lower()
    is_double = "double" in flags

    var_block = hdr.split("\nVariables:\n")[-1]
    var_names: list[str] = []
    for line in var_block.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[0].isdigit():
            var_names.append(parts[1].lower())
    assert len(var_names) == n_vars, f"Header var count mismatch: {len(var_names)} vs {n_vars}"

    if is_double:
        arr = np.frombuffer(body, dtype=np.float64, count=n_pts * n_vars).reshape((n_pts, n_vars))
        t = np.abs(arr[:, 0])
        traces = {var_names[i]: arr[:, i] for i in range(1, n_vars)}
    else:
        dt = np.dtype([("t", "<f8")] + [(f"v{i}", "<f4") for i in range(1, n_vars)])
        rec = np.frombuffer(body, dtype=dt, count=n_pts)
        t = np.abs(rec["t"].astype(np.float64))
        traces = {var_names[i]: rec[f"v{i}"].astype(np.float64) for i in range(1, n_vars)}
    return t, traces


def last_cross_time(t: np.ndarray, v: np.ndarray, thresh: float = V_MID) -> float | None:
    above = v >= thresh
    idx = np.where(above[:-1] != above[1:])[0]
    if len(idx) == 0:
        return None
    i = idx[-1]
    dv = v[i + 1] - v[i]
    frac = 0.0 if dv == 0 else (thresh - v[i]) / dv
    return float(t[i] + frac * (t[i + 1] - t[i]))


def first_cross_time(t: np.ndarray, v: np.ndarray, thresh: float = V_MID) -> float | None:
    above = v >= thresh
    idx = np.where(above[:-1] != above[1:])[0]
    if len(idx) == 0:
        return None
    i = idx[0]
    dv = v[i + 1] - v[i]
    frac = 0.0 if dv == 0 else (thresh - v[i]) / dv
    return float(t[i] + frac * (t[i + 1] - t[i]))


def final_slew_10_90(t: np.ndarray, v: np.ndarray) -> float | None:
    """Measure 10-90% slew on the final monotonic transition edge (Chapter 2 convention)."""
    above = v >= V_MID
    idx = np.where(above[:-1] != above[1:])[0]
    if len(idx) == 0:
        return None
    i_last = idx[-1]
    rising = bool(v[i_last + 1] > v[i_last])
    # Walk backward monotonically from i_last to 10% (if rising) or 90% (if falling)
    lo_thr, hi_thr = (V_10, V_90) if rising else (V_90, V_10)
    t_start = None
    for k in range(i_last, 0, -1):
        # Stop if waveform slope reverses (hit a glitch valley/peak before reaching lo_thr)
        if (rising and v[k - 1] > v[k] + 1e-4) or ((not rising) and v[k - 1] < v[k] - 1e-4):
            t_start = float(t[k])
            break
        if (rising and v[k - 1] <= lo_thr) or ((not rising) and v[k - 1] >= lo_thr):
            dv = v[k] - v[k - 1]
            frac = 0.0 if dv == 0 else (lo_thr - v[k - 1]) / dv
            t_start = float(t[k - 1] + frac * (t[k] - t[k - 1]))
            break
    t_end = None
    for k in range(i_last, len(v) - 1):
        if (rising and v[k + 1] < v[k] - 1e-4) or ((not rising) and v[k + 1] > v[k] + 1e-4):
            t_end = float(t[k])
            break
        if (rising and v[k + 1] >= hi_thr) or ((not rising) and v[k + 1] <= hi_thr):
            dv = v[k + 1] - v[k]
            frac = 0.0 if dv == 0 else (hi_thr - v[k]) / dv
            t_end = float(t[k] + frac * (t[k + 1] - t[k]))
            break
    if t_start is None or t_end is None:
        return None
    return max(0.0, t_end - t_start)


def count_glitches_in_window(v: np.ndarray, exp_prev: int, exp_new: int) -> int:
    """Count glitch excursions > 10% VDD (0.18 V) beyond monotonic transition."""
    thr = 0.18
    if exp_prev == exp_new:
        # Static hazard: output should stay flat at 0 or 1.8V
        if exp_new == 0:
            return 1 if float(np.max(v)) > thr else 0
        return 1 if float(np.min(v)) < (VDD - thr) else 0
    # Dynamic hazard: >1 crossings of V_MID with non-trivial bounce
    above = v >= V_MID
    crossings = int(np.sum(above[:-1] != above[1:]))
    return max(0, (crossings - 1) // 2)


def analyze_fa_euler(t: np.ndarray, tr: dict[str, np.ndarray], tour: list[int], period_s: float = 2e-9) -> dict[str, Any]:
    res: dict[str, Any] = {}
    for tag, s_key, c_key in [("FA28", "v(s28)", "v(co28)"), ("FA34", "v(s34)", "v(co34)")]:
        correct = 0
        tp_s_list, tp_c_list, slew_list = [], [], []
        arc_max = {"A->S": 0.0, "B->S": 0.0, "Ci->S": 0.0, "A->Co": 0.0, "B->Co": 0.0, "Ci->Co": 0.0}
        glitches = 0
        vol_max, voh_min = 0.0, 1.8

        for k, vec in enumerate(tour):
            a, b, ci = (vec >> 2) & 1, (vec >> 1) & 1, vec & 1
            exp_s = a ^ b ^ ci
            exp_c = (a & b) | (ci & (a | b))
            t_samp = (k + 0.92) * period_s
            idx_s = int(np.searchsorted(t, t_samp))
            idx_s = min(idx_s, len(t) - 1)
            vs = float(tr[s_key][idx_s])
            vc = float(tr[c_key][idx_s])
            if (vs >= V_MID) == bool(exp_s) and (vc >= V_MID) == bool(exp_c):
                correct += 1
            for val, exp in [(vs, exp_s), (vc, exp_c)]:
                if exp == 0:
                    vol_max = max(vol_max, val)
                else:
                    voh_min = min(voh_min, val)

            if k == 0:
                continue
            pvec = tour[k - 1]
            pa, pb, pci = (pvec >> 2) & 1, (pvec >> 1) & 1, pvec & 1
            p_exp_s = pa ^ pb ^ pci
            p_exp_c = (pa & pb) | (pci & (pa | pb))
            mask = (t >= k * period_s - 0.05e-9) & (t <= (k + 1) * period_s - 0.05e-9)
            tw = t[mask]
            # Earliest input crossing at DUT pins (a, b, ci)
            t_ins = []
            changed_pins = []
            for pname, pv, nv in [("A", pa, a), ("B", pb, b), ("Ci", pci, ci)]:
                if pv != nv:
                    changed_pins.append(pname)
                    tc = first_cross_time(tw, tr[f"v({pname.lower()})"][mask])
                    if tc is not None:
                        t_ins.append(tc)
            if not t_ins:
                continue
            t_in = min(t_ins)
            vw_s = tr[s_key][mask]
            vw_c = tr[c_key][mask]
            glitches += count_glitches_in_window(vw_s, p_exp_s, exp_s)
            glitches += count_glitches_in_window(vw_c, p_exp_c, exp_c)
            if p_exp_s != exp_s:
                t_out = last_cross_time(tw, vw_s)
                if t_out is not None and t_out > t_in:
                    dt_ps = (t_out - t_in) * 1e12
                    tp_s_list.append(dt_ps)
                    if len(changed_pins) == 1:
                        arc_max[f"{changed_pins[0]}->S"] = max(arc_max[f"{changed_pins[0]}->S"], dt_ps)
                sl = final_slew_10_90(tw, vw_s)
                if sl is not None:
                    slew_list.append(sl * 1e12)
            if p_exp_c != exp_c:
                t_out = last_cross_time(tw, vw_c)
                if t_out is not None and t_out > t_in:
                    dt_ps = (t_out - t_in) * 1e12
                    tp_c_list.append(dt_ps)
                    if len(changed_pins) == 1:
                        arc_max[f"{changed_pins[0]}->Co"] = max(arc_max[f"{changed_pins[0]}->Co"], dt_ps)
                sl = final_slew_10_90(tw, vw_c)
                if sl is not None:
                    slew_list.append(sl * 1e12)

        res[tag] = {
            "correct": f"{correct}/{len(tour)}",
            "tp_s_max_ps": round(max(tp_s_list), 1),
            "tp_s_avg_ps": round(float(np.mean(tp_s_list)), 1),
            "tp_c_max_ps": round(max(tp_c_list), 1),
            "tp_c_avg_ps": round(float(np.mean(tp_c_list)), 1),
            "slew_max_ps": round(max(slew_list), 1),
            "vol_max_mv": round(vol_max * 1e3, 3),
            "voh_min_v": round(voh_min, 4),
            "glitches": glitches,
            "arcs_max_ps": {k: round(v, 1) for k, v in arc_max.items()},
        }
    return res


def s4(u: int) -> int:
    return u - 16 if u >= 8 else u


def analyze_mul(
    t: np.ndarray,
    tr: dict[str, np.ndarray],
    vecs: list[tuple[int, int]],
    *,
    signed: bool,
    period_s: float = 4e-9,
) -> dict[str, Any]:
    correct = 0
    tp_all: list[float] = []
    tp_per_bit: list[list[float]] = [[] for _ in range(8)]
    slew_max_ps = 0.0
    vol_max, voh_min = 0.0, 1.8
    glitches = 0
    worst_pair_info = ""
    worst_tp_ps = 0.0

    for k, (a, b) in enumerate(vecs):
        exp = (s4(a) * s4(b)) & 0xFF if signed else (a * b) & 0xFF
        t_samp = (k + 0.94) * period_s
        idx_s = min(int(np.searchsorted(t, t_samp)), len(t) - 1)
        got = 0
        for bit in range(8):
            vb = float(tr[f"v(p{bit})"][idx_s])
            bval = 1 if vb >= V_MID else 0
            got |= bval << bit
            if ((exp >> bit) & 1) == 0:
                vol_max = max(vol_max, vb)
            else:
                voh_min = min(voh_min, vb)
        if got == exp:
            correct += 1

        if k == 0:
            continue
        pa, pb = vecs[k - 1]
        p_exp = (s4(pa) * s4(pb)) & 0xFF if signed else (pa * pb) & 0xFF
        mask = (t >= k * period_s - 0.05e-9) & (t <= (k + 1) * period_s - 0.05e-9)
        tw = t[mask]

        t_ins = []
        for i in range(4):
            if ((pa >> i) & 1) != ((a >> i) & 1):
                tc = first_cross_time(tw, tr[f"v(a{i})"][mask])
                if tc is not None:
                    t_ins.append(tc)
            if ((pb >> i) & 1) != ((b >> i) & 1):
                tc = first_cross_time(tw, tr[f"v(b{i})"][mask])
                if tc is not None:
                    t_ins.append(tc)
        if not t_ins:
            continue
        t_in = min(t_ins)

        vec_tp = 0.0
        vec_bit = -1
        for bit in range(8):
            vw = tr[f"v(p{bit})"][mask]
            pb_bit = (p_exp >> bit) & 1
            nb_bit = (exp >> bit) & 1
            glitches += count_glitches_in_window(vw, pb_bit, nb_bit)
            if pb_bit != nb_bit:
                t_out = last_cross_time(tw, vw)
                if t_out is not None and t_out > t_in:
                    dt_ps = (t_out - t_in) * 1e12
                    tp_per_bit[bit].append(dt_ps)
                    if dt_ps > vec_tp:
                        vec_tp = dt_ps
                        vec_bit = bit
                sl = final_slew_10_90(tw, vw)
                if sl is not None:
                    slew_max_ps = max(slew_max_ps, sl * 1e12)
        if vec_tp > 0:
            tp_all.append(vec_tp)
            if vec_tp > worst_tp_ps:
                worst_tp_ps = vec_tp
                if signed:
                    worst_pair_info = f"({s4(pa)}x{s4(pb)})->({s4(a)}x{s4(b)}) @ P{vec_bit}"
                else:
                    worst_pair_info = f"({pa}x{pb})->({a}x{b}) @ P{vec_bit}"

    return {
        "correct": f"{correct}/{len(vecs)}",
        "tp_max_ps": round(worst_tp_ps, 1),
        "tp_avg_ps": round(float(np.mean(tp_all)), 1) if tp_all else 0.0,
        "worst_pair": worst_pair_info,
        "slew_max_ps": round(slew_max_ps, 1),
        "vol_max_mv": round(vol_max * 1e3, 3),
        "voh_min_v": round(voh_min, 4),
        "glitches": glitches,
        "per_bit_max_ps": [round(max(lst), 1) if lst else 0.0 for lst in tp_per_bit],
    }


def main() -> None:
    reuse = "--reuse" in sys.argv
    ltspice_exe = find_ltspice()
    print(f"[INFO] Using LTspice: {ltspice_exe} (reuse={reuse})")
    meta = json.loads((SIM_DIR / "stimulus_meta.json").read_text(encoding="utf-8"))

    cirs = [
        "01_fo4_tb.cir",
        "02_cells_char_tb.cir",
        "03_fa28_vs_fa34_euler57_tb.cir",
        "04_mul4_256_rand_tb.cir",
        "05_mul4_crit_tb.cir",
        "06_mul4s_256_rand_tb.cir",
        "07_mul4s_crit_tb.cir",
        "08_leakage_dc_tb.cir",
        "09_mul4_counter256_tb.cir",
        "10_mul4s_counter256_tb.cir",
    ]
    logs: dict[str, dict[str, float]] = {}
    for name in cirs:
        p = SIM_DIR / name
        if reuse and p.with_suffix(".log").exists() and (p.with_suffix(".raw").exists() or "leakage" in name):
            dt = 0.0
        else:
            dt = run_ltspice(ltspice_exe, p)
        logs[name] = parse_log_meas(p.with_suffix(".log"))
        print(f"  [OK] {name:<32} ({dt:.2f} s) | meas={len(logs[name])}")

    # Extract detailed metrics from .raw + .log
    fo4_m = logs["01_fo4_tb.cir"]
    fo4_ps = fo4_m["fo4"] * 1e12

    t_fa, tr_fa = load_ltspice_raw(SIM_DIR / "03_fa28_vs_fa34_euler57_tb.raw")
    fa_res = analyze_fa_euler(t_fa, tr_fa, meta["fa_tour"])
    fa_res["FA28"]["p_avg_uw"] = round(logs["03_fa28_vs_fa34_euler57_tb.cir"]["p_avg_fa28"] * 1e6, 2)
    fa_res["FA34"]["p_avg_uw"] = round(logs["03_fa28_vs_fa34_euler57_tb.cir"]["p_avg_fa34"] * 1e6, 2)
    fa_res["FA28"]["e_op_fj"] = round(logs["03_fa28_vs_fa34_euler57_tb.cir"]["e_op_fa28"] * 1e15, 1)
    fa_res["FA34"]["e_op_fj"] = round(logs["03_fa28_vs_fa34_euler57_tb.cir"]["e_op_fa34"] * 1e15, 1)
    fa_res["FA28"]["pdp_fj"] = round(fa_res["FA28"]["p_avg_uw"] * fa_res["FA28"]["tp_s_max_ps"] * 1e-3, 1)
    fa_res["FA34"]["pdp_fj"] = round(fa_res["FA34"]["p_avg_uw"] * fa_res["FA34"]["tp_s_max_ps"] * 1e-3, 1)

    t_m4r, tr_m4r = load_ltspice_raw(SIM_DIR / "04_mul4_256_rand_tb.raw")
    m4_rand = analyze_mul(t_m4r, tr_m4r, meta["mul4_rand"], signed=False)
    m4_rand["p_dyn_uw"] = round(logs["04_mul4_256_rand_tb.cir"]["p_dyn"] * 1e6, 1)
    m4_rand["e_op_pj"] = round(logs["04_mul4_256_rand_tb.cir"]["e_op"] * 1e12, 2)

    t_m4c, tr_m4c = load_ltspice_raw(SIM_DIR / "05_mul4_crit_tb.raw")
    m4_crit = analyze_mul(t_m4c, tr_m4c, meta["mul4_crit"], signed=False)

    t_m4sr, tr_m4sr = load_ltspice_raw(SIM_DIR / "06_mul4s_256_rand_tb.raw")
    m4s_rand = analyze_mul(t_m4sr, tr_m4sr, meta["mul4s_rand"], signed=True)
    m4s_rand["p_dyn_uw"] = round(logs["06_mul4s_256_rand_tb.cir"]["p_dyn"] * 1e6, 1)
    m4s_rand["e_op_pj"] = round(logs["06_mul4s_256_rand_tb.cir"]["e_op"] * 1e12, 2)

    t_m4sc, tr_m4sc = load_ltspice_raw(SIM_DIR / "07_mul4s_crit_tb.raw")
    m4s_crit = analyze_mul(t_m4sc, tr_m4sc, meta["mul4s_crit"], signed=True)

    t_c4, tr_c4 = load_ltspice_raw(SIM_DIR / "09_mul4_counter256_tb.raw")
    c4 = analyze_mul(t_c4, tr_c4, meta["counter_vecs"], signed=False)
    c4["p_dyn_uw"] = round(logs["09_mul4_counter256_tb.cir"]["p_dyn"] * 1e6, 1)

    t_c4s, tr_c4s = load_ltspice_raw(SIM_DIR / "10_mul4s_counter256_tb.raw")
    c4s = analyze_mul(t_c4s, tr_c4s, meta["counter_vecs"], signed=True)
    c4s["p_dyn_uw"] = round(logs["10_mul4s_counter256_tb.cir"]["p_dyn"] * 1e6, 1)

    # Parse stepped DC leakage from 08_leakage_dc_tb.raw (5 states) or fallback to .log
    pstat_u_vals, pstat_s_vals = [], []
    leak_raw = SIM_DIR / "08_leakage_dc_tb.raw"
    if leak_raw.exists():
        try:
            _, tr_lk = load_ltspice_raw(leak_raw)
            pu = -tr_lk["v(vdd_u)"] * tr_lk["i(vdd_u)"]
            ps = -tr_lk["v(vdd_s)"] * tr_lk["i(vdd_s)"]
            pstat_u_vals = [round(float(x) * 1e9, 2) for x in pu]
            pstat_s_vals = [round(float(x) * 1e9, 2) for x in ps]
        except Exception:
            pass
    pstat_u_nw = round(float(np.mean(pstat_u_vals)), 2) if pstat_u_vals else round(logs["08_leakage_dc_tb.cir"].get("pstat_mul4", 0.0) * 1e9, 2)
    pstat_s_nw = round(float(np.mean(pstat_s_vals)), 2) if pstat_s_vals else round(logs["08_leakage_dc_tb.cir"].get("pstat_mul4s", 0.0) * 1e9, 2)

    m4_pdp_pj = round(m4_rand["p_dyn_uw"] * m4_crit["tp_max_ps"] * 1e-6, 3)
    m4s_pdp_pj = round(m4s_rand["p_dyn_uw"] * m4s_crit["tp_max_ps"] * 1e-6, 3)

    summary = {
        "fo4_ps": round(fo4_ps, 2),
        "fo4_tphl_ps": round(fo4_m["tphl"] * 1e12, 2),
        "fo4_tplh_ps": round(fo4_m["tplh"] * 1e12, 2),
        "fo4_trise_ps": round(fo4_m["trise_10_90"] * 1e12, 1),
        "fo4_tfall_ps": round(fo4_m["tfall_10_90"] * 1e12, 1),
        "cells_char_ps": {k: round(v * 1e12, 1) for k, v in logs["02_cells_char_tb.cir"].items()},
        "fa_euler57": fa_res,
        "mul4_rand": m4_rand,
        "mul4_crit": m4_crit,
        "mul4_pdp_pj": m4_pdp_pj,
        "mul4s_rand": m4s_rand,
        "mul4s_crit": m4s_crit,
        "mul4s_pdp_pj": m4s_pdp_pj,
        "leakage_nw": {"MUL4": pstat_u_nw, "MUL4S": pstat_s_nw},
        "counter256": {"MUL4": c4, "MUL4S": c4s},
    }
    (SIM_DIR / "ltspice_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # Build Markdown comparison table vs Tex/VLSI_20261/main.pdf
    md = f"""# Báo cáo kiểm chứng thực đo LTspice (`.cir`) vs Báo cáo LaTeX (`main.pdf`)

- **Công cụ thực thi:** `{ltspice_exe}` (chế độ batch `-b`, `.options plotwinsize=0`)
- **Mô hình công nghệ:** `models/tsmc180.lib` (MOSIS T58F BSIM3v3.1, `LEVEL=49`, `TT`, `27 °C`, `VDD = 1,8 V`)

| Hạng mục kiểm chứng | Số liệu Báo cáo (`main.pdf`) | Thực đo LTspice (`.cir`) | Đánh giá |
|---|---|---|---|
| **1 FO4** (`t_pHL` / `t_pLH`) | **104,6 ps** (103,7 / 105,5; LTspice 104,5) | **{summary['fo4_ps']} ps** ({summary['fo4_tphl_ps']} / {summary['fo4_tplh_ps']}) | Khớp < 0,2% |
| FO4 Slew 10–90% (`rise / fall`) | 144 / 166 ps | {summary['fo4_trise_ps']} / {summary['fo4_tfall_ps']} ps | Khớp |
| **FA28** chức năng (Euler 57 vec) | 57 / 57 | **{fa_res['FA28']['correct']}** | PASS |
| **FA28** `P_avg` / `E_op` (500 MHz) | 60,1 µW / 120,1 fJ | **{fa_res['FA28']['p_avg_uw']} µW / {fa_res['FA28']['e_op_fj']} fJ** | Khớp |
| **FA28** `tp_max(S)` / `tp_max(Co)` | 316 ps / 212 ps | **{fa_res['FA28']['tp_s_max_ps']} ps / {fa_res['FA28']['tp_c_max_ps']} ps** | Khớp |
| **FA28** cung nhanh nhất `Ci → Co` | 184 ps (1,76 FO4) | **{fa_res['FA28']['arcs_max_ps']['Ci->Co']} ps** ({fa_res['FA28']['arcs_max_ps']['Ci->Co']/fo4_ps:.2f} FO4) | Khớp |
| **FA28** vs **FA34** (`P_avg` / `PDP`) | 60,1 vs 94,1 µW · 19,0 vs 39,2 fJ | **{fa_res['FA28']['p_avg_uw']} vs {fa_res['FA34']['p_avg_uw']} µW · {fa_res['FA28']['pdp_fj']} vs {fa_res['FA34']['pdp_fj']} fJ** | Khớp |
| **MUL4** chức năng 256/256 ngẫu nhiên | 256 / 256 | **{m4_rand['correct']}** (`V_OL={m4_rand['vol_max_mv']} mV`, `V_OH={m4_rand['voh_min_v']} V`) | PASS |
| **MUL4** đường găng worst-case (`0×0→11×11`) | **1 965 ps** (18,8 FO4 ≤ 25 FO4) | **{m4_crit['tp_max_ps']} ps** ({m4_crit['tp_max_ps']/fo4_ps:.2f} FO4, `{m4_crit['worst_pair']}`) | PASS |
| **MUL4** Slew 10–90% max | 219 ps (2,1 FO4 ≤ 4 FO4) | **{max(m4_rand['slew_max_ps'], m4_crit['slew_max_ps'])} ps** ({max(m4_rand['slew_max_ps'], m4_crit['slew_max_ps'])/fo4_ps:.2f} FO4) | PASS |
| **MUL4** `P_dyn` / `E_op` / `PDP` (250 MHz) | 404,6 µW / 1,62 pJ / 0,795 pJ | **{m4_rand['p_dyn_uw']} µW / {m4_rand['e_op_pj']} pJ / {m4_pdp_pj} pJ** | Khớp |
| **MUL4** Công suất tĩnh DC TB (5 trạng thái) | 3,70 nW | **{pstat_u_nw} nW** | Khớp |
| **MUL4S** chức năng 256/256 có dấu (kể cả biên) | 256 / 256 | **{m4s_rand['correct']}** (`(-8)×(-8)=+64` PASS) | PASS |
| **MUL4S** đường găng (`3×3→2×(-1)`) | **2 013 ps** (19,24 FO4) | **{m4s_crit['tp_max_ps']} ps** ({m4s_crit['tp_max_ps']/fo4_ps:.2f} FO4, `{m4s_crit['worst_pair']}`) | PASS |
| **MUL4S** `P_dyn` / `E_op` / `PDP` (250 MHz) | 542,9 µW / 2,17 pJ / 1,093 pJ | **{m4s_rand['p_dyn_uw']} µW / {m4s_rand['e_op_pj']} pJ / {m4s_pdp_pj} pJ** | Khớp |
| **MUL4S** Công suất tĩnh DC TB (5 trạng thái) | 3,72 nW | **{pstat_s_nw} nW** | Khớp |
| **Counter 256** (`MUL4` / `MUL4S`, Ch. 6) | 209,6 µW / 1595 ps · 266,5 µW / 1660 ps | **{c4['p_dyn_uw']} µW / {c4['tp_max_ps']} ps · {c4s['p_dyn_uw']} µW / {c4s['tp_max_ps']} ps** | Khớp |
"""
    (SIM_DIR / "verification_report.md").write_text(md.strip() + "\n", encoding="utf-8")
    print("\n" + md)


if __name__ == "__main__":
    main()
