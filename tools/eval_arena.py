#!/usr/bin/env python3
"""
Parallel UCI match runner for calibrating darwins-chess checkpoints against
Stockfish 19 (Skill Level / UCI_Elo) and baseline genomes.
"""

import argparse
import concurrent.futures
import csv
import math
import os
import subprocess
from collections import Counter
from pathlib import Path

EVAL_OPENINGS = [
    "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    "rnbqkb1r/pppp1ppp/4pn2/8/2PP4/2N5/PP2PPPP/R1BQKBNR w KQkq - 0 4",
    "rnbqkb1r/pp1ppppp/5n2/2pP4/8/8/PPP1PPPP/RNBQKBNR w KQkq c6 0 3",
    "r1bqkbnr/pp1ppppp/2n5/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3",
    "rnbqkb1r/pppp1ppp/5n2/4p3/2B1P3/8/PPPP1PPP/RNBQK1NR w KQkq - 2 3",
    "rnbqkbnr/ppp2ppp/4p3/3p4/2PP4/8/PP2PPPP/RNBQKBNR w KQkq d6 0 3",
    "rnbqkbnr/ppp1pppp/8/3p4/3P1B2/8/PPP1PPPP/RN1QKBNR b KQkq - 1 2",
    "rnbqkb1r/ppp1pppp/5n2/3p4/3P4/5N2/PPP1PPPP/RNBQKB1R w KQkq - 2 3",
    "rnbqkbnr/pp1ppppp/8/2p5/4P3/2N5/PPPP1PPP/R1BQKBNR b KQkq - 1 2",
    "rnbqkbnr/ppp2ppp/8/3pp3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq e6 0 3",
    "rnbqkb1r/pppppp1p/5np1/8/3PP3/8/PPP2PPP/RNBQKBNR w KQkq - 0 3",
    "rnbqkbnr/pppp1ppp/8/4p3/3PP3/8/PPP2PPP/RNBQKBNR b KQkq d3 0 2",
    "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3",
    "rnbqkb1r/ppp2ppp/4pn2/3p4/2PP4/2N5/PP2PPPP/R1BQKBNR w KQkq - 0 4",
    "rnbqkbnr/pp2pppp/8/2pp4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq c6 0 3",
    "rnbqkb1r/pppp1ppp/5n2/4p3/3P4/5N2/PPP1PPPP/RNBQKB1R b KQkq - 1 3",
    "rnbqkbnr/pp1ppp1p/6p1/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 3",
    "rnbqkbnr/pppp1ppp/4p3/8/2P5/2N5/PP1PPPPP/R1BQKBNR b KQkq - 1 2",
    "rnbqkb1r/pppppppp/5n2/8/2PP4/8/PP2PPPP/RNBQKBNR b KQkq - 0 2",
    "rnbqkbnr/ppp1pppp/8/3p4/2P5/8/PP1PPPPP/RNBQKBNR w KQkq d6 0 2",
    "rnbqkbnr/pp2pppp/2p5/3p4/2P5/5N2/PP1PPPPP/RNBQKB1R w KQkq - 0 3",
    "r1bqkbnr/pp1ppppp/2n5/2p5/2P5/5N2/PP1PPPPP/RNBQKB1R w KQkq - 2 3",
    "rnbqkbnr/pppppp1p/6p1/8/3PP3/8/PPP2PPP/RNBQKBNR b KQkq - 0 2",
    "rnbqkb1r/pp1p1ppp/4pn2/2p5/2PP4/5N2/PP2PPPP/RNBQKB1R w KQkq - 0 4",
    "rnbqkbnr/pp1p1ppp/4p3/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 3",
    "r1bqkbnr/ppp1pppp/2n5/3p4/3PP3/8/PPP2PPP/RNBQKBNR w KQkq d6 0 3",
    "rnbqkbnr/ppp1pppp/8/8/2pPP3/8/PP3PPP/RNBQKBNR b KQkq e3 0 3",
    "rnbqkb1r/ppp1pppp/3p1n2/8/3PP3/2N5/PPP2PPP/R1BQKBNR b KQkq - 2 3",
    "rnbqkb1r/pp2pppp/5n2/2pp4/3P4/2N2N2/PPP1PPPP/R1BQKB1R w KQkq - 0 4",
    "r1bqkbnr/pppp1ppp/2n5/1B2p3/3PP3/8/PPP2PPP/RNBQK1NR b KQkq - 0 3",
    "rnbqkbnr/pppp1ppp/8/4p3/2B1P3/8/PPPP1PPP/RNBQK1NR b KQkq - 1 2",
    "rnbqkbnr/ppp2ppp/3p4/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 3",
]


class UCIProc:
    def __init__(self, cmd, options=None):
        self.p = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )
        self.send("uci")
        self.read_until("uciok")
        if options:
            for k, v in options.items():
                self.send(f"setoption name {k} value {v}")
        self.send("isready")
        self.read_until("readyok")

    def send(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()

    def read_until(self, prefix):
        lines = []
        while True:
            l = self.p.stdout.readline()
            if not l:
                break
            l = l.rstrip("\r\n")
            lines.append(l)
            if l.startswith(prefix):
                break
        return lines

    def inspect_position(self, fen, moves):
        mv_str = (" moves " + " ".join(moves)) if moves else ""
        self.send(f"position fen {fen}{mv_str}")
        self.send("d")
        lines = self.read_until("Checkers:")
        out_fen = ""
        key = ""
        for l in lines:
            if l.startswith("Fen: "):
                out_fen = l[5:].strip()
            elif l.startswith("Key: "):
                key = l[5:].strip()
        return out_fen, key

    def bestmove(self, fen, moves, go_cmd):
        mv_str = (" moves " + " ".join(moves)) if moves else ""
        self.send(f"position fen {fen}{mv_str}")
        if not go_cmd.startswith("go "):
            go_cmd = "go " + go_cmd
        self.send(go_cmd)
        lines = self.read_until("bestmove")
        bm = lines[-1].split()[1] if lines else "(none)"
        info = lines[-2] if len(lines) >= 2 else ""
        return bm, info

    def close(self):
        try:
            self.send("quit")
            self.p.communicate(timeout=3)
        except Exception:
            self.p.kill()


def play_one_game(args):
    genome_path, our_go, sf_options, sf_go, fen, we_are_white, max_plies = args
    our_cmd = ["./chess"]
    if genome_path == "blank":
        our_cmd.append("--blank")
    elif genome_path and genome_path != "default":
        our_cmd.extend(["--genome", genome_path])

    ours = UCIProc(our_cmd)
    sf = UCIProc(["/usr/bin/stockfish"], options=sf_options)

    try:
        ours.send("ucinewgame")
        sf.send("ucinewgame")
        moves = []
        seen = Counter()
        side = fen.split()[1]

        cur_fen, key = sf.inspect_position(fen, moves)
        seen[key] += 1

        for ply in range(max_plies):
            parts = cur_fen.split()
            if len(parts) >= 5 and int(parts[4]) >= 100:
                return (0.5, ply, "fifty_move")
            if seen[key] >= 3:
                return (0.5, ply, "threefold")

            is_our_turn = (side == "w" and we_are_white) or (side == "b" and not we_are_white)
            if is_our_turn:
                bm, info = ours.bestmove(fen, moves, our_go)
                if bm in ("0000", "(none)"):
                    if "score mate 0" in info:
                        return (0.0, ply, "checkmate")
                    return (0.5, ply, "stalemate")
            else:
                bm, info = sf.bestmove(fen, moves, sf_go)
                if bm in ("0000", "(none)"):
                    if "score mate 0" in info:
                        return (1.0, ply, "checkmate")
                    return (0.5, ply, "stalemate")

            moves.append(bm)
            side = "b" if side == "w" else "w"
            cur_fen, key = sf.inspect_position(fen, moves)
            seen[key] += 1

        return (0.5, max_plies, "ply_cap")
    finally:
        ours.close()
        sf.close()


def run_sf_match(genome_path, our_go, sf_options, sf_go, num_games, workers, max_plies=160):
    tasks = []
    half = max(1, num_games // 2)
    for i in range(half):
        fen = EVAL_OPENINGS[i % len(EVAL_OPENINGS)]
        tasks.append((genome_path, our_go, sf_options, sf_go, fen, True, max_plies))
        tasks.append((genome_path, our_go, sf_options, sf_go, fen, False, max_plies))

    wins = draws = losses = 0
    total_plies = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        for score, plies, _ in ex.map(play_one_game, tasks):
            total_plies += plies
            if score == 1.0:
                wins += 1
            elif score == 0.5:
                draws += 1
            else:
                losses += 1
    total = wins + draws + losses
    pct = (wins + 0.5 * draws) / total
    return wins, draws, losses, pct, total_plies / total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", required=True, help="genome path, 'blank', or 'default'")
    ap.add_argument("--our-go", default="depth 3")
    ap.add_argument("--sf-elo", type=int, default=0, help="if >0, use UCI_LimitStrength + UCI_Elo")
    ap.add_argument("--sf-skill", type=int, default=0, help="used when --sf-elo == 0")
    ap.add_argument("--sf-go", default="movetime 30")
    ap.add_argument("--games", type=int, default=32)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    sf_opts = {"Threads": "1", "Hash": "16"}
    if args.sf_elo > 0:
        sf_opts["UCI_LimitStrength"] = "true"
        sf_opts["UCI_Elo"] = str(args.sf_elo)
        label = f"SF_Elo{args.sf_elo}"
    else:
        sf_opts["Skill Level"] = str(args.sf_skill)
        label = f"SF_Skill{args.sf_skill}"

    w, d, l, pct, avg_p = run_sf_match(
        args.checkpoint, args.our_go, sf_opts, args.sf_go, args.games, args.workers
    )
    print(f"{args.checkpoint} ({args.our_go}) vs {label} ({args.sf_go}): W={w} D={d} L={l} score={pct*100:.1f}% avg_plies={avg_p:.1f}")


if __name__ == "__main__":
    main()
