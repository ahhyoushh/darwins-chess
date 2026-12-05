#!/usr/bin/env python3
"""
Evaluate the 3x3 Depth-Horizon Study (d ∈ {1,2,3} × seeds {42,43,44}):
1) Material & PST summary stats (mean ± SD across 3 seeds)
2) Full 3x3 Cross-Depth Swap Matrix (`./ga --match`, 64g per seed = 192g per cell)
3) Stockfish 19 UCI_Elo ladder (1320, 1500, 1700, 1900 @ d3, 64g per rung per seed)
Writes `runs/horizon/horizon_summary.json`.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_arena import run_sf_match
from elo_gauntlet import fit_logistic_elo
from plot_blog import load_genome, default_textbook_genome

SEEDS = [42, 43, 44]
DEPTHS = [1, 2, 3]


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
        "pct": float(m.group(3)) / 100.0,
        "dec": float(m.group(4)) / 100.0,
        "avg_plies": float(m.group(5)),
    }


def compute_run_stats():
    _, txt_pst = default_textbook_genome()
    c4 = np.zeros((8, 8), dtype=bool)
    c4[3:5, 3:5] = True
    c16 = np.zeros((8, 8), dtype=bool)
    c16[2:6, 2:6] = True
    rim = np.ones((8, 8), dtype=bool)
    rim[1:7, 1:7] = False

    per_run = {}
    by_depth = {}
    for d in DEPTHS:
        rows = []
        for s in SEEDS:
            rdir = Path(f"runs/horizon/d{d}_s{s}")
            df = pd.read_csv(rdir / "evolution.csv")
            last = df.iloc[-1]
            mat, psts = load_genome(rdir / "best_final.genome")

            knight = psts["knight"]
            pawn = psts["pawn"]
            all_pst_sd = float(np.mean([psts[p].std() for p in psts]))
            k_corr = float(np.corrcoef(knight.flatten(), txt_pst["knight"].flatten())[0, 1])

            rec = {
                "depth": d,
                "seed": s,
                "wall_sec": round(float(df["gen_sec"].sum()), 1),
                "best_mat": mat,
                "elite_N": float(last["elite_N"]),
                "elite_B": float(last["elite_B"]),
                "elite_R": float(last["elite_R"]),
                "elite_Q": float(last["elite_Q"]),
                "elite_R_over_B": float(last["elite_R"] / max(last["elite_B"], 1.0)),
                "best_R_over_B": float(mat["rook"] / max(mat["bishop"], 1)),
                "knight_c4": float(knight[c4].mean()),
                "knight_c16": float(knight[c16].mean()),
                "knight_rim": float(knight[rim].mean()),
                "knight_r_txt": k_corr,
                "pawn_c4": float(pawn[c4].mean()),
                "pst_mean_sd": all_pst_sd,
            }
            per_run[f"d{d}_s{s}"] = rec
            rows.append(rec)

        def agg(key):
            vals = [r[key] for r in rows]
            return {"mean": round(float(np.mean(vals)), 2), "sd": round(float(np.std(vals, ddof=1)), 2)}

        by_depth[str(d)] = {
            "elite_N": agg("elite_N"),
            "elite_B": agg("elite_B"),
            "elite_R": agg("elite_R"),
            "elite_Q": agg("elite_Q"),
            "elite_R_over_B": agg("elite_R_over_B"),
            "knight_c4": agg("knight_c4"),
            "knight_c16": agg("knight_c16"),
            "knight_rim": agg("knight_rim"),
            "knight_r_txt": agg("knight_r_txt"),
            "pst_mean_sd": agg("pst_mean_sd"),
            "wall_sec": agg("wall_sec"),
        }
    return per_run, by_depth


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-sf", action="store_true")
    args = ap.parse_args()

    per_run, by_depth = compute_run_stats()

    print("=== Phase A1: 3x3 Cross-Depth Swap Matrix & vs. eval.c ===", flush=True)
    swap_pairs = [(1, 2), (1, 3), (2, 3)]
    pairwise = {}  # key: f"arena_d{da}_vs_d{db}_play_d{dp}"
    vs_evalc = {}  # key: f"d{da}_vs_evalc_play_d{dp}"

    for dp in DEPTHS:
        for da, db in swap_pairs:
            seed_scores = []
            tot_pts = 0.0
            tot_g = 0
            for s in SEEDS:
                pa = f"runs/horizon/d{da}_s{s}/best_final.genome"
                pb = f"runs/horizon/d{db}_s{s}/best_final.genome"
                r = run_ga_match(pa, dp, pb, dp, games=64, threads=16)
                seed_scores.append(round(r["pct"] * 100.0, 2))
                tot_pts += r["pts"]
                tot_g += r["games"]
            key = f"d{da}_vs_d{db}_at_d{dp}"
            pairwise[key] = {
                "da": da, "db": db, "play_depth": dp,
                "seed_pcts": seed_scores,
                "mean_pct": round(100.0 * tot_pts / tot_g, 2),
                "sd_pct": round(float(np.std(seed_scores, ddof=1)), 2),
                "pts": tot_pts, "games": tot_g,
            }

        for da in DEPTHS:
            seed_scores = []
            tot_pts = 0.0
            tot_g = 0
            for s in SEEDS:
                pa = f"runs/horizon/d{da}_s{s}/best_final.genome"
                r = run_ga_match(pa, dp, "default", dp, games=64, threads=16)
                seed_scores.append(round(r["pct"] * 100.0, 2))
                tot_pts += r["pts"]
                tot_g += r["games"]
            key = f"d{da}_vs_evalc_at_d{dp}"
            vs_evalc[key] = {
                "da": da, "play_depth": dp,
                "seed_pcts": seed_scores,
                "mean_pct": round(100.0 * tot_pts / tot_g, 2),
                "sd_pct": round(float(np.std(seed_scores, ddof=1)), 2),
                "pts": tot_pts, "games": tot_g,
            }

    sf_results = {}
    sf_by_depth = {}
    if not args.skip_sf:
        print("\n=== Phase A2: Stockfish 19 Elo Ladder Across All 9 Runs (all @ depth 3) ===", flush=True)
        arena_path = Path("runs/arena_summary.json")
        arena = json.loads(arena_path.read_text()) if arena_path.exists() else {}
        cached_d3_s42 = arena.get("elo_gauntlet", {}).get("Pure-GA (Sym+BLX)")

        for d in DEPTHS:
            elos = []
            for s in SEEDS:
                tag = f"d{d}_s{s}"
                if d == 3 and s == 42 and cached_d3_s42:
                    sf_results[tag] = cached_d3_s42
                    elos.append(cached_d3_s42["elo_mle"])
                    print(f"  {tag} (cached): UCI_Elo = {cached_d3_s42['elo_mle']:.1f} +/- {cached_d3_s42['ci95']:.1f}", flush=True)
                    continue

                gpath = f"runs/horizon/{tag}/best_final.genome"
                rungs = []
                for elo in [1320, 1500, 1700, 1900]:
                    ww, dd, ll, pct, plies = run_sf_match(
                        gpath, "depth 3",
                        {"Threads": "1", "Hash": "16", "UCI_LimitStrength": "true", "UCI_Elo": str(elo)},
                        "movetime 30", 64, 8
                    )
                    print(f"  {tag} @ d3 vs SF {elo}: W={ww} D={dd} L={ll} ({pct*100:.1f}%)", flush=True)
                    rungs.append({
                        "sf_elo": elo, "wdl": [ww, dd, ll],
                        "games": ww + dd + ll, "score": round(ww + 0.5 * dd, 1),
                        "pct": round(pct, 4), "avg_plies": round(plies, 1),
                    })
                elo_hat, ci95 = fit_logistic_elo(rungs)
                print(f"=> {tag} fitted Stockfish UCI_Elo = {elo_hat:.1f} +/- {ci95:.1f}", flush=True)
                sf_results[tag] = {"our_go": "depth 3", "elo_mle": elo_hat, "ci95": ci95, "rungs": rungs}
                elos.append(elo_hat)

            sf_by_depth[str(d)] = {
                "seed_elos": elos,
                "mean_elo": round(float(np.mean(elos)), 1),
                "sd_elo": round(float(np.std(elos, ddof=1)), 1),
            }

    out = Path("runs/horizon/horizon_summary.json")
    out.write_text(json.dumps({
        "per_run": per_run,
        "by_depth": by_depth,
        "pairwise_swap": pairwise,
        "vs_evalc": vs_evalc,
        "stockfish_per_run": sf_results,
        "stockfish_by_depth": sf_by_depth,
    }, indent=2) + "\n")
    print(f"\nSaved {out}", flush=True)


if __name__ == "__main__":
    main()
