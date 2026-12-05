#!/usr/bin/env python3
"""
Generate lowkey, publication-grade research figures and an Excalidraw/SVG
pipeline diagram from runs/horizon/ (d ∈ {1,2,3} × seeds {42,43,44}) and
baseline ablation runs in runs/world_d1, runs/world_d3, runs/arena_summary.json.
"""

import json
import subprocess
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Inter Variable", "Inter", "DejaVu Sans"],
    "font.size": 10.5,
    "axes.titlesize": 11.8,
    "axes.titleweight": "bold",
    "axes.labelsize": 10.2,
    "axes.edgecolor": "#CBD5E1",
    "axes.linewidth": 0.9,
    "axes.facecolor": "#FFFFFF",
    "figure.facecolor": "#FAF9F6",
    "savefig.facecolor": "#FAF9F6",
    "xtick.color": "#334155",
    "ytick.color": "#334155",
    "text.color": "#0F172A",
    "grid.color": "#E2E8F0",
    "grid.linestyle": "--",
    "grid.linewidth": 0.7,
    "axes.spines.top": False,
    "axes.spines.right": False,
})

COLORS = {
    "Q": "#DC2626",  # crimson
    "R": "#2563EB",  # royal blue
    "B": "#059669",  # emerald
    "N": "#D97706",  # amber
    "P": "#64748B",  # slate
    "d1": "#EA580C", # orange (depth 1)
    "d2": "#0284C7", # sky blue (depth 2)
    "d3": "#0D9488", # teal (depth 3)
    "cons": "#7C3AED", # purple (d3 3-seed mean)
    "txt": "#334155", # dark slate (eval.c)
    "g0": "#94A3B8",  # muted slate (Gen 0)
}


def load_genome(path):
    mat = {}
    psts = {}
    cur_piece = None
    rows = []
    with open(path) as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("material "):
                vals = [int(x) for x in line.split()[1:]]
                mat = dict(zip(["pawn", "knight", "bishop", "rook", "queen"], vals))
            elif line.startswith("pst "):
                if cur_piece and len(rows) == 8:
                    psts[cur_piece] = np.array(rows, dtype=float)
                cur_piece = line.split()[1]
                rows = []
            else:
                rows.append([int(x) for x in line.split()])
        if cur_piece and len(rows) == 8:
            psts[cur_piece] = np.array(rows, dtype=float)
    return mat, psts


def default_textbook_genome():
    mat = {"pawn": 100, "knight": 320, "bishop": 330, "rook": 500, "queen": 900}
    psts = {
        "pawn": np.array([
            [ 0,  0,  0,  0,  0,  0,  0,  0],
            [ 5, 10, 10,-20,-20, 10, 10,  5],
            [ 5, -5,-10,  0,  0,-10, -5,  5],
            [ 0,  0,  0, 20, 20,  0,  0,  0],
            [ 5,  5, 10, 25, 25, 10,  5,  5],
            [10, 10, 20, 30, 30, 20, 10, 10],
            [50, 50, 50, 50, 50, 50, 50, 50],
            [ 0,  0,  0,  0,  0,  0,  0,  0],
        ], dtype=float),
        "knight": np.array([
            [-50,-40,-30,-30,-30,-30,-40,-50],
            [-40,-20,  0,  5,  5,  0,-20,-40],
            [-30,  5, 10, 15, 15, 10,  5,-30],
            [-30,  0, 15, 20, 20, 15,  0,-30],
            [-30,  5, 15, 20, 20, 15,  5,-30],
            [-30,  0, 10, 15, 15, 10,  0,-30],
            [-40,-20,  0,  0,  0,  0,-20,-40],
            [-50,-40,-30,-30,-30,-30,-40,-50],
        ], dtype=float),
        "bishop": np.array([
            [-20,-10,-10,-10,-10,-10,-10,-20],
            [-10,  5,  0,  0,  0,  0,  5,-10],
            [-10, 10, 10, 10, 10, 10, 10,-10],
            [-10,  0, 10, 10, 10, 10,  0,-10],
            [-10,  5,  5, 10, 10,  5,  5,-10],
            [-10,  0,  5, 10, 10,  5,  0,-10],
            [-10,  0,  0,  0,  0,  0,  0,-10],
            [-20,-10,-10,-10,-10,-10,-10,-20],
        ], dtype=float),
        "rook": np.array([
            [ 0,  0,  5, 10, 10,  5,  0,  0],
            [-5,  0,  0,  0,  0,  0,  0, -5],
            [-5,  0,  0,  0,  0,  0,  0, -5],
            [-5,  0,  0,  0,  0,  0,  0, -5],
            [-5,  0,  0,  0,  0,  0,  0, -5],
            [-5,  0,  0,  0,  0,  0,  0, -5],
            [ 5, 10, 10, 10, 10, 10, 10,  5],
            [ 0,  0,  5, 10, 10,  5,  0,  0],
        ], dtype=float),
        "queen": np.array([
            [-20,-10,-10, -5, -5,-10,-10,-20],
            [-10,  0,  0,  0,  0,  0,  0,-10],
            [-10,  0,  5,  5,  5,  5,  0,-10],
            [ -5,  0,  5,  5,  5,  5,  0, -5],
            [  0,  0,  5,  5,  5,  5,  0, -5],
            [-10,  5,  5,  5,  5,  5,  5,-10],
            [-10,  0,  5,  0,  0,  0,  0,-10],
            [-20,-10,-10, -5, -5,-10,-10,-20],
        ], dtype=float),
        "king": np.array([
            [ 20, 30, 10,  0,  0, 10, 30, 20],
            [ 20, 20,  0,  0,  0,  0, 20, 20],
            [-10,-20,-20,-20,-20,-20,-20,-10],
            [-20,-30,-30,-40,-40,-30,-30,-20],
            [-30,-40,-40,-50,-50,-40,-40,-30],
            [-30,-40,-40,-50,-50,-40,-40,-30],
            [-30,-40,-40,-50,-50,-40,-40,-30],
            [-30,-40,-40,-50,-50,-40,-40,-30],
        ], dtype=float),
    }
    return mat, psts


def save_fig(fig, out_dir, name):
    for ext in ("png", "svg"):
        fig.savefig(out_dir / f"{name}.{ext}", dpi=300, bbox_inches="tight")
    plt.close(fig)


def draw_experiment_diagram(out_dir):
    W, H = 1180, 565

    def card(x, y, w, h, title, line1, line2, fill, stroke, title_col):
        return f"""
        <g>
          <rect x="{x+5}" y="{y+5}" width="{w}" height="{h}" rx="15" fill="#E2E8F0" opacity="0.55"/>
          <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="15" fill="{fill}" stroke="{stroke}" stroke-width="2.2"/>
          <text x="{x + w/2}" y="{y + h*0.34}" text-anchor="middle" font-family="Inter Variable, Inter, DejaVu Sans, sans-serif" font-size="16.5" font-weight="700" fill="{title_col}">{title}</text>
          <text x="{x + w/2}" y="{y + h*0.61}" text-anchor="middle" font-family="Inter Variable, Inter, DejaVu Sans, sans-serif" font-size="13" fill="#334155">{line1}</text>
          <text x="{x + w/2}" y="{y + h*0.81}" text-anchor="middle" font-family="Inter Variable, Inter, DejaVu Sans, sans-serif" font-size="12.5" fill="#475569">{line2}</text>
        </g>"""

    svg = f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
  <defs>
    <marker id="arrow" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto">
      <path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#475569"/>
    </marker>
  </defs>

  <rect width="{W}" height="{H}" fill="#FAF9F6"/>

  <text x="{W/2}" y="40" text-anchor="middle" font-family="Inter Variable, Inter, DejaVu Sans, sans-serif" font-size="21" font-weight="700" fill="#0F172A">Multi-Seed Search-Horizon GA Pipeline</text>
  <text x="{W/2}" y="66" text-anchor="middle" font-family="Inter Variable, Inter, DejaVu Sans, sans-serif" font-size="13.5" fill="#475569">Random Gen-0 genomes (Pawn = 100 pinned, 188 symmetric weights, BLX-0.25, draw 0.35) evolved at depths 1, 2, 3</text>

  <line x1="286" y1="275" x2="342" y2="275" stroke="#475569" stroke-width="2.2"/>
  <line x1="342" y1="150" x2="342" y2="400" stroke="#475569" stroke-width="2.2"/>
  <path d="M 342 150 L 392 150" fill="none" stroke="#475569" stroke-width="2.2" marker-end="url(#arrow)"/>
  <path d="M 342 275 L 392 275" fill="none" stroke="#475569" stroke-width="2.2" marker-end="url(#arrow)"/>
  <path d="M 342 400 L 392 400" fill="none" stroke="#475569" stroke-width="2.2" marker-end="url(#arrow)"/>

  <line x1="704" y1="150" x2="760" y2="150" stroke="#475569" stroke-width="2.2"/>
  <line x1="704" y1="275" x2="760" y2="275" stroke="#475569" stroke-width="2.2"/>
  <line x1="704" y1="400" x2="760" y2="400" stroke="#475569" stroke-width="2.2"/>
  <line x1="760" y1="150" x2="760" y2="400" stroke="#475569" stroke-width="2.2"/>
  <path d="M 760 205 L 814 205" fill="none" stroke="#475569" stroke-width="2.2" marker-end="url(#arrow)"/>
  <path d="M 760 345 L 814 345" fill="none" stroke="#475569" stroke-width="2.2" marker-end="url(#arrow)"/>

  {card(46, 212, 240, 126, "Gen 0: Random Init", "3 seeds × 32 genomes", "N,B,R,Q ≈ 0  ·  PSTs ≈ 0", "#F1F5F9", "#334155", "#0F172A")}

  {card(400, 98, 304, 104, "Depth 1 (3 seeds × 120g)", "1-ply + qsearch  ·  ends MAX", "~1.3 min/seed · 30,720 games/seed", "#FFF7ED", "#EA580C", "#9A3412")}
  {card(400, 223, 304, 104, "Depth 2 (3 seeds × 120g)", "2-ply + qsearch  ·  ends MIN", "~4.0 min/seed · 30,720 games/seed", "#F0F9FF", "#0284C7", "#075985")}
  {card(400, 348, 304, 104, "Depth 3 (3 seeds × 120g)", "3-ply + qsearch  ·  ends MAX", "~20 min/seed · 30,720 games/seed", "#F0FDFA", "#0D9488", "#115E59")}

  {card(822, 148, 310, 114, "Stockfish 19 Elo Ladder", "All 9 seeds @ depth 3 + 3-seed mean", "UCI_Elo 1320–1900 (64g / rung)", "#F0FDF4", "#15803D", "#166534")}
  {card(822, 288, 310, 114, "3×3 Cross-Depth & eval.c", "Tested in d1, d2, d3 arenas", "192 games per cell (64g × 3 seeds)", "#FDF2F8", "#BE185D", "#9D174D")}

  <rect x="230" y="482" width="644" height="58" rx="12" fill="#FFFFFF" stroke="#94A3B8" stroke-width="1.5" stroke-dasharray="6 4"/>
  <text x="552" y="504" text-anchor="middle" font-family="Inter Variable, Inter, DejaVu Sans, sans-serif" font-size="12.5" font-weight="700" fill="#334155">Baseline Ablation Also Logged (seed 42, unconstrained 388 wts, draw 0.50 @ d1 &amp; d3)</text>
  <text x="552" y="525" text-anchor="middle" font-family="Inter Variable, Inter, DejaVu Sans, sans-serif" font-size="12" fill="#64748B">Per-gen loop: 32 openings, isolated per-side TTs → Top-25% elites → Tournament + Crossover + Mutation</text>
</svg>
"""
    svg_path = out_dir / "fig0_experiment_diagram.svg"
    png_path = out_dir / "fig0_experiment_diagram.png"
    svg_path.write_text(svg)
    subprocess.run([
        "inkscape", str(svg_path),
        "--export-type=png", f"--export-filename={png_path}", "--export-dpi=300",
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    elements = []

    def add_ex_rect(eid, x, y, w, h, bg, stroke, txt):
        elements.append({
            "id": eid, "type": "rectangle", "x": x, "y": y, "width": w, "height": h,
            "angle": 0, "strokeColor": stroke, "backgroundColor": bg, "fillStyle": "solid",
            "strokeWidth": 2, "strokeStyle": "solid", "roughness": 1, "opacity": 100,
            "roundness": {"type": 3}, "boundElements": [], "isDeleted": False,
        })
        elements.append({
            "id": eid + "_txt", "type": "text", "x": x + 10, "y": y + 12, "width": w - 20, "height": h - 24,
            "text": txt, "fontSize": 15, "fontFamily": 1, "textAlign": "center", "verticalAlign": "middle",
            "strokeColor": "#1e293b", "backgroundColor": "transparent", "isDeleted": False,
        })

    def add_ex_arrow(aid, pts, end_arrow=True):
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        ox, oy = xs[0], ys[0]
        rel = [[p[0] - ox, p[1] - oy] for p in pts]
        elements.append({
            "id": aid, "type": "arrow" if end_arrow else "line",
            "x": ox, "y": oy, "width": max(xs) - min(xs), "height": max(ys) - min(ys),
            "angle": 0, "strokeColor": "#475569", "backgroundColor": "transparent",
            "fillStyle": "solid", "strokeWidth": 2, "strokeStyle": "solid", "roughness": 1,
            "opacity": 100, "points": rel, "startArrowhead": None,
            "endArrowhead": "arrow" if end_arrow else None, "isDeleted": False,
        })

    add_ex_rect("g0", 46, 212, 240, 126, "#f1f5f9", "#334155", "Gen 0: Random Init\n3 seeds × 32 genomes\nN,B,R,Q ≈ 0  |  PSTs ≈ 0")
    add_ex_rect("d1", 400, 98, 304, 104, "#fff7ed", "#ea580c", "Depth 1 (3 seeds × 120g)\n1-ply + qsearch · ends MAX")
    add_ex_rect("d2", 400, 223, 304, 104, "#f0f9ff", "#0284c7", "Depth 2 (3 seeds × 120g)\n2-ply + qsearch · ends MIN")
    add_ex_rect("d3", 400, 348, 304, 104, "#f0fdfa", "#0d9488", "Depth 3 (3 seeds × 120g)\n3-ply + qsearch · ends MAX")
    add_ex_rect("sf", 822, 148, 310, 114, "#f0fdf4", "#15803d", "Stockfish 19 Elo Ladder\nUCI_Elo 1320–1900 (64g/pt)")
    add_ex_rect("bs", 822, 288, 310, 114, "#fdf2f8", "#be185d", "3×3 Cross-Depth & eval.c\nd1, d2, d3 arenas (192g/cell)")
    add_ex_rect("loop", 230, 482, 644, 58, "#ffffff", "#94a3b8", "Baseline ablation also logged | Self-play loop: 32 openings, isolated TTs → Top-25% elites → BLX + mutate")

    add_ex_arrow("s0", [(286, 275), (342, 275)], False)
    add_ex_arrow("sbus", [(342, 150), (342, 400)], False)
    add_ex_arrow("s1", [(342, 150), (398, 150)], True)
    add_ex_arrow("s2", [(342, 275), (398, 275)], True)
    add_ex_arrow("s3", [(342, 400), (398, 400)], True)
    add_ex_arrow("c1", [(704, 150), (760, 150)], False)
    add_ex_arrow("c2", [(704, 275), (760, 275)], False)
    add_ex_arrow("c3", [(704, 400), (760, 400)], False)
    add_ex_arrow("cbus", [(760, 150), (760, 400)], False)
    add_ex_arrow("o1", [(760, 205), (820, 205)], True)
    add_ex_arrow("o2", [(760, 345), (820, 345)], True)

    (out_dir / "experiment_diagram.excalidraw").write_text(
        json.dumps({"type": "excalidraw", "version": 2, "source": "darwins-chess", "elements": elements}, indent=2)
    )


def plot_piece_genesis(out_dir):
    fig, axes = plt.subplots(1, 3, figsize=(15.8, 4.9), sharey=True)
    panels = [
        (axes[0], 1, "depth 1 (3-seed mean ± SD, 120 gens)"),
        (axes[1], 2, "depth 2 (3-seed mean ± SD, 120 gens)"),
        (axes[2], 3, "depth 3 (3-seed mean ± SD, 120 gens)"),
    ]
    pieces = [
        ("Q", "Queen", 900),
        ("R", "Rook", 500),
        ("B", "Bishop", 330),
        ("N", "Knight", 320),
    ]

    for ax, d, title in panels:
        dfs = [pd.read_csv(f"runs/horizon/d{d}_s{s}/evolution.csv") for s in (42, 43, 44)]
        gens = dfs[0]["gen"].values
        g_end = float(gens[-1])
        ax.plot([0, g_end], [100, 100], color=COLORS["P"], linestyle=":", linewidth=1.3, label="Pawn (pinned 100)")

        end_labels = [[100.0, 100.0, "P: 100 (pin)", COLORS["P"]]]
        for code, name, ref in pieces:
            mat = np.vstack([df[f"elite_{code}"].values for df in dfs])
            mean = mat.mean(axis=0)
            std = mat.std(axis=0, ddof=1)
            c = COLORS[code]
            ax.plot(gens, mean, color=c, linewidth=2.2, label=f"{name} (txt {ref})")
            ax.fill_between(gens, mean - std, mean + std, color=c, alpha=0.14)
            ax.plot([0, g_end], [ref, ref], color=c, linestyle="--", linewidth=0.9, alpha=0.45)
            end_labels.append([float(mean[-1]), float(mean[-1]), f"{code}: {mean[-1]:.0f} (txt {ref})", c])

        end_labels.sort(key=lambda item: item[0])
        min_gap = 78.0
        for i in range(1, len(end_labels)):
            if end_labels[i][1] - end_labels[i - 1][1] < min_gap:
                end_labels[i][1] = end_labels[i - 1][1] + min_gap

        x_text = g_end * 1.03
        for y_true, y_lbl, txt, c in end_labels:
            if abs(y_lbl - y_true) > 10.0:
                ax.plot([g_end, x_text - g_end * 0.008], [y_true, y_lbl], color=c, linewidth=1.0, alpha=0.75)
            ax.text(x_text, y_lbl, txt, va="center", ha="left", fontsize=8.6, fontweight="bold", color=c)

        ax.set_title(title, pad=9, fontsize=11.3)
        ax.set_xlabel("Generation")
        ax.set_xticks([0, 30, 60, 90, 120])
        ax.set_xlim(0, g_end * 1.44)
        ax.set_ylim(-40, 1050)
        ax.grid(True, alpha=0.45)

    axes[0].set_ylabel("Material weight (cp, Pawn = 100)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.945),
        ncol=5, frameon=True, facecolor="#FFFFFF", edgecolor="#CBD5E1", fontsize=9.0
    )
    fig.suptitle("Material Weights vs. Search Depth (Mean ± 1 SD Over 3 Seeds, sym + BLX)",
                 fontsize=13.5, fontweight="bold", y=1.01)
    fig.subplots_adjust(top=0.80, wspace=0.06)
    save_fig(fig, out_dir, "fig1_piece_genesis")


def plot_pst_sheet(piece_names, sheet_title, out_name, cols_data, out_dir):
    fig, axes = plt.subplots(len(piece_names), len(cols_data), figsize=(13.4, 9.8))
    vmax = 90.0
    im_last = None

    for r, p in enumerate(piece_names):
        for c_idx, (col_title, psts) in enumerate(cols_data):
            ax = axes[r, c_idx]
            grid = psts[p]
            im_last = ax.imshow(grid, cmap="RdBu_r", vmin=-vmax, vmax=vmax, origin="lower", aspect="equal")
            for rr in range(8):
                for cc in range(8):
                    val = int(round(grid[rr, cc]))
                    txt_color = "#FFFFFF" if abs(val) > vmax * 0.55 else "#0F172A"
                    ax.text(cc, rr, f"{val:+d}" if val != 0 else "0",
                            ha="center", va="center", fontsize=6.6, color=txt_color,
                            fontfamily="JetBrains Mono")
            ax.set_xticks(range(8))
            ax.set_xticklabels(list("abcdefgh") if r == len(piece_names) - 1 else [], fontsize=8.0)
            ax.set_yticks(range(8))
            ax.set_yticklabels([str(i) for i in range(1, 9)] if c_idx == 0 else [], fontsize=8.0)
            for spine in ax.spines.values():
                spine.set_visible(True)
                spine.set_color("#94A3B8")
            if r == 0:
                ax.set_title(col_title, fontsize=10.6, pad=8)
            if c_idx == 0:
                ax.set_ylabel(p.upper(), fontsize=11.5, fontweight="bold", labelpad=8)

    fig.suptitle(sheet_title, fontsize=13.4, fontweight="bold", y=0.99)
    fig.subplots_adjust(left=0.06, right=0.98, top=0.92, bottom=0.09, wspace=0.10, hspace=0.12)
    cbar_ax = fig.add_axes([0.28, 0.035, 0.44, 0.018])
    cbar = fig.colorbar(im_last, cax=cbar_ax, orientation="horizontal")
    cbar.set_label("Square weight (cp, White view · Blue = penalty, Red = bonus)", fontsize=9.2)
    cbar.ax.tick_params(labelsize=8.5)
    save_fig(fig, out_dir, out_name)


def plot_all_psts(out_dir):
    _, g0_pst = load_genome("runs/world_d1/gen_0000_anchor.genome")
    _, d3_base = load_genome("runs/world_d3/best_final.genome")
    _, d3_mean = load_genome("runs/horizon/d3_3seed_mean.genome")
    _, txt_pst = default_textbook_genome()

    r_map = {
        p: float(np.corrcoef(d3_mean[p].ravel(), txt_pst[p].ravel())[0, 1])
        for p in ["pawn", "knight", "bishop", "rook", "queen"]
    }
    cols = [
        ("Gen 0 (Random Init)", g0_pst),
        ("d3 baseline (368 wts)", d3_base),
        ("d3 3-seed mean (184 sym)", d3_mean),
        ("Reference (eval.c)", txt_pst),
    ]
    plot_pst_sheet(["pawn", "knight", "bishop"],
                   f"Piece-Square Tables: Pawn (r={r_map['pawn']:+.3f}), Knight (r={r_map['knight']:+.3f}), Bishop (r={r_map['bishop']:+.3f})",
                   "fig2a_pst_pawns_minors", cols, out_dir)
    plot_pst_sheet(["rook", "queen", "king"],
                   f"Piece-Square Tables: Rook (r={r_map['rook']:+.3f}), Queen (r={r_map['queen']:+.3f}), King (Rank 1 b1/g1=+18)",
                   "fig2b_pst_majors_king", cols, out_dir)


def plot_winrates_and_sf(arena, horizon, out_dir):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.6, 5.1))

    # Left: Fitted Stockfish UCI_Elo by category (with individual seed scatter)
    g0 = arena["elo_gauntlet"]["Gen 0 (Blank)"]
    txt = arena["elo_gauntlet"]["Textbook (eval.c)"]
    sf_d = horizon["stockfish_by_depth"]
    cons = horizon["d3_3seed_mean"]

    cats = ["Gen 0\n(random)", "depth 1\n(3 seeds)", "depth 2\n(3 seeds)", "depth 3\n(3 seeds)", "d3 3-seed\nconsensus", "eval.c\nreference"]
    means = [
        g0["elo_mle"],
        sf_d["1"]["mean_elo"],
        sf_d["2"]["mean_elo"],
        sf_d["3"]["mean_elo"],
        cons["elo_mle"],
        txt["elo_mle"],
    ]
    errs = [
        g0["ci95"],
        sf_d["1"]["sd_elo"],
        sf_d["2"]["sd_elo"],
        sf_d["3"]["sd_elo"],
        cons["ci95"],
        txt["ci95"],
    ]
    cols = [COLORS["g0"], COLORS["d1"], COLORS["d2"], COLORS["d3"], COLORS["cons"], COLORS["txt"]]

    x = np.arange(len(cats))
    bars = ax1.bar(x, means, yerr=errs, color=cols, edgecolor="#1E293B", linewidth=0.9, width=0.56,
                   capsize=4, error_kw={"elinewidth": 1.4, "ecolor": "#0F172A"}, alpha=0.88, zorder=2)

    # Plot exact individual seed ratings on d1, d2, d3 bars
    for idx, dkey in [(1, "1"), (2, "2"), (3, "3")]:
        ys = sf_d[dkey]["seed_elos"]
        xs = np.array([idx - 0.10, idx, idx + 0.10])
        ax1.scatter(xs, ys, color="#0F172A", s=24, zorder=5)

    for idx, (m, e) in enumerate(zip(means, errs)):
        ax1.text(idx, m + e + 28, f"{m:.0f}", ha="center", va="bottom", fontsize=9.4, fontweight="bold")

    ax1.set_xticks(x)
    ax1.set_xticklabels(cats, fontsize=9.0, fontweight="bold")
    ax1.set_ylim(600, 1920)
    ax1.set_ylabel("Fitted Stockfish 19 UCI_Elo (@ depth 3 eval)")
    ax1.set_title("Stockfish Elo Summary (Seed SD on d1/d2/d3; 95% CI on Single Genomes)", pad=10)
    ax1.grid(True, axis="y", alpha=0.45)

    # Right: Multi-rung Stockfish Elo ladder (pooled 3 seeds per depth = 192g/pt)
    all_elos = [1320, 1500, 1700, 1900]
    sf_runs = horizon["stockfish_per_run"]

    def plot_ladder(label, rungs_list, color, marker, elo_mle, lw=1.9, ls="-"):
        xs = np.array(all_elos, dtype=float)
        # rungs_list is list of per-seed rungs
        pts = np.array([[r["pct"] * 100.0 for r in rs] for rs in rungs_list])
        ys = pts.mean(axis=0)
        ns = sum(r["games"] for r in [rs[0] for rs in rungs_list])
        ps = np.clip(ys / 100.0, 0.0, 1.0)
        yerr = 1.96 * np.sqrt(np.maximum(ps * (1.0 - ps), 1e-4) / ns) * 100.0

        x_grid = np.linspace(1290, 1930, 120)
        y_fit = 100.0 / (1.0 + 10.0 ** ((x_grid - elo_mle) / 400.0))
        ax2.plot(x_grid, y_fit, color=color, linewidth=lw, alpha=0.65, linestyle=ls)
        ax2.errorbar(xs, ys, yerr=yerr, fmt=marker, color=color, markersize=6.0,
                     elinewidth=1.2, capsize=3.0, label=label, zorder=4)

    plot_ladder(f"d1 (3-seed pool, {sf_d['1']['mean_elo']:.0f})",
                [sf_runs[f"d1_s{s}"]["rungs"] for s in (42, 43, 44)], COLORS["d1"], "o", sf_d["1"]["mean_elo"])
    plot_ladder(f"d2 (3-seed pool, {sf_d['2']['mean_elo']:.0f})",
                [sf_runs[f"d2_s{s}"]["rungs"] for s in (42, 43, 44)], COLORS["d2"], "v", sf_d["2"]["mean_elo"])
    plot_ladder(f"d3 (3-seed pool, {sf_d['3']['mean_elo']:.0f})",
                [sf_runs[f"d3_s{s}"]["rungs"] for s in (42, 43, 44)], COLORS["d3"], "s", sf_d["3"]["mean_elo"])
    plot_ladder(f"d3 3-seed mean ({cons['elo_mle']:.0f})",
                [cons["rungs"]], COLORS["cons"], "P", cons["elo_mle"], lw=2.2, ls="--")
    plot_ladder(f"eval.c reference ({txt['elo_mle']:.0f})",
                [txt["rungs"]], COLORS["txt"], "^", txt["elo_mle"])

    ax2.scatter([1320], [g0["rungs"][0]["pct"] * 100.0], marker="D", s=45, color=COLORS["g0"], label=f"Gen 0 (random, {g0['elo_mle']:.0f})", zorder=5)
    ax2.axhline(50, color="#64748B", linestyle=":", linewidth=1.3)
    ax2.text(1290, 47.0, "50% parity", fontsize=8.4, color="#64748B", ha="left", va="top")
    ax2.set_xlim(1270, 1960)
    ax2.set_ylim(-5, 108)
    ax2.set_xticks(all_elos)
    ax2.set_xlabel("Stockfish 19 UCI_Elo (30ms/move)")
    ax2.set_ylabel("Match Score (%)")
    ax2.set_title("Stockfish 19 Elo Ladder (192g/pt Pooled, 64g/pt Consensus & Ref)", pad=10)
    ax2.grid(True, alpha=0.45)
    ax2.legend(loc="upper right", frameon=True, facecolor="#FFFFFF", edgecolor="#CBD5E1", fontsize=8.0)

    fig.suptitle("Stockfish 19 Calibration Across Training Depths & 3-Seed Consensus",
                 fontsize=13.5, fontweight="bold", y=1.01)
    fig.subplots_adjust(wspace=0.20)
    save_fig(fig, out_dir, "fig3_winrate_and_sf")


def plot_brain_swap(horizon, out_dir):
    pw = horizon["pairwise_swap"]
    ve = horizon["vs_evalc"]
    cons_e = horizon["d3_3seed_mean"].get("vs_evalc", {})

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.6, 5.0), gridspec_kw={"width_ratios": [1.05, 1.15]})

    # Left: All off-diagonal pairwise cross-depth results expressed as Home-Depth Score (%)
    specs = [
        ("d1 vs d2  (@ d1)", pw["d1_vs_d2_at_d1"]["mean_pct"], pw["d1_vs_d2_at_d1"]["sd_pct"], COLORS["d1"]),
        ("d1 vs d3  (@ d1)", pw["d1_vs_d3_at_d1"]["mean_pct"], pw["d1_vs_d3_at_d1"]["sd_pct"], COLORS["d1"]),
        ("d2 vs d1  (@ d2)", 100.0 - pw["d1_vs_d2_at_d2"]["mean_pct"], pw["d1_vs_d2_at_d2"]["sd_pct"], COLORS["d2"]),
        ("d2 vs d3  (@ d2)", pw["d2_vs_d3_at_d2"]["mean_pct"], pw["d2_vs_d3_at_d2"]["sd_pct"], COLORS["d2"]),
        ("d3 vs d1  (@ d3)", 100.0 - pw["d1_vs_d3_at_d3"]["mean_pct"], pw["d1_vs_d3_at_d3"]["sd_pct"], COLORS["d3"]),
        ("d3 vs d2  (@ d3)", 100.0 - pw["d2_vs_d3_at_d3"]["mean_pct"], pw["d2_vs_d3_at_d3"]["sd_pct"], COLORS["d3"]),
    ]

    y = np.arange(len(specs))
    vals = [s[1] for s in specs]
    errs = [s[2] for s in specs]
    cols = [s[3] for s in specs]

    ax1.barh(y, vals, xerr=errs, color=cols, height=0.56, edgecolor="#1E293B", linewidth=0.9,
             capsize=3.5, error_kw={"elinewidth": 1.2, "ecolor": "#0F172A"}, alpha=0.88, zorder=3)
    ax1.axvline(50, color="#0F172A", linestyle="--", linewidth=1.4, zorder=4)
    for idx, (lbl, v, sd, _) in enumerate(specs):
        ax1.text(v + sd + 1.8, idx, f"{v:.1f}% ± {sd:.1f}%", va="center", ha="left",
                 fontsize=8.8, fontweight="bold",
                 bbox=dict(boxstyle="round,pad=0.14", fc="#FFFFFF", ec="none", alpha=0.85), zorder=5)

    ax1.set_yticks(y)
    ax1.set_yticklabels([s[0] for s in specs], fontsize=9.4, fontweight="bold")
    ax1.invert_yaxis()
    ax1.set_xlim(0, 88)
    ax1.set_xlabel("Home-Depth Weights Score (%) — 192 Games / Bar")
    ax1.set_title("3×3 Cross-Depth Swap (Matched Seeds)", pad=10)
    ax1.grid(True, axis="x", alpha=0.45)

    # Right: Match score vs eval.c across all 3 arenas + d3 3-seed mean
    arenas = ["Played @ d1", "Played @ d2", "Played @ d3"]
    x = np.arange(len(arenas))
    w = 0.20

    def get_series(da):
        means = [ve[f"d{da}_vs_evalc_at_d{dp}"]["mean_pct"] for dp in (1, 2, 3)]
        sds = [ve[f"d{da}_vs_evalc_at_d{dp}"]["sd_pct"] for dp in (1, 2, 3)]
        return means, sds

    m1, s1 = get_series(1)
    m2, s2 = get_series(2)
    m3, s3 = get_series(3)
    mc = [cons_e.get("1", 0), cons_e.get("2", 0), cons_e.get("3", 0)]

    b1 = ax2.bar(x - 1.5 * w, m1, width=w, yerr=s1, color=COLORS["d1"], edgecolor="#1E293B", linewidth=0.8, capsize=2.5, label="d1 (3-seed mean)")
    b2 = ax2.bar(x - 0.5 * w, m2, width=w, yerr=s2, color=COLORS["d2"], edgecolor="#1E293B", linewidth=0.8, capsize=2.5, label="d2 (3-seed mean)")
    b3 = ax2.bar(x + 0.5 * w, m3, width=w, yerr=s3, color=COLORS["d3"], edgecolor="#1E293B", linewidth=0.8, capsize=2.5, label="d3 (3-seed mean)")
    b4 = ax2.bar(x + 1.5 * w, mc, width=w, color=COLORS["cons"], edgecolor="#1E293B", linewidth=0.8, label="d3 3-seed consensus")

    for bars, sds in [(b1, s1), (b2, s2), (b3, s3), (b4, [0, 0, 0])]:
        for bar, sd in zip(bars, sds):
            hh = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width() / 2, hh + sd + 1.2, f"{hh:.1f}%",
                     ha="center", va="bottom", fontsize=7.6, fontweight="bold")

    ax2.axhline(50, color="#64748B", linestyle="--", linewidth=1.2)
    ax2.text(-0.44, 48.6, "50% parity", ha="left", va="top", fontsize=8.3, color="#64748B",
             bbox=dict(boxstyle="round,pad=0.12", fc="#FBFBFA", ec="none", alpha=0.85))
    ax2.set_xticks(x)
    ax2.set_xticklabels(arenas, fontsize=9.8, fontweight="bold")
    ax2.set_ylim(0, 64)
    ax2.set_ylabel("Match Score vs. eval.c (%)")
    ax2.set_title("Score vs. eval.c Across Arenas (192g/Depth; 64g Consensus)", pad=10)
    ax2.grid(True, axis="y", alpha=0.45)
    ax2.legend(loc="upper left", ncol=2, frameon=True, facecolor="#FFFFFF", edgecolor="#CBD5E1", fontsize=8.0)

    fig.suptitle("Cross-Depth Weight Swap & Parity Approach vs. eval.c",
                 fontsize=13.5, fontweight="bold", y=1.01)
    fig.subplots_adjust(wspace=0.20)
    save_fig(fig, out_dir, "fig4_brain_swap")


def plot_depth_scaling(horizon, out_dir):
    depths = np.array([1, 2, 3, 4, 5, 6])
    nodes = np.array([40, 256, 1054, 5042, 50465, 223335], dtype=float)

    # Normalize observed 120-gen sym+BLX wall times cleanly to 100 gens across 3 seeds
    d1_100g = horizon["by_depth"]["1"]["wall_sec"]["mean"] * (100.0 / 120.0)
    d2_100g = horizon["by_depth"]["2"]["wall_sec"]["mean"] * (100.0 / 120.0)
    d3_100g = horizon["by_depth"]["3"]["wall_sec"]["mean"] * (100.0 / 120.0)
    d4_proj = d3_100g * (5042.0 / 1054.0)
    d5_proj = d3_100g * (50465.0 / 1054.0)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.0, 4.7))

    ax1.plot(depths, nodes, color="#0F172A", marker="o", linewidth=2.2, markersize=6.5)
    for d, n in zip(depths, nodes):
        if d in (2, 3, 4, 5):
            ax1.text(d - 0.08, n * 1.18, f"{int(n):,}", ha="right", va="bottom", fontsize=8.8, fontweight="bold")
        else:
            ax1.text(d, n * 1.28, f"{int(n):,}", ha="center", va="bottom", fontsize=8.8, fontweight="bold")
    ax1.axvspan(0.8, 3.2, color="#DBEAFE", alpha=0.35, label="Measured GA depths (1, 2, 3)")
    ax1.set_yscale("log")
    ax1.set_ylim(20, 650000)
    ax1.set_xticks(depths)
    ax1.set_xticklabels([f"depth {d}" for d in depths], fontsize=9.5)
    ax1.set_ylabel("Startpos Nodes (log scale)")
    ax1.set_title("Startpos Search Nodes (./bench 6)", pad=10)
    ax1.grid(True, which="major", alpha=0.45)
    ax1.legend(loc="upper left", frameon=True, facecolor="#FFFFFF", edgecolor="#CBD5E1", fontsize=8.8)

    labels = ["Depth 1\n(measured)", "Depth 2\n(measured)", "Depth 3\n(measured)", "Depth 4\n(projected)", "Depth 5\n(projected)"]
    mins = np.array([d1_100g, d2_100g, d3_100g, d4_proj, d5_proj]) / 60.0
    cols = [COLORS["d1"], COLORS["d2"], COLORS["d3"], "#93C5FD", "#CBD5E1"]
    hatches = ["", "", "", "//", "//"]

    bars = ax2.bar(np.arange(len(labels)), mins, color=cols, edgecolor="#1E293B", linewidth=0.9, width=0.52)
    for bar, h in zip(bars, hatches):
        if h:
            bar.set_hatch(h)

    txt_labels = [
        f"{mins[0]:.1f} min\n({d1_100g:.0f}s)",
        f"{mins[1]:.1f} min\n({d2_100g:.0f}s)",
        f"{mins[2]:.1f} min\n({d3_100g:.0f}s)",
        f"~{mins[3]/60:.1f} hr\n({mins[3]:.0f} min)",
        f"~{mins[4]/60:.1f} hr\n({mins[4]:.0f} min)",
    ]
    for bar, t in zip(bars, txt_labels):
        hh = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2, hh * 1.22, t,
                 ha="center", va="bottom", fontsize=8.5, fontweight="bold")

    ax2.set_yscale("log")
    ax2.set_ylim(0.4, 3200)
    ax2.set_xticks(np.arange(len(labels)))
    ax2.set_xticklabels(labels, fontsize=9.0, fontweight="bold")
    ax2.set_ylabel("Wall Time / 100 Generations (minutes, log scale)")
    ax2.set_title("100-Generation Wall Time (16 Threads)", pad=10)
    ax2.grid(True, axis="y", alpha=0.45)

    fig.suptitle("Search Nodes & GA Runtime by Depth",
                 fontsize=13.6, fontweight="bold", y=1.02)
    fig.subplots_adjust(wspace=0.22)
    save_fig(fig, out_dir, "fig5_depth_scaling")


def main():
    out_dir = Path("blog_assets")
    out_dir.mkdir(exist_ok=True)

    arena = json.loads(Path("runs/arena_summary.json").read_text())
    horizon = json.loads(Path("runs/horizon/horizon_summary.json").read_text())

    draw_experiment_diagram(out_dir)
    plot_piece_genesis(out_dir)
    plot_all_psts(out_dir)
    plot_winrates_and_sf(arena, horizon, out_dir)
    plot_brain_swap(horizon, out_dir)
    plot_depth_scaling(horizon, out_dir)
    print("Generated all Path A visuals cleanly in", out_dir.resolve())


if __name__ == "__main__":
    main()
