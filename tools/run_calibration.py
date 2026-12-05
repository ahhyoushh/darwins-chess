#!/usr/bin/env python3
"""
Run the Brain-Swap Matrix (`./ga --match`) and Stockfish 19 external
calibration (`tools/eval_arena.py`) to populate `runs/arena_summary.json`.
"""

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_arena import run_sf_match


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
        raise RuntimeError(f"Could not parse ga --match output: {line}")
    pts = float(m.group(1))
    total = int(m.group(2))
    pct = float(m.group(3)) / 100.0
    dec = float(m.group(4)) / 100.0
    avg_plies = float(m.group(5))
    return pts, total, pct, dec, avg_plies


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench-only", action="store_true", help="Benchmark 16 SF games to estimate runtime")
    ap.add_argument("--sf-games", type=int, default=32)
    ap.add_argument("--swap-games", type=int, default=64)
    ap.add_argument("--sf-go", default="movetime 30")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--threads", type=int, default=16)
    args = ap.parse_args()

    d1_best = "runs/world_d1/best_final.genome"
    d3_best = "runs/world_d3/best_final.genome"
    g0_anchor = "runs/world_d3/gen_0000_anchor.genome"

    if args.bench_only:
        t0 = time.monotonic()
        w, d, l, pct, plies = run_sf_match(
            "default", "depth 3", {"Threads": "1", "Hash": "16", "Skill Level": "0"},
            args.sf_go, 16, args.workers
        )
        dt = time.monotonic() - t0
        print(f"Bench default@d3 vs SF Skill 0 (16g): W={w} D={d} L={l} ({pct*100:.1f}%) plies={plies:.1f} in {dt:.2f}s")
        print(f"Projected 8 x {args.sf_games}-game SF matches: ~{dt * (args.sf_games / 16.0) * 8:.1f}s")
        return

    print("=== Phase 4A: Brain-Swap Matrix (64 games each, 32 held-out openings x2 colors) ===", flush=True)
    swap_specs = [
        ("World A (d1) vs World B (d3)  @ depth 1", d1_best, 1, d3_best, 1, "#EA580C"),
        ("World B (d3) vs World A (d1)  @ depth 3", d3_best, 3, d1_best, 3, "#1D4ED8"),
        ("World A (d1) vs Textbook      @ depth 1", d1_best, 1, "default", 1, "#F97316"),
        ("World B (d3) vs Textbook      @ depth 1", d3_best, 1, "default", 1, "#60A5FA"),
        ("World A (d1) vs Textbook      @ depth 3", d1_best, 3, "default", 3, "#FB923C"),
        ("World B (d3) vs Textbook      @ depth 3", d3_best, 3, "default", 3, "#2563EB"),
    ]

    brain_swap = []
    for label, pa, da, pb, db, color in swap_specs:
        pts, total, pct, dec, plies = run_ga_match(pa, da, pb, db, games=args.swap_games, threads=args.threads)
        brain_swap.append({
            "label": label,
            "score_pct": round(pct, 4),
            "pts": pts,
            "games": total,
            "decisive_rate": round(dec, 4),
            "avg_plies": round(plies, 1),
            "detail": f"{pts:.1f}/{total}, dec {dec*100:.0f}%",
            "color": color,
        })

    print("\n=== Phase 4B: External Stockfish 19 Calibration ===", flush=True)
    sf_specs = [
        ("Gen 0 (Blank)", g0_anchor, "depth 3"),
        ("World A (1-ply)", d1_best, "depth 3"),
        ("World B (3-ply)", d3_best, "depth 3"),
        ("Textbook (eval.c)", "default", "depth 3"),
    ]

    stockfish = []
    for label, gpath, our_go in sf_specs:
        w0, d0, l0, p0, pl0 = run_sf_match(
            gpath, our_go, {"Threads": "1", "Hash": "16", "Skill Level": "0"},
            args.sf_go, args.sf_games, args.workers
        )
        print(f"  {label:18s} @ {our_go} vs SF Skill 0 : W={w0} D={d0} L={l0} ({p0*100:.1f}%) plies={pl0:.1f}", flush=True)

        w1, d1, l1, p1, pl1 = run_sf_match(
            gpath, our_go, {"Threads": "1", "Hash": "16", "UCI_LimitStrength": "true", "UCI_Elo": "1320"},
            args.sf_go, args.sf_games, args.workers
        )
        print(f"  {label:18s} @ {our_go} vs SF Elo 1320: W={w1} D={d1} L={l1} ({p1*100:.1f}%) plies={pl1:.1f}", flush=True)

        stockfish.append({
            "label": label,
            "our_go": our_go,
            "skill0_pct": round(p0, 4),
            "skill0_wdl": [w0, d0, l0],
            "elo1320_pct": round(p1, 4),
            "elo1320_wdl": [w1, d1, l1],
        })

    # Also evaluate World A at its native depth 1 for completeness in summary JSON
    w0, d0, l0, p0, pl0 = run_sf_match(
        d1_best, "depth 1", {"Threads": "1", "Hash": "16", "Skill Level": "0"},
        args.sf_go, args.sf_games, args.workers
    )
    w1, d1, l1, p1, pl1 = run_sf_match(
        d1_best, "depth 1", {"Threads": "1", "Hash": "16", "UCI_LimitStrength": "true", "UCI_Elo": "1320"},
        args.sf_go, args.sf_games, args.workers
    )
    print(f"  World A (native)   @ depth 1 vs SF Skill 0 : W={w0} D={d0} L={l0} ({p0*100:.1f}%) plies={pl0:.1f}", flush=True)
    print(f"  World A (native)   @ depth 1 vs SF Elo 1320: W={w1} D={d1} L={l1} ({p1*100:.1f}%) plies={pl1:.1f}", flush=True)

    summary = {
        "brain_swap": brain_swap,
        "stockfish": stockfish,
        "world_a_native_d1_vs_sf": {
            "skill0_pct": round(p0, 4),
            "skill0_wdl": [w0, d0, l0],
            "elo1320_pct": round(p1, 4),
            "elo1320_wdl": [w1, d1, l1],
        },
    }

    out = Path("runs/arena_summary.json")
    out.write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nSaved {out}", flush=True)


if __name__ == "__main__":
    main()
