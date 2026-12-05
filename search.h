#ifndef SEARCH_H
#define SEARCH_H

#include "board.h"
#include "eval.h"
#include "tt.h"

#include <stdint.h>
#include <stdbool.h>
#include <time.h>

#define MAX_SEARCH_DEPTH 64
#define MATE_SCORE       1000000
#define MATE_THRESHOLD   (MATE_SCORE - MAX_SEARCH_DEPTH)
#define MAX_GAME_HISTORY 1024

/* Returned by a search_poll_fn so the search knows whether to keep going.
 * search.c has no idea what UCI is -- the caller (uci.c) decides what
 * "stop"/"quit" mean and hands back one of these. */
typedef enum {
    SEARCH_POLL_CONTINUE,
    SEARCH_POLL_STOP,
    SEARCH_POLL_QUIT
} SearchPollResult;

typedef SearchPollResult (*search_poll_fn)(void);

/* Called once per completed iterative-deepening depth. pv[0..pv_len-1] is
 * the principal variation for that depth (pv[0] == the best move). */
typedef void (*search_info_fn)(
    int depth,
    int score,
    uint64_t nodes,
    uint64_t time_ms,
    const Move* pv,
    int pv_len
);

typedef struct {
    bool    has_time_limit;
    int64_t time_limit_ms;
    int     max_depth;   /* always set; search_best_move_timed clamps it */
} SearchLimits;

typedef struct {
    uint64_t        nodes_searched;
    uint64_t        rep_stack[MAX_GAME_HISTORY + MAX_SEARCH_DEPTH + 2];
    int             game_history_len;

    bool            search_aborted;
    bool            has_deadline;
    int64_t         time_limit_ms;
    struct timespec search_start;
    search_poll_fn  active_poll;
    uint64_t        next_poll_node;

    const Genome*   genome;
    TTTable*        tt;
} SearchCtx;

void search_ctx_init(SearchCtx* ctx, TTTable* tt, const Genome* genome);
void search_ctx_set_history(SearchCtx* ctx, const uint64_t* hashes, int count);
Move search_ctx_best_move(SearchCtx* ctx, Board* b, int max_depth, int* out_score);
int  search_ctx_quiesce(SearchCtx* ctx, Board* b, int alpha, int beta);

int negamax(Board* b, int depth, int alpha, int beta);

Move search_best_move(Board* b, int depth);

Move search_best_move_timed(
    Board* b,
    SearchLimits limits,
    search_info_fn on_info,
    search_poll_fn poll
);

void search_reset_nodes(void);

uint64_t search_get_nodes(void);

void search_clear_history(void);

void search_set_history(const uint64_t* hashes, int count);

#endif
