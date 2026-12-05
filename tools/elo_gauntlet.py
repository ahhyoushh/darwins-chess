#!/usr/bin/env python3
"""
Run multi-rung Stockfish 19 Elo gauntlet (1500, 1700, 1900; reusing 1320 from
runs/arena_summary.json) and fit Stockfish-UCI_Elo ratings via logistic MLE.
"""

import json
import math
import sys
from pathlib import Path

from scipy.optimize import minimize_scalar

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_arena import run_sf_match


def fit_logistic_elo(rungs):
    """
    Fit E[score] = 1 / (1 + 10^((r_sf - R) / 400)) by maximizing binomial log-likelihood.
    rungs: list of dicts with keys 'sf_elo', 'score', 'games'.
    Returns (elo_hat, ci95_halfwidth).
    """
    def neg_ll(r):
        total = 0.0
        for row in rungs:
            p = 1.0 / (1.0 + 10.0 ** ((row["sf_elo"] - r) / 400.0))
            p = min(max(p, 1e-9), 1.0 - 1e-9)
            s = row["score"]
            n = row["games"]
            total += s * math.log(p) + (n - s) * math.log(1.0 - p)
        return -total

    res = minimize_scalar(neg_ll, bounds=(400.0, 2800.0), method="bounded")
    r_hat = float(res.x)

    # Fisher information I(R) = sum n_i * (ln(10)/400)^2 * p_i * (1 - p_i)
    k = math.log(10.0) / 400.0
    fisher = 0.0
    for row in rungs:
        p = 1.0 / (1.0 + 10.0 ** ((row["sf_elo"] - r_hat) / 400.0))
        fisher += row["games"] * (k * k) * p * (1.0 - p)
    se = 1.0 / math.sqrt(max(fisher, 1e-12))
    return round(r_hat, 1), round(1.96 * se, 1)


def main():
    summary_path = Path("runs/arena_summary.json")
    summary = json.loads(summary_path.read_text())

    # Seed existing 1320 data (64 games each)
    existing_1320 = {r["label"]: r for r in summary["stockfish"]}

    contenders = [
        ("Gen 0 (Blank)", "runs/world_d3/gen_0000_anchor.genome", "depth 3", []),
        ("World A (1-ply)", "runs/world_d1/best_final.genome", "depth 3", [1500, 1700, 1900]),
        ("World B (3-ply)", "runs/world_d3/best_final.genome", "depth 3", [1500, 1700, 1900]),
        ("Textbook (eval.c)", "default", "depth 3", [1500, 1700, 1900]),
    ]

    gauntlet = {}
    for label, gpath, our_go, extra_elos in contenders:
        e1320 = existing_1320[label]
        w, d, l = e1320["elo1320_wdl"]
        rungs = [{
            "sf_elo": 1320,
            "wdl": [w, d, l],
            "games": w + d + l,
            "score": round(w + 0.5 * d, 1),
            "pct": round(e1320["elo1320_pct"], 4),
        }]

        for elo in extra_elos:
            ww, dd, ll, pct, plies = run_sf_match(
                gpath, our_go,
                {"Threads": "1", "Hash": "16", "UCI_LimitStrength": "true", "UCI_Elo": str(elo)},
                "movetime 30", 64, 8,
            )
            print(f"  {label:18s} @ {our_go} vs SF Elo {elo}: W={ww} D={dd} L={ll} ({pct*100:.1f}%) plies={plies:.1f}", flush=True)
            rungs.append({
                "sf_elo": elo,
                "wdl": [ww, dd, ll],
                "games": ww + dd + ll,
                "score": round(ww + 0.5 * dd, 1),
                "pct": round(pct, 4),
                "avg_plies": round(plies, 1),
            })

        # If any contender still scores >= 55% at 1900, extend one rung to 2100 so we bracket 50%
        if extra_elos and rungs[-1]["pct"] >= 0.55:
            elo = 2100
            ww, dd, ll, pct, plies = run_sf_match(
                gpath, our_go,
                {"Threads": "1", "Hash": "16", "UCI_LimitStrength": "true", "UCI_Elo": str(elo)},
                "movetime 30", 64, 8,
            )
            print(f"  {label:18s} @ {our_go} vs SF Elo {elo}: W={ww} D={dd} L={ll} ({pct*100:.1f}%) plies={plies:.1f}", flush=True)
            rungs.append({
                "sf_elo": elo,
                "wdl": [ww, dd, ll],
                "games": ww + dd + ll,
                "score": round(ww + 0.5 * dd, 1),
                "pct": round(pct, 4),
                "avg_plies": round(plies, 1),
            })

        elo_hat, ci95 = fit_logistic_elo(rungs)
        print(f"=> {label:18s} fitted Stockfish UCI_Elo = {elo_hat:.0f} +/- {ci95:.0f}", flush=True)
        gauntlet[label] = {
            "our_go": our_go,
            "elo_mle": elo_hat,
            "ci95": ci95,
            "rungs": rungs,
        }

    # Also measure Textbook @ depth 1 vs Elo 1320 so we can compare World A (native d1) directly
    ww, dd, ll, pct, plies = run_sf_match(
        "default", "depth 1",
        {"Threads": "1", "Hash": "16", "UCI_LimitStrength": "true", "UCI_Elo": "1320"},
        "movetime 30", 64, 8,
    )
    print(f"  Textbook (native)  @ depth 1 vs SF Elo 1320: W={ww} D={dd} L={ll} ({pct*100:.1f}%) plies={plies:.1f}", flush=True)
    d1_elo_txt, d1_ci_txt = fit_logistic_elo([{"sf_elo": 1320, "score": ww + 0.5 * dd, "games": ww + dd + ll}])
    wa_nat = summary["world_a_native_d1_vs_sf"]
    w0, d0, l0 = wa_nat["elo1320_wdl"]
    d1_elo_wa, d1_ci_wa = fit_logistic_elo([{"sf_elo": 1320, "score": w0 + 0.5 * d0, "games": w0 + d0 + l0}])

    summary["elo_gauntlet"] = gauntlet
    summary["depth1_vs_sf1320"] = {
        "World A (d1)": {"wdl": [w0, d0, l0], "pct": round(wa_nat["elo1320_pct"], 4), "elo_1pt": d1_elo_wa, "ci95": d1_ci_wa},
        "Textbook (d1)": {"wdl": [ww, dd, ll], "pct": round(pct, 4), "elo_1pt": d1_elo_txt, "ci95": d1_ci_txt, "avg_plies": round(plies, 1)},
    }
    summary_path.write_text(json.dumps(summary, indent=2) + "\n")
    print(f"Updated {summary_path}", flush=True)


if __name__ == "__main__":
    main()
