#!/usr/bin/env python3
"""
Evaluate runs/world_d3_purega/best_final.genome against Stockfish 19
(Skill 0 + UCI_Elo 1320, 1500, 1700, 1900) and record into runs/arena_summary.json.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_arena import run_sf_match
from elo_gauntlet import fit_logistic_elo


def run_ga_match(path_a, depth_a, path_b, depth_b, games=64, threads=16):
    cmd = [
        "./ga", "--match", path_a, str(depth_a), path_b, str(depth_b),
        "--games", str(games), "--threads", str(threads),
    ]
    res = subprocess.run(cmd, check=True, capture_output=True, text=True)
    line = res.stdout.strip().splitlines()[-1]
    print(" ", line, flush=True)
    m = re.search(r":\s*([\d.]+)\s*/\s*(\d+)\s*\(([\d.]+)%\)\s*\|\s*dec=([\d.]+)%\s*avg_plies=([\d.]+)", line)
    if not m:
        raise RuntimeError(f"Parse error: {line}")
    return {
        "pts": float(m.group(1)),
        "games": int(m.group(2)),
        "score_pct": round(float(m.group(3)) / 100.0, 4),
        "decisive_rate": round(float(m.group(4)) / 100.0, 4),
        "avg_plies": round(float(m.group(5)), 1),
    }


def main():
    summary_path = Path("runs/arena_summary.json")
    summary = json.loads(summary_path.read_text())

    pg = "runs/world_d3_purega/best_final.genome"
    wb = "runs/world_d3/best_final.genome"
    wa = "runs/world_d1/best_final.genome"

    print("=== Pure-GA Head-to-Head Matrix (64 games each) ===", flush=True)
    purega_matches = {
        "purega_vs_world_b_d3": run_ga_match(pg, 3, wb, 3),
        "purega_vs_world_a_d3": run_ga_match(pg, 3, wa, 3),
        "purega_vs_textbook_d3": run_ga_match(pg, 3, "default", 3),
        "purega_vs_textbook_d1": run_ga_match(pg, 1, "default", 1),
        "purega_vs_gen0_d3": run_ga_match(pg, 3, "runs/world_d3_purega/gen_0000_anchor.genome", 3),
    }

    print("\n=== Pure-GA Stockfish 19 Calibration (64 games each) ===", flush=True)
    w0, d0, l0, p0, pl0 = run_sf_match(
        pg, "depth 3", {"Threads": "1", "Hash": "16", "Skill Level": "0"},
        "movetime 30", 64, 8
    )
    print(f"  Pure-GA @ depth 3 vs SF Skill 0 : W={w0} D={d0} L={l0} ({p0*100:.1f}%) plies={pl0:.1f}", flush=True)

    rungs = []
    for elo in [1320, 1500, 1700, 1900]:
        ww, dd, ll, pct, plies = run_sf_match(
            pg, "depth 3", {"Threads": "1", "Hash": "16", "UCI_LimitStrength": "true", "UCI_Elo": str(elo)},
            "movetime 30", 64, 8
        )
        print(f"  Pure-GA @ depth 3 vs SF Elo {elo}: W={ww} D={dd} L={ll} ({pct*100:.1f}%) plies={plies:.1f}", flush=True)
        rungs.append({
            "sf_elo": elo,
            "wdl": [ww, dd, ll],
            "games": ww + dd + ll,
            "score": round(ww + 0.5 * dd, 1),
            "pct": round(pct, 4),
            "avg_plies": round(plies, 1),
        })

    if rungs[-1]["pct"] >= 0.55:
        ww, dd, ll, pct, plies = run_sf_match(
            pg, "depth 3", {"Threads": "1", "Hash": "16", "UCI_LimitStrength": "true", "UCI_Elo": "2100"},
            "movetime 30", 64, 8
        )
        print(f"  Pure-GA @ depth 3 vs SF Elo 2100: W={ww} D={dd} L={ll} ({pct*100:.1f}%) plies={plies:.1f}", flush=True)
        rungs.append({
            "sf_elo": 2100,
            "wdl": [ww, dd, ll],
            "games": ww + dd + ll,
            "score": round(ww + 0.5 * dd, 1),
            "pct": round(pct, 4),
            "avg_plies": round(plies, 1),
        })

    elo_hat, ci95 = fit_logistic_elo(rungs)
    print(f"=> Pure-GA (Sym+BLX) fitted Stockfish UCI_Elo = {elo_hat:.1f} +/- {ci95:.1f}", flush=True)

    # Also check Pure-GA @ depth 1 vs SF Elo 1320
    w1, d1, l1, p1, pl1 = run_sf_match(
        pg, "depth 1", {"Threads": "1", "Hash": "16", "UCI_LimitStrength": "true", "UCI_Elo": "1320"},
        "movetime 30", 64, 8
    )
    print(f"  Pure-GA @ depth 1 vs SF Elo 1320: W={w1} D={d1} L={l1} ({p1*100:.1f}%) plies={pl1:.1f}", flush=True)
    d1_elo, d1_ci = fit_logistic_elo([{"sf_elo": 1320, "score": w1 + 0.5 * d1, "games": w1 + d1 + l1}])

    summary["purega_matches"] = purega_matches
    summary["stockfish"] = [r for r in summary["stockfish"] if r["label"] != "Pure-GA (Sym+BLX)"]
    summary["stockfish"].append({
        "label": "Pure-GA (Sym+BLX)",
        "our_go": "depth 3",
        "skill0_pct": round(p0, 4),
        "skill0_wdl": [w0, d0, l0],
        "elo1320_pct": rungs[0]["pct"],
        "elo1320_wdl": rungs[0]["wdl"],
    })
    summary["elo_gauntlet"]["Pure-GA (Sym+BLX)"] = {
        "our_go": "depth 3",
        "elo_mle": elo_hat,
        "ci95": ci95,
        "rungs": rungs,
    }
    summary["depth1_vs_sf1320"]["Pure-GA (d1)"] = {
        "wdl": [w1, d1, l1],
        "pct": round(p1, 4),
        "elo_1pt": d1_elo,
        "ci95": d1_ci,
        "avg_plies": round(pl1, 1),
    }

    summary_path.write_text(json.dumps(summary, indent=2) + "\n")
    print(f"Updated {summary_path}", flush=True)


if __name__ == "__main__":
    main()
