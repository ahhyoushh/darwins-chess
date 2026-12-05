#include "ga.h"
#include "board.h"
#include "eval.h"
#include "movegen.h"
#include "search.h"
#include "tt.h"
#include "zobrist.h"

#include <math.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>

#define MAX_POP 128
#define NUM_TRAIN_OPENINGS 32
#define NUM_EVAL_OPENINGS  32
#define GA_TT_ENTRIES (1 << 16)

/*
 * 32 varied, balanced 2-to-4 ply opening FENs for GA training so deterministic
 * engines cannot replay identical games across pairings.
 */
static const char* TRAIN_OPENINGS[NUM_TRAIN_OPENINGS] = {
    "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",          /* 1. e4 */
    "rnbqkbnr/pppppppp/8/8/3P4/8/PPP1PPPP/RNBQKBNR b KQkq d3 0 1",          /* 1. d4 */
    "rnbqkbnr/pppppppp/8/8/2P5/8/PP1PPPPP/RNBQKBNR b KQkq c3 0 1",          /* 1. c4 */
    "rnbqkbnr/pppppppp/8/8/8/5N2/PPPPPPPP/RNBQKB1R b KQkq - 1 1",           /* 1. Nf3 */
    "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq e6 0 2",        /* 1. e4 e5 */
    "rnbqkbnr/pp1ppppp/8/2p5/4P3/8/PPPP1PPP/RNBQKBNR w KQkq c6 0 2",        /* Sicilian */
    "rnbqkbnr/pppp1ppp/4p3/8/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",         /* French */
    "rnbqkbnr/pp1ppppp/2p5/8/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",         /* Caro-Kann */
    "rnbqkbnr/ppp1pppp/8/3p4/3P4/8/PPP1PPPP/RNBQKBNR w KQkq d6 0 2",        /* 1. d4 d5 */
    "rnbqkb1r/pppppppp/5n2/8/3P4/8/PPP1PPPP/RNBQKBNR w KQkq - 1 2",         /* Indian */
    "rnbqkbnr/ppp1pppp/8/3p4/2PP4/8/PP2PPPP/RNBQKBNR b KQkq c3 0 2",        /* QG */
    "rnbqkbnr/pp2pppp/2p5/3p4/2PP4/8/PP2PPPP/RNBQKBNR w KQkq - 0 3",        /* Slav */
    "r1bqkbnr/pppp1ppp/2n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 3 3",    /* Ruy Lopez */
    "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 3 3",    /* Italian */
    "r1bqkbnr/pppp1ppp/2n5/4p3/3PP3/5N2/PPP2PPP/RNBQKB1R b KQkq d3 0 3",    /* Scotch */
    "rnbqkb1r/pppp1ppp/5n2/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3",     /* Petrov */
    "rnbqkbnr/ppp2ppp/4p3/3p4/3PP3/8/PPP2PPP/RNBQKBNR w KQkq d6 0 3",       /* French 2.d4 d5 */
    "rnbqkbnr/pp2pppp/2p5/3p4/3PP3/8/PPP2PPP/RNBQKBNR w KQkq d6 0 3",       /* Caro 2.d4 d5 */
    "rnbqkb1r/pp2pppp/3p1n2/8/3NP3/2N5/PPP2PPP/R1BQKB1R b KQkq - 0 5",      /* Open Sicilian */
    "rnbqkb1r/pppppp1p/5np1/8/2PP4/8/PP2PPPP/RNBQKBNR w KQkq - 0 3",        /* KID / Grunfeld */
    "rnbqk2r/pppp1ppp/4pn2/8/1bPP4/2N5/PP2PPPP/R1BQKBNR w KQkq - 2 4",      /* Nimzo */
    "r1bqkbnr/pppp1ppp/2n5/4p3/2P5/2N5/PP1PPPPP/R1BQKBNR w KQkq - 2 3",     /* English Sym */
    "rnbqkbnr/pp1ppppp/8/2p5/2P5/8/PP1PPPPP/RNBQKBNR w KQkq - 0 2",         /* English c5 */
    "rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 2",        /* Scandinavian */
    "rnbqkb1r/pppppppp/5n2/8/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 1 2",         /* Alekhine */
    "rnbqkbnr/ppp1pppp/3p4/8/3PP3/8/PPP2PPP/RNBQKBNR b KQkq - 0 2",         /* Pirc */
    "rnbqkbnr/ppppp1pp/8/5p2/3P4/8/PPP1PPPP/RNBQKBNR w KQkq f6 0 2",        /* Dutch */
    "rnbqkbnr/pppp1ppp/8/4p3/4P3/2N5/PPPP1PPP/R1BQKBNR b KQkq - 1 2",       /* Vienna */
    "rnbqkbnr/pppp1ppp/8/4p3/4PP2/8/PPPP2PP/RNBQKBNR b KQkq f3 0 2",        /* King's Gambit */
    "rnbqkb1r/ppp1pppp/5n2/3p4/2PP4/5N2/PP2PPPP/RNBQKB1R b KQkq - 1 3",     /* QGD/Catalan */
    "rnbqkbnr/pp2pppp/3p4/2p5/3PP3/5N2/PPP2PPP/RNBQKB1R b KQkq - 0 3",      /* Sicilian d6 */
    "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/2N2N2/PPPP1PPP/R1BQKB1R b KQkq - 3 3"    /* Four Knights */
};

/*
 * Held-out opening set (distinct lines for unbiased checkpoint checks).
 */
static const char* EVAL_OPENINGS[NUM_EVAL_OPENINGS] = {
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
    "rnbqkbnr/ppp2ppp/3p4/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 3"
};

static uint64_t rng_next(uint64_t* state) {
    uint64_t z = (*state += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}

static double rng_uniform(uint64_t* state) {
    return (double)(rng_next(state) >> 11) * (1.0 / 9007199254740992.0);
}

static double rng_gaussian(uint64_t* state) {
    double u1 = rng_uniform(state);
    double u2 = rng_uniform(state);
    if (u1 < 1e-12)
        u1 = 1e-12;
    return sqrt(-2.0 * log(u1)) * cos(6.28318530717958647692 * u2);
}

static int clamp_int(int v, int lo, int hi) {
    if (v < lo) return lo;
    if (v > hi) return hi;
    return v;
}

static double elapsed_s(struct timespec a, struct timespec b) {
    return (double)(b.tv_sec - a.tv_sec) +
           (double)(b.tv_nsec - a.tv_nsec) / 1e9;
}

static void print_coord_move(Move m) {
    printf("%c%d%c%d",
           'a' + m.from_col, m.from_row + 1,
           'a' + m.to_col, m.to_row + 1);
    if (m.type == PROMO) {
        const char* p = "??nbrq";
        if (m.promo_piece >= KNIGHT && m.promo_piece <= QUEEN)
            putchar(p[m.promo_piece]);
    }
}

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
) {
    Board b;
    board_load_fen(&b, start_fen);

    if (white_tt) tt_table_clear(white_tt);
    if (black_tt) tt_table_clear(black_tt);

    SearchCtx w_ctx;
    SearchCtx b_ctx;
    search_ctx_init(&w_ctx, white_tt, white_g);
    search_ctx_init(&b_ctx, black_tt, black_g);

    uint64_t hist[MAX_GAME_HISTORY];
    int hist_count = 0;

    GameResult res = { GAME_DRAW, 0, "ply_cap" };

    for (int ply = 0; ply < max_plies; ply++) {
        if (b.halfmove_clock >= 100) {
            res.outcome = GAME_DRAW;
            res.reason = "fifty_move";
            res.plies = ply;
            return res;
        }

        int rep_hits = 0;
        for (int i = hist_count - 2; i >= 0; i -= 2) {
            if (hist[i] == b.hash) {
                rep_hits++;
                if (rep_hits >= 2) {
                    res.outcome = GAME_DRAW;
                    res.reason = "threefold";
                    res.plies = ply;
                    return res;
                }
            }
        }

        if (b.halfmove_clock == 0)
            hist_count = 0;

        SearchCtx* active = (b.side_to_move == WHITE) ? &w_ctx : &b_ctx;
        int depth = (b.side_to_move == WHITE) ? white_depth : black_depth;

        search_ctx_set_history(active, hist, hist_count);

        int score = 0;
        Move m = search_ctx_best_move(active, &b, depth, &score);

        if (m.from_row == m.to_row && m.from_col == m.to_col) {
            if (is_in_check(&b, b.side_to_move)) {
                res.outcome = (b.side_to_move == WHITE) ? GAME_BLACK_WIN : GAME_WHITE_WIN;
                res.reason = "checkmate";
            } else {
                res.outcome = GAME_DRAW;
                res.reason = "stalemate";
            }
            res.plies = ply;
            return res;
        }

        if (print_moves) {
            if (ply % 2 == 0)
                printf("%d. ", ply / 2 + 1);
            print_coord_move(m);
            printf(" (%+d)%s", score, (ply % 2 == 1) ? "\n" : "  ");
        }

        if (hist_count < MAX_GAME_HISTORY)
            hist[hist_count++] = b.hash;

        Undo u;
        board_make_move(&b, m, &u);
    }

    if (print_moves)
        printf("\n");

    res.plies = max_plies;
    return res;
}

typedef struct {
    int white_idx;
    int black_idx;
    int opening_idx;
} PairingTask;

typedef struct {
    const Genome* pop;
    int pop_size;
    double draw_score;
    const Genome* opp_fixed; /* NULL for population self-play */
    int white_depth;
    int black_depth;
    int max_plies;
    const char* const* openings;
    int num_openings;
    const PairingTask* tasks;
    int num_tasks;

    pthread_mutex_t* queue_lock;
    int* next_task;

    double* scores;
    uint64_t total_plies;
    int decisive_games;
    int checkmates;
    int stalemates;
    int repetitions;
    int fifty_moves;
    int ply_caps;
} WorkerArgs;

static void* worker_run(void* arg) {
    WorkerArgs* w = (WorkerArgs*)arg;
    TTTable w_tt, b_tt;

    if (!tt_table_alloc(&w_tt, GA_TT_ENTRIES) ||
        !tt_table_alloc(&b_tt, GA_TT_ENTRIES)) {
        tt_table_free(&w_tt);
        tt_table_free(&b_tt);
        return NULL;
    }

    while (1) {
        int idx;
        pthread_mutex_lock(w->queue_lock);
        idx = (*w->next_task)++;
        pthread_mutex_unlock(w->queue_lock);

        if (idx >= w->num_tasks)
            break;

        PairingTask t = w->tasks[idx];
        const Genome* wg = &w->pop[t.white_idx];
        const Genome* bg = (t.black_idx >= 0) ? &w->pop[t.black_idx] : w->opp_fixed;
        const char* fen = w->openings[t.opening_idx % w->num_openings];

        GameResult r = ga_play_game(
            wg, w->white_depth,
            bg, w->black_depth,
            fen, w->max_plies,
            &w_tt, &b_tt, false
        );

        w->total_plies += (uint64_t)r.plies;
        if (r.outcome != GAME_DRAW)
            w->decisive_games++;

        if (strcmp(r.reason, "checkmate") == 0) w->checkmates++;
        else if (strcmp(r.reason, "stalemate") == 0) w->stalemates++;
        else if (strcmp(r.reason, "threefold") == 0) w->repetitions++;
        else if (strcmp(r.reason, "fifty_move") == 0) w->fifty_moves++;
        else w->ply_caps++;

        double ws, bs;
        if (r.outcome == GAME_WHITE_WIN) {
            ws = 1.0;
            bs = 0.0;
        } else if (r.outcome == GAME_BLACK_WIN) {
            ws = 0.0;
            bs = 1.0;
        } else {
            double ds = (strcmp(r.reason, "stalemate") == 0) ? 0.5 : w->draw_score;
            ws = ds;
            bs = ds;
        }

        w->scores[t.white_idx] += ws;
        if (t.black_idx >= 0)
            w->scores[t.black_idx] += bs;
    }

    tt_table_free(&w_tt);
    tt_table_free(&b_tt);
    return NULL;
}

typedef struct {
    uint64_t total_plies;
    int decisive_games;
    int total_games;
    int checkmates;
    int repetitions;
    int ply_caps;
} BatchStats;

static BatchStats run_task_batch(
    const Genome* pop,
    int pop_size,
    const Genome* opp_fixed,
    int white_depth,
    int black_depth,
    int max_plies,
    double draw_score,
    const char* const* openings,
    int num_openings,
    const PairingTask* tasks,
    int num_tasks,
    int num_threads,
    double* out_scores
) {
    if (num_threads < 1) num_threads = 1;
    if (num_threads > 64) num_threads = 64;
    if (num_threads > num_tasks) num_threads = num_tasks > 0 ? num_tasks : 1;

    pthread_t threads[64];
    WorkerArgs args[64];
    double local_scores[64][MAX_POP];

    pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
    int next_task = 0;

    for (int t = 0; t < num_threads; t++) {
        memset(local_scores[t], 0, (size_t)pop_size * sizeof(double));
        args[t] = (WorkerArgs){
            .pop = pop,
            .pop_size = pop_size,
            .draw_score = draw_score,
            .opp_fixed = opp_fixed,
            .white_depth = white_depth,
            .black_depth = black_depth,
            .max_plies = max_plies,
            .openings = openings,
            .num_openings = num_openings,
            .tasks = tasks,
            .num_tasks = num_tasks,
            .queue_lock = &lock,
            .next_task = &next_task,
            .scores = local_scores[t],
            .total_plies = 0,
            .decisive_games = 0,
            .checkmates = 0,
            .stalemates = 0,
            .repetitions = 0,
            .fifty_moves = 0,
            .ply_caps = 0
        };
        pthread_create(&threads[t], NULL, worker_run, &args[t]);
    }

    memset(out_scores, 0, (size_t)pop_size * sizeof(double));
    BatchStats stats = {0};
    stats.total_games = num_tasks;

    for (int t = 0; t < num_threads; t++) {
        pthread_join(threads[t], NULL);
        for (int i = 0; i < pop_size; i++)
            out_scores[i] += local_scores[t][i];
        stats.total_plies += args[t].total_plies;
        stats.decisive_games += args[t].decisive_games;
        stats.checkmates += args[t].checkmates;
        stats.repetitions += args[t].repetitions;
        stats.ply_caps += args[t].ply_caps;
    }

    return stats;
}

static double eval_vs_anchor(
    const Genome* g,
    int g_depth,
    const Genome* anchor,
    int anchor_depth,
    int num_games,
    int max_plies,
    int num_threads,
    const char* const* openings,
    int num_openings
) {
    /* Play num_games alternating colors across openings; g is pop[0] vs opp_fixed */
    Genome single[2];
    single[0] = *g;     /* played as White when white_idx=0, black_idx=-1 */
    single[1] = *anchor; /* unused */

    /* Split evenly: half with g as White, half with g as Black */
    int half = num_games / 2;
    if (half < 1) half = 1;

    PairingTask* w_tasks = malloc((size_t)half * sizeof(PairingTask));
    PairingTask* b_tasks = malloc((size_t)half * sizeof(PairingTask));
    for (int i = 0; i < half; i++) {
        w_tasks[i] = (PairingTask){ .white_idx = 0, .black_idx = -1, .opening_idx = i % num_openings };
        b_tasks[i] = (PairingTask){ .white_idx = 1, .black_idx = 0,  .opening_idx = i % num_openings };
    }

    double w_scores[2] = {0};
    double b_scores[2] = {0};

    run_task_batch(single, 2, anchor, g_depth, anchor_depth, max_plies, 0.5, openings, num_openings, w_tasks, half, num_threads, w_scores);
    run_task_batch(single, 2, NULL, anchor_depth, g_depth, max_plies, 0.5, openings, num_openings, b_tasks, half, num_threads, b_scores);

    free(w_tasks);
    free(b_tasks);

    return (w_scores[0] + b_scores[0]) / (double)(2 * half);
}

typedef struct {
    Genome genome;
    double fitness;
} Individual;

static int cmp_individual_desc(const void* a, const void* b) {
    const Individual* ia = (const Individual*)a;
    const Individual* ib = (const Individual*)b;
    if (ib->fitness > ia->fitness) return 1;
    if (ib->fitness < ia->fitness) return -1;
    return 0;
}

static int tournament_select(const Individual* pop, int pop_size, int k, uint64_t* rng) {
    int best = (int)(rng_next(rng) % (uint64_t)pop_size);
    for (int i = 1; i < k; i++) {
        int cand = (int)(rng_next(rng) % (uint64_t)pop_size);
        if (pop[cand].fitness > pop[best].fitness)
            best = cand;
    }
    return best;
}

static void symmetrize_genome(Genome* g) {
    for (int p = 0; p < 6; p++) {
        for (int row = 0; row < 8; row++) {
            for (int col = 0; col < 4; col++) {
                int v = g->pst[p][row * 8 + col];
                g->pst[p][row * 8 + (7 - col)] = v;
            }
        }
    }
}

static int crossover_gene(int va, int vb, bool use_blx, double alpha, uint64_t* rng) {
    if (!use_blx)
        return (rng_next(rng) & 1ULL) ? va : vb;
    int lo = (va < vb) ? va : vb;
    int hi = (va > vb) ? va : vb;
    double span = (double)(hi - lo);
    double min_v = (double)lo - alpha * span;
    double max_v = (double)hi + alpha * span;
    return (int)llround(min_v + rng_uniform(rng) * (max_v - min_v));
}

static Genome breed_child(
    const Genome* a,
    const Genome* b,
    double mut_rate,
    double sigma_mat,
    double sigma_pst,
    bool sym_pst,
    bool use_blx,
    double blx_alpha,
    uint64_t* rng
) {
    Genome child = {0};
    child.material[PAWN] = 100; /* unit ruler */
    child.material[KING] = 0;

    for (int t = KNIGHT; t <= QUEEN; t++) {
        int v = crossover_gene(a->material[t], b->material[t], use_blx, blx_alpha, rng);
        /* Material genes (4 of 388) need higher mutation probability/step to discover 100..900 scale */
        double mat_rate = mut_rate * 3.0;
        if (mat_rate > 0.5) mat_rate = 0.5;
        if (rng_uniform(rng) < mat_rate)
            v += (int)llround(rng_gaussian(rng) * sigma_mat);
        child.material[t] = clamp_int(v, -2000, 3000);
    }

    int max_col = sym_pst ? 4 : 8;
    for (int p = 0; p < 6; p++) {
        for (int row = 0; row < 8; row++) {
            for (int col = 0; col < max_col; col++) {
                int sq = row * 8 + col;
                int v = 0;
                if (!(p == 0 && (row == 0 || row == 7))) {
                    v = crossover_gene(a->pst[p][sq], b->pst[p][sq], use_blx, blx_alpha, rng);
                    if (rng_uniform(rng) < mut_rate)
                        v += (int)llround(rng_gaussian(rng) * sigma_pst);
                    v = clamp_int(v, -250, 250);
                }
                child.pst[p][sq] = v;
                if (sym_pst)
                    child.pst[p][row * 8 + (7 - col)] = v;
            }
        }
    }

    return child;
}

static void ensure_dir(const char* dir) {
    char tmp[512];
    snprintf(tmp, sizeof(tmp), "%s", dir);
    for (char* p = tmp + 1; *p; p++) {
        if (*p == '/') {
            *p = '\0';
            mkdir(tmp, 0755);
            *p = '/';
        }
    }
    mkdir(tmp, 0755);
}

static int run_evolution(const GAConfig* cfg) {
    ensure_dir(cfg->out_dir);

    char log_path[512];
    snprintf(log_path, sizeof(log_path), "%s/evolution.csv", cfg->out_dir);
    FILE* csv = fopen(log_path, "w");
    if (!csv) {
        fprintf(stderr, "cannot open %s for writing\n", log_path);
        return 1;
    }

    fprintf(csv, "gen,best_fit,avg_fit,decisive_rate,avg_plies,checkmates,reps,ply_caps,"
                 "best_N,best_B,best_R,best_Q,"
                 "elite_N,elite_B,elite_R,elite_Q,"
                 "std_N,std_B,std_R,std_Q,"
                 "vs_gen0,vs_textbook,gen_sec\n");
    fflush(csv);

    uint64_t rng = cfg->seed ? cfg->seed : 1234567ULL;

    Individual pop[MAX_POP];
    Genome genomes[MAX_POP];

    for (int i = 0; i < cfg->pop_size; i++) {
        if (cfg->blank_init) {
            eval_init_blank_genome(&pop[i].genome, rng_next(&rng), 25, 12);
            if (cfg->sym_pst)
                symmetrize_genome(&pop[i].genome);
        } else {
            if (i == 0)
                eval_init_default_genome(&pop[i].genome);
            else {
                Genome base;
                eval_init_default_genome(&base);
                pop[i].genome = breed_child(&base, &base, cfg->mutation_rate, cfg->sigma_mat, cfg->sigma_pst,
                                            cfg->sym_pst, cfg->blend_crossover, cfg->blx_alpha, &rng);
            }
        }
        pop[i].fitness = 0.0;
    }

    Genome frozen_gen0 = {0};
    bool has_frozen_gen0 = false;

    int pairs_per_genome = cfg->games_per_genome / 2;
    if (pairs_per_genome < 1) pairs_per_genome = 1;
    int max_tasks = cfg->pop_size * pairs_per_genome * 2;
    PairingTask* tasks = malloc((size_t)max_tasks * sizeof(PairingTask));

    int elites = cfg->pop_size / 4;
    if (elites < 1) elites = 1;

    printf("GA start: depth=%d pop=%d gens=%d games/genome=%d threads=%d init=%s sym=%d cross=%s(%.2f) draw=%.2f seed=%llu out=%s\n",
           cfg->search_depth, cfg->pop_size, cfg->generations,
           pairs_per_genome * 2, cfg->num_threads,
           cfg->blank_init ? "blank" : "default",
           cfg->sym_pst ? 1 : 0,
           cfg->blend_crossover ? "blx" : "uniform",
           cfg->blx_alpha, cfg->draw_score,
           (unsigned long long)cfg->seed, cfg->out_dir);

    for (int gen = 0; gen < cfg->generations; gen++) {
        struct timespec t0, t1;
        clock_gettime(CLOCK_MONOTONIC, &t0);

        for (int i = 0; i < cfg->pop_size; i++)
            genomes[i] = pop[i].genome;

        /* Build balanced color-swapped pairings: each genome plays pairs_per_genome opponents x2 colors */
        int ntasks = 0;
        for (int i = 0; i < cfg->pop_size; i++) {
            for (int k = 0; k < pairs_per_genome; k++) {
                int opp = (int)(rng_next(&rng) % (uint64_t)cfg->pop_size);
                if (opp == i)
                    opp = (i + 1) % cfg->pop_size;
                int op = (int)(rng_next(&rng) % NUM_TRAIN_OPENINGS);
                tasks[ntasks++] = (PairingTask){ .white_idx = i,   .black_idx = opp, .opening_idx = op };
                tasks[ntasks++] = (PairingTask){ .white_idx = opp, .black_idx = i,   .opening_idx = op };
            }
        }

        double raw_scores[MAX_POP];
        BatchStats st = run_task_batch(
            genomes, cfg->pop_size, NULL,
            cfg->search_depth, cfg->search_depth, cfg->max_plies, cfg->draw_score,
            TRAIN_OPENINGS, NUM_TRAIN_OPENINGS,
            tasks, ntasks, cfg->num_threads, raw_scores
        );

        /* Normalize by actual games played per genome (since random pairing gives slight count variation) */
        int game_counts[MAX_POP] = {0};
        for (int t = 0; t < ntasks; t++) {
            game_counts[tasks[t].white_idx]++;
            game_counts[tasks[t].black_idx]++;
        }

        double sum_fit = 0.0;
        for (int i = 0; i < cfg->pop_size; i++) {
            pop[i].fitness = (game_counts[i] > 0) ? (raw_scores[i] / (double)game_counts[i]) : 0.0;
            sum_fit += pop[i].fitness;
        }

        qsort(pop, (size_t)cfg->pop_size, sizeof(Individual), cmp_individual_desc);

        if (!has_frozen_gen0) {
            frozen_gen0 = pop[0].genome;
            has_frozen_gen0 = true;
            char g0_path[512];
            snprintf(g0_path, sizeof(g0_path), "%s/gen_0000_anchor.genome", cfg->out_dir);
            eval_save_genome(&frozen_gen0, g0_path);
        }

        double vs_gen0 = -1.0;
        double vs_text = -1.0;
        bool is_eval_gen = (gen == 0 || (gen + 1) % cfg->eval_interval == 0 || gen == cfg->generations - 1);
        if (is_eval_gen) {
            vs_gen0 = eval_vs_anchor(&pop[0].genome, cfg->search_depth, &frozen_gen0, cfg->search_depth,
                                     cfg->eval_games, cfg->max_plies, cfg->num_threads,
                                     EVAL_OPENINGS, NUM_EVAL_OPENINGS);
            vs_text = eval_vs_anchor(&pop[0].genome, cfg->search_depth, &EVAL_DEFAULT_GENOME, cfg->search_depth,
                                     cfg->eval_games, cfg->max_plies, cfg->num_threads,
                                     EVAL_OPENINGS, NUM_EVAL_OPENINGS);

            char snap_path[512];
            snprintf(snap_path, sizeof(snap_path), "%s/gen_%04d_best.genome", cfg->out_dir, gen);
            eval_save_genome(&pop[0].genome, snap_path);
        }

        clock_gettime(CLOCK_MONOTONIC, &t1);
        double sec = elapsed_s(t0, t1);
        double dec_rate = (st.total_games > 0) ? (double)st.decisive_games / (double)st.total_games : 0.0;
        double avg_plies = (st.total_games > 0) ? (double)st.total_plies / (double)st.total_games : 0.0;

        /* Compute elite mean and std for N, B, R, Q */
        double e_mean[4] = {0}, e_std[4] = {0};
        for (int i = 0; i < elites; i++) {
            e_mean[0] += pop[i].genome.material[KNIGHT];
            e_mean[1] += pop[i].genome.material[BISHOP];
            e_mean[2] += pop[i].genome.material[ROOK];
            e_mean[3] += pop[i].genome.material[QUEEN];
        }
        for (int k = 0; k < 4; k++)
            e_mean[k] /= (double)elites;

        for (int i = 0; i < elites; i++) {
            double d0 = pop[i].genome.material[KNIGHT] - e_mean[0];
            double d1 = pop[i].genome.material[BISHOP] - e_mean[1];
            double d2 = pop[i].genome.material[ROOK]   - e_mean[2];
            double d3 = pop[i].genome.material[QUEEN]  - e_mean[3];
            e_std[0] += d0 * d0;
            e_std[1] += d1 * d1;
            e_std[2] += d2 * d2;
            e_std[3] += d3 * d3;
        }
        for (int k = 0; k < 4; k++)
            e_std[k] = sqrt(e_std[k] / (double)elites);

        fprintf(csv, "%d,%.4f,%.4f,%.4f,%.1f,%d,%d,%d,%d,%d,%d,%d,"
                     "%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,"
                     "%.4f,%.4f,%.3f\n",
                gen, pop[0].fitness, sum_fit / (double)cfg->pop_size,
                dec_rate, avg_plies, st.checkmates, st.repetitions, st.ply_caps,
                pop[0].genome.material[KNIGHT],
                pop[0].genome.material[BISHOP],
                pop[0].genome.material[ROOK],
                pop[0].genome.material[QUEEN],
                e_mean[0], e_mean[1], e_mean[2], e_mean[3],
                e_std[0], e_std[1], e_std[2], e_std[3],
                vs_gen0, vs_text, sec);
        fflush(csv);

        if (is_eval_gen || gen < 5) {
            printf("gen %3d | fit=%.3f | dec=%.1f%% plies=%.0f (M:%d R:%d C:%d) | N=%4d B=%4d R=%4d Q=%4d | vsG0=%.3f vsTxt=%.3f | %.2fs\n",
                   gen, pop[0].fitness, dec_rate * 100.0, avg_plies,
                   st.checkmates, st.repetitions, st.ply_caps,
                   pop[0].genome.material[KNIGHT],
                   pop[0].genome.material[BISHOP],
                   pop[0].genome.material[ROOK],
                   pop[0].genome.material[QUEEN],
                   vs_gen0, vs_text, sec);
            fflush(stdout);
        }

        if (gen == cfg->generations - 1)
            break;

        /* Linearly anneal mutation step size from 1.0x down to 0.25x over the run */
        double frac = (cfg->generations > 1) ? (double)gen / (double)(cfg->generations - 1) : 1.0;
        double cur_smat = cfg->sigma_mat * (1.0 - 0.75 * frac);
        double cur_spst = cfg->sigma_pst * (1.0 - 0.67 * frac);

        /* Breed next generation */
        Individual next_pop[MAX_POP];
        for (int i = 0; i < elites; i++) {
            next_pop[i].genome = pop[i].genome;
            next_pop[i].fitness = 0.0;
        }
        for (int i = elites; i < cfg->pop_size; i++) {
            int p1 = tournament_select(pop, cfg->pop_size, 3, &rng);
            int p2 = tournament_select(pop, cfg->pop_size, 3, &rng);
            next_pop[i].genome = breed_child(
                &pop[p1].genome, &pop[p2].genome,
                cfg->mutation_rate, cur_smat, cur_spst,
                cfg->sym_pst, cfg->blend_crossover, cfg->blx_alpha, &rng
            );
            next_pop[i].fitness = 0.0;
        }
        memcpy(pop, next_pop, (size_t)cfg->pop_size * sizeof(Individual));
    }

    char best_path[512];
    snprintf(best_path, sizeof(best_path), "%s/best_final.genome", cfg->out_dir);
    eval_save_genome(&pop[0].genome, best_path);

    free(tasks);
    fclose(csv);
    return 0;
}

static int run_match_cli(
    const char* path_a, int depth_a,
    const char* path_b, int depth_b,
    int num_games, int max_plies, int num_threads
) {
    Genome ga, gb;
    if (strcmp(path_a, "default") == 0) eval_init_default_genome(&ga);
    else if (!eval_load_genome(&ga, path_a)) {
        fprintf(stderr, "failed to load %s\n", path_a);
        return 1;
    }

    if (strcmp(path_b, "default") == 0) eval_init_default_genome(&gb);
    else if (!eval_load_genome(&gb, path_b)) {
        fprintf(stderr, "failed to load %s\n", path_b);
        return 1;
    }

    int half = num_games / 2;
    if (half < 1) half = 1;

    Genome pair[2] = { ga, gb };
    PairingTask* tasks_w = malloc((size_t)half * sizeof(PairingTask));
    PairingTask* tasks_b = malloc((size_t)half * sizeof(PairingTask));
    for (int i = 0; i < half; i++) {
        tasks_w[i] = (PairingTask){ .white_idx = 0, .black_idx = -1, .opening_idx = i % NUM_EVAL_OPENINGS };
        tasks_b[i] = (PairingTask){ .white_idx = 1, .black_idx = 0,  .opening_idx = i % NUM_EVAL_OPENINGS };
    }

    double sw[2] = {0}, sb[2] = {0};
    BatchStats st_w = run_task_batch(pair, 2, &gb, depth_a, depth_b, max_plies, 0.5,
                                     EVAL_OPENINGS, NUM_EVAL_OPENINGS, tasks_w, half, num_threads, sw);
    BatchStats st_b = run_task_batch(pair, 2, NULL, depth_b, depth_a, max_plies, 0.5,
                                     EVAL_OPENINGS, NUM_EVAL_OPENINGS, tasks_b, half, num_threads, sb);

    free(tasks_w);
    free(tasks_b);

    double total_a = sw[0] + sb[0];
    int total_g = 2 * half;
    double total_plies = (double)(st_w.total_plies + st_b.total_plies);
    int decisive = st_w.decisive_games + st_b.decisive_games;
    printf("MATCH A(%s@d%d) vs B(%s@d%d): %.1f / %d (%.2f%%) | dec=%.1f%% avg_plies=%.1f\n",
           path_a, depth_a, path_b, depth_b, total_a, total_g,
           100.0 * total_a / (double)total_g,
           100.0 * (double)decisive / (double)total_g,
           total_plies / (double)total_g);
    return 0;
}

int main(int argc, char** argv) {
    zobrist_init();
    Board dummy;
    board_init_startpos(&dummy);

    if (argc >= 6 && strcmp(argv[1], "--match") == 0) {
        const char* pa = argv[2];
        int da = atoi(argv[3]);
        const char* pb = argv[4];
        int db = atoi(argv[5]);
        int games = 64;
        int threads = 16;
        int max_plies = 160;
        for (int i = 6; i < argc; i++) {
            if (strcmp(argv[i], "--games") == 0 && i + 1 < argc) games = atoi(argv[++i]);
            else if (strcmp(argv[i], "--threads") == 0 && i + 1 < argc) threads = atoi(argv[++i]);
            else if (strcmp(argv[i], "--max-plies") == 0 && i + 1 < argc) max_plies = atoi(argv[++i]);
        }
        return run_match_cli(pa, da, pb, db, games, max_plies, threads);
    }

    if (argc >= 6 && strcmp(argv[1], "--sample") == 0) {
        Genome ga, gb;
        if (strcmp(argv[2], "default") == 0) eval_init_default_genome(&ga);
        else if (!eval_load_genome(&ga, argv[2])) return 1;
        int da = atoi(argv[3]);
        if (strcmp(argv[4], "default") == 0) eval_init_default_genome(&gb);
        else if (!eval_load_genome(&gb, argv[4])) return 1;
        int db = atoi(argv[5]);
        const char* fen = (argc >= 7) ? argv[6] : "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
        TTTable w_tt, b_tt;
        tt_table_alloc(&w_tt, GA_TT_ENTRIES);
        tt_table_alloc(&b_tt, GA_TT_ENTRIES);
        GameResult r = ga_play_game(&ga, da, &gb, db, fen, 160, &w_tt, &b_tt, true);
        printf("RESULT: %s (%s) in %d plies\n",
               r.outcome == GAME_WHITE_WIN ? "1-0" : (r.outcome == GAME_BLACK_WIN ? "0-1" : "1/2-1/2"),
               r.reason, r.plies);
        tt_table_free(&w_tt);
        tt_table_free(&b_tt);
        return 0;
    }

    GAConfig cfg = {
        .pop_size = 32,
        .generations = 200,
        .games_per_genome = 16,
        .search_depth = 1,
        .max_plies = 160,
        .num_threads = 16,
        .eval_games = 32,
        .eval_interval = 10,
        .mutation_rate = 0.10,
        .sigma_mat = 70.0,
        .sigma_pst = 12.0,
        .seed = 42,
        .blank_init = true,
        .sym_pst = false,
        .blend_crossover = false,
        .blx_alpha = 0.25,
        .draw_score = 0.50,
        .out_dir = "runs/default"
    };

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--depth") == 0 && i + 1 < argc) cfg.search_depth = atoi(argv[++i]);
        else if (strcmp(argv[i], "--gens") == 0 && i + 1 < argc) cfg.generations = atoi(argv[++i]);
        else if (strcmp(argv[i], "--pop") == 0 && i + 1 < argc) cfg.pop_size = atoi(argv[++i]);
        else if (strcmp(argv[i], "--games") == 0 && i + 1 < argc) cfg.games_per_genome = atoi(argv[++i]);
        else if (strcmp(argv[i], "--max-plies") == 0 && i + 1 < argc) cfg.max_plies = atoi(argv[++i]);
        else if (strcmp(argv[i], "--threads") == 0 && i + 1 < argc) cfg.num_threads = atoi(argv[++i]);
        else if (strcmp(argv[i], "--eval-games") == 0 && i + 1 < argc) cfg.eval_games = atoi(argv[++i]);
        else if (strcmp(argv[i], "--eval-interval") == 0 && i + 1 < argc) cfg.eval_interval = atoi(argv[++i]);
        else if (strcmp(argv[i], "--mut") == 0 && i + 1 < argc) cfg.mutation_rate = atof(argv[++i]);
        else if (strcmp(argv[i], "--sigma-mat") == 0 && i + 1 < argc) cfg.sigma_mat = atof(argv[++i]);
        else if (strcmp(argv[i], "--sigma-pst") == 0 && i + 1 < argc) cfg.sigma_pst = atof(argv[++i]);
        else if (strcmp(argv[i], "--seed") == 0 && i + 1 < argc) cfg.seed = strtoull(argv[++i], NULL, 10);
        else if (strcmp(argv[i], "--sym") == 0) cfg.sym_pst = true;
        else if (strcmp(argv[i], "--crossover") == 0 && i + 1 < argc) {
            i++;
            cfg.blend_crossover = (strcmp(argv[i], "blx") == 0 || strcmp(argv[i], "blend") == 0);
        }
        else if (strcmp(argv[i], "--blx-alpha") == 0 && i + 1 < argc) cfg.blx_alpha = atof(argv[++i]);
        else if (strcmp(argv[i], "--draw-score") == 0 && i + 1 < argc) cfg.draw_score = atof(argv[++i]);
        else if (strcmp(argv[i], "--init") == 0 && i + 1 < argc) {
            i++;
            cfg.blank_init = (strcmp(argv[i], "blank") == 0);
        }
        else if (strcmp(argv[i], "--out-dir") == 0 && i + 1 < argc) cfg.out_dir = argv[++i];
    }

    if (cfg.pop_size > MAX_POP) cfg.pop_size = MAX_POP;
    if (cfg.pop_size < 4) cfg.pop_size = 4;

    return run_evolution(&cfg);
}
