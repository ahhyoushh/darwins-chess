#ifndef GA_H
#define GA_H

#include "eval.h"
#include "tt.h"
#include <stdint.h>
#include <stdbool.h>

typedef enum {
    GAME_WHITE_WIN,
    GAME_BLACK_WIN,
    GAME_DRAW
} GameOutcome;

typedef struct {
    GameOutcome outcome;
    int plies;
    const char* reason;
} GameResult;

typedef struct {
    int pop_size;
    int generations;
    int games_per_genome;
    int search_depth;
    int max_plies;
    int num_threads;
    int eval_games;
    int eval_interval;
    double mutation_rate;
    double sigma_mat;
    double sigma_pst;
    uint64_t seed;
    bool blank_init;
    bool sym_pst;
    bool blend_crossover;
    double blx_alpha;
    double draw_score;
    const char* out_dir;
} GAConfig;

GameResult ga_play_game(
    const Genome* white_g,
    int white_depth,
    const Genome* black_g,
    int black_depth,
    const char* start_fen,
    int max_plies,
    TTTable* white_tt,
    TTTable* black_tt,
    bool print_moves
);

#endif
