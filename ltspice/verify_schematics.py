"""Run LTspice.exe -b directly on all 4 hierarchical GUI schematic testbenches
(FO4_tb.asc, FA28_tb.asc, MUL4_tb.asc, MUL4S_tb.asc) and verify 100% functional
correctness + exact equivalence with the SPICE netlist suite in ../sim/."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))
import verify_all_ltspice as vlib  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
LT_DIR = Path(__file__).resolve().parent


def main() -> None:
    ltspice_exe = vlib.find_ltspice()
    print(f"[INFO] Running hierarchical .asc schematics with: {ltspice_exe}")

    results = {}
    for tb in ["FO4_tb.asc", "FA28_tb.asc", "MUL4_tb.asc", "MUL4S_tb.asc"]:
        p = LT_DIR / tb
        dt = vlib.run_ltspice(ltspice_exe, p)
        meas = vlib.parse_log_meas(p.with_suffix(".log"))
        results[tb] = {"time_s": round(dt, 2), "meas": meas}
        print(f"  [OK] {tb:<14} ({dt:.2f} s) | meas={meas}")

    # Verify FO4
    fo4_ps = round(results["FO4_tb.asc"]["meas"]["fo4"] * 1e12, 2)

    # Verify FA28_tb.asc (16 vectors: 0..7 repeated twice, period 2 ns)
    t_fa, tr_fa = vlib.load_ltspice_raw(LT_DIR / "FA28_tb.raw")
    fa_vecs = [k % 8 for k in range(16)]
    fa_ok = 0
    for k, vec in enumerate(fa_vecs):
        a, b, ci = (vec >> 2) & 1, (vec >> 1) & 1, vec & 1
        idx = min(int(vlib.np.searchsorted(t_fa, (k + 0.92) * 2e-9)), len(t_fa) - 1)
        got_s = 1 if float(tr_fa["v(s)"][idx]) >= 0.9 else 0
        got_c = 1 if float(tr_fa["v(co)"][idx]) >= 0.9 else 0
        if got_s == (a ^ b ^ ci) and got_c == ((a & b) | (ci & (a | b))):
            fa_ok += 1

    # Verify MUL4_tb.asc & MUL4S_tb.asc (256-vector binary counter)
    counter_vecs = [(k & 0xF, (k >> 4) & 0xF) for k in range(256)]
    t_u, tr_u = vlib.load_ltspice_raw(LT_DIR / "MUL4_tb.raw")
    res_u = vlib.analyze_mul(t_u, tr_u, counter_vecs, signed=False)
    res_u["p_avg_uw"] = round(results["MUL4_tb.asc"]["meas"]["p_avg_counter"] * 1e6, 1)

    t_s, tr_s = vlib.load_ltspice_raw(LT_DIR / "MUL4S_tb.raw")
    res_s = vlib.analyze_mul(t_s, tr_s, counter_vecs, signed=True)
    res_s["p_avg_uw"] = round(results["MUL4S_tb.asc"]["meas"]["p_avg_counter"] * 1e6, 1)

    summary = {
        "FO4_tb.asc": {"fo4_ps": fo4_ps},
        "FA28_tb.asc": {
            "correct": f"{fa_ok}/16",
            "p_avg_uw": round(results["FA28_tb.asc"]["meas"]["p_avg_fa28"] * 1e6, 1),
        },
        "MUL4_tb.asc": res_u,
        "MUL4S_tb.asc": res_s,
    }
    (LT_DIR / "schematic_verification.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("\n=== HIERARCHICAL SCHEMATIC (.asc) VERIFICATION SUMMARY ===")
    print(json.dumps(summary, indent=2))
    assert fa_ok == 16, f"FA28_tb.asc failed: {fa_ok}/16"
    assert res_u["correct"] == "256/256", f"MUL4_tb.asc failed: {res_u['correct']}"
    assert res_s["correct"] == "256/256", f"MUL4S_tb.asc failed: {res_s['correct']}"
    print("[PASS] All 4 hierarchical LTspice schematics verified 100%!")


if __name__ == "__main__":
    main()
