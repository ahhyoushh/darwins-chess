# darwins-chess

A chess engine in C, with a genetic algorithm on top to evolve its eval from scratch.

The eval is material plus piece-square tables (one table per piece), which is normally a hand-written guess at who's winning. The idea was to treat those weights as a genome (372 free values, or 188 with file symmetry, pawn pinned at 100) and let self-play evolve them: genomes play each other, the winners breed, and a fraction mutate. GAs are metaheuristics, so it's not meant to find the globally optimal solution anyway.

This started as a shower thought, so I wasn't chasing Elo. I wanted to see how a GA actually behaves as an optimiser: how noisy fitness is at ~16 games per genome, and where the curve settles across different search depths. For ~370 weights it's the wrong tool—Texel tuning (gradient descent on eval error against game outcomes) is far cheaper and almost certainly better. I did it anyway because I wanted to watch the evolution happen.

It's not RL either. The GA never learns which move or which weight won a game. It only sees one score per genome and treats the engine as a black box.

The GA (`ga.c`) and the depth 1–3 experiments are done now, and all run logs are in `runs/`.

## Status

- Engine works: legal UCI engine, tested in CuteChess and against Stockfish 19.
- Perft: 20/20 positions pass (6 standard + 14 edge cases).
- Search: ~2.4M nps, depth 6 from startpos in ~0.09 s (`gcc -O3`).
- GA: `ga.c` runs 16-thread self-play (`--sym`, BLX-alpha crossover, non-stalemate draw penalty), saved under `runs/world_d1`, `runs/world_d3`, `runs/world_d3_purega`, and `runs/horizon`.
- Elo (`depth 3` vs Stockfish 19 `UCI_Elo` at 30 ms): `eval.c` hits ~1713 (turns out `1600+` was close), random Gen 0 sits at ~797, single runs land at 1512–1581 depending on training depth, and averaging three depth-3 runs reaches ~1607 (scoring 49.2% against `eval.c` at depth 3).

## Features

- 8x8 mailbox board, FEN parsing, make/unmake with undo state
- Legal movegen: castling, en passant, all four promotions (pseudo-legal + legality filter)
- Negamax + alpha-beta with iterative deepening and quiescence search (capped at 10 plies for GA stability)
- Incremental Zobrist hashing + transposition table (`2^20` entries in UCI; separate per-side `2^16` tables in GA matches)
- Move ordering: TT move first, then fixed MVV-LVA
- Time management (`go wtime/btime`, `go depth N`, mid-search `stop`/`quit` polling)
- Eval: material + PST loaded from `eval.c` or `--genome <path>` / `--blank`

## Perft

```
startpos    d5    4,865,609   0.35 s
kiwipete    d4    4,085,603   0.31 s
position 4  d5   15,833,292   1.16 s
```

## Build & Run

```sh
make          # ./chess, speaks UCI
make perft    # ./perft --quick / --edge
make bench    # ./bench [max_depth]
make ga       # ./ga parallel self-play & matcher

# Play UCI with the 3-seed depth-3 average genome:
./chess --genome runs/horizon/d3_3seed_mean.genome

# Reproduce a depth-3 run:
./ga --depth 3 --gens 120 --pop 32 --games 8 --sigma-mat 80 --sigma-pst 15 --sym --crossover blx --blx-alpha 0.25 --draw-score 0.35 --seed 42
```

## Reference

- [Chess Programming Wiki](https://www.chessprogramming.org/)
- [Algorithm Afternoon / Genetic Algorithm](https://algorithmafternoon.com/books/genetic_algorithm/)
