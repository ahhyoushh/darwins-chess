#include "search.h"
#include "board.h"
#include "move.h"
#include "movegen.h"
#include "eval.h"
#include "tt.h"

#include <stdint.h>
#include <sys/types.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define INF 1000000000
#define MAX_Q_DEPTH 10

static int quiescence(SearchCtx* ctx, Board* b, int alpha, int beta, int ply, int qply);
static void prioritize_move(MoveList* moves, Move preferred);

/*
 * Time management / stop-polling interval. search.c doesn't know it's
 * talking UCI -- it just checks a deadline and calls back into whatever
 * poll function the caller handed it, every POLL_NODE_INTERVAL nodes.
 */
#define POLL_NODE_INTERVAL 2048

static SearchCtx default_ctx = {0};

static SearchCtx* get_default_ctx(void) {
    default_ctx.genome = eval_get_genome();
    default_ctx.tt = tt_default_table();
    return &default_ctx;
}

void search_ctx_init(SearchCtx* ctx, TTTable* tt, const Genome* genome) {
    memset(ctx, 0, sizeof(*ctx));
    ctx->tt = tt;
    ctx->genome = genome ? genome : &EVAL_DEFAULT_GENOME;
}

static double elapsed_ms_since(struct timespec start) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);

    return (double)(now.tv_sec - start.tv_sec) * 1000.0 +
           (double)(now.tv_nsec - start.tv_nsec) / 1000000.0;
}

static void check_time_and_poll(SearchCtx* ctx) {
    if (ctx->search_aborted)
        return;

    if (!ctx->has_deadline && !ctx->active_poll)
        return;

    if (ctx->nodes_searched < ctx->next_poll_node)
        return;

    ctx->next_poll_node = ctx->nodes_searched + POLL_NODE_INTERVAL;

    if (ctx->has_deadline &&
        elapsed_ms_since(ctx->search_start) >= (double)ctx->time_limit_ms) {
        ctx->search_aborted = true;
        return;
    }

    if (ctx->active_poll) {
        SearchPollResult r = ctx->active_poll();

        if (r == SEARCH_POLL_STOP || r == SEARCH_POLL_QUIT)
            ctx->search_aborted = true;
    }
}

static int evaluate_for_side_to_move(const SearchCtx* ctx, const Board* b) {
    const Genome* g = ctx->genome ? ctx->genome : &EVAL_DEFAULT_GENOME;
    int score = evaluate_with_genome(b, g);

    if (b->side_to_move == BLACK)
        score = -score;

    return score;
}

static int move_score(const Board* b, Move m) {
    int attacker = material_value(abs(b->squares[m.from_row][m.from_col]));
    int victim = 0;

    if (m.type == EN_PASSANT) {
        victim = 100;
    } else {
        victim = material_value(abs(b->squares[m.to_row][m.to_col]));
    }

    if (victim == 0 && m.type != PROMO)
        return 0;

    int score = victim * 1000 - attacker;

    if (m.type == PROMO)
        score += material_value(m.promo_piece);

    return score;
}

static int score_to_tt(int score, int ply) {
    if (score >= MATE_THRESHOLD)
        return score + ply;
    if (score <= -MATE_THRESHOLD)
        return score - ply;
    return score;
}

static int score_from_tt(int score, int ply) {
    if (score >= MATE_THRESHOLD)
        return score - ply;
    if (score <= -MATE_THRESHOLD)
        return score + ply;
    return score;
}

static bool is_repetition(const SearchCtx* ctx, const Board* b, int base, int ply) {
    int cur = base + ply;
    int min_idx = cur - b->halfmove_clock;
    if (min_idx < 0)
        min_idx = 0;

    int game_hits = 0;
    for (int i = cur - 2; i >= min_idx; i -= 2) {
        if (ctx->rep_stack[i] == b->hash) {
            if (i >= base)
                return true;
            game_hits++;
            if (game_hits >= 2)
                return true;
        }
    }
    return false;
}

static bool is_tactical_move(const Board* b, Move m) {
    return b->squares[m.to_row][m.to_col] != EMPTY ||
           m.type == PROMO ||
           m.type == EN_PASSANT;
}

static void order_moves(const Board* b, MoveList* moves) {
    int scores[MAX_MOVES];

    for (int i = 0; i < moves->count; i++)
        scores[i] = move_score(b, moves->moves[i]);

    for (int i = 1; i < moves->count; i++) {
        Move key = moves->moves[i];
        int key_score = scores[i];

        int j = i - 1;

        while (j >= 0 && scores[j] < key_score) {
            moves->moves[j + 1] = moves->moves[j];
            scores[j + 1] = scores[j];
            j--;
        }

        moves->moves[j + 1] = key;
        scores[j + 1] = key_score;
    }
}

static int negamax_node(SearchCtx* ctx, Board* b, int depth, int alpha, int beta, int ply, int base) {

    ctx->nodes_searched++;

    check_time_and_poll(ctx);

    if (ctx->search_aborted)
        return 0;

    if (ply >= MAX_SEARCH_DEPTH)
        return evaluate_for_side_to_move(ctx, b);

    if (ply > 0 && is_repetition(ctx, b, base, ply))
        return 0;

    bool has_tt_move = false;
    Move tt_move = (Move){0};

    TTEntry* tte = ctx->tt ? tt_table_probe(ctx->tt, b->hash) : NULL;
    if (tte) {
        if (tte->has_move) {
            tt_move = tte->best_move;
            has_tt_move = true;
        }

        if (tte->depth >= depth) {
            int tt_score = score_from_tt(tte->score, ply);

            if (tte->flag == TT_EXACT) {
                return tt_score;
            } else if (tte->flag == TT_LOWERBOUND) {
                if (tt_score > alpha) alpha = tt_score;
            } else if (tte->flag == TT_UPPERBOUND) {
                if (tt_score < beta) beta = tt_score;
            }
            if (alpha >= beta) {
                return tt_score;
            }
        }
    }

    if (depth <= 0)
        return quiescence(ctx, b, alpha, beta, ply, 0);

    MoveList moves;
    generate_legal_moves(b, &moves);

    if (moves.count == 0) {
        if (is_in_check(b, b->side_to_move))
            return -MATE_SCORE + ply;

        return 0; // STALEMATE
    }

    if (ply > 0 && b->halfmove_clock >= 100)
        return 0;

    order_moves(b, &moves);

    if (has_tt_move)
        prioritize_move(&moves, tt_move);

    int alpha_start = alpha;
    int best_score = -INF;
    Move best_move = moves.moves[0];

    for (int i = 0; i < moves.count; i++) {

        Move m = moves.moves[i];
        Undo u;

        board_make_move(b, m, &u);
        ctx->rep_stack[base + ply + 1] = b->hash;

        int score = -negamax_node(ctx, b, depth - 1, -beta, -alpha, ply + 1, base); // oou shi recursion

        board_unmake_move(b, m, &u);

        if (ctx->search_aborted)
            return 0; // partial result, ancestor discards it anyway

        if (score > best_score) {
            best_score = score;
            best_move = m;
        }
        if (score > alpha)
            alpha = score;

        if (alpha >= beta)
            break;
    }

    if (ctx->tt) {
        TTFlag flag;
        if (best_score <= alpha_start)
            flag = TT_UPPERBOUND;
        else if (best_score >= beta)
            flag = TT_LOWERBOUND;
        else
            flag = TT_EXACT;

        tt_table_store(ctx->tt, b->hash, depth, score_to_tt(best_score, ply), flag, best_move, true);
    }

    return best_score;
}

int negamax(Board* b, int depth, int alpha, int beta) {
    SearchCtx* ctx = get_default_ctx();
    ctx->rep_stack[0] = b->hash;
    return negamax_node(ctx, b, depth, alpha, beta, 0, 0);
}

static bool same_move(Move a, Move b) {
    return a.from_row == b.from_row &&
           a.from_col == b.from_col &&
           a.to_row == b.to_row &&
           a.to_col == b.to_col &&
           a.type == b.type &&
           a.promo_piece == b.promo_piece;
}

static void prioritize_move(MoveList* moves, Move preferred) {
    for (int i = 0; i < moves->count; i++) {
        if (same_move(moves->moves[i], preferred)) {
            Move temp = moves->moves[0];
            moves->moves[0] = moves->moves[i];
            moves->moves[i] = temp;

            return;
        }
    }
}

/*
 * Walk the TT forward from b along stored best-moves to build a PV.
 * Re-verifies each move is actually legal in the position it's played
 * from -- the TT has no verification key, just the 64-bit hash, so a
 * collision could otherwise hand back a garbage move here.
 */
static int collect_pv(const SearchCtx* ctx, const Board* b, Move* pv, int max_len) {
    if (!ctx->tt)
        return 0;

    Board scratch = *b;
    uint64_t seen[MAX_SEARCH_DEPTH];
    int len = 0;

    if (max_len > MAX_SEARCH_DEPTH)
        max_len = MAX_SEARCH_DEPTH;

    while (len < max_len) {
        for (int i = 0; i < len; i++) {
            if (seen[i] == scratch.hash)
                return len;
        }
        seen[len] = scratch.hash;

        TTEntry* tte = tt_table_probe(ctx->tt, scratch.hash);

        if (!tte || !tte->has_move)
            break;

        MoveList moves;
        generate_legal_moves(&scratch, &moves);

        bool found = false;
        for (int i = 0; i < moves.count; i++) {
            if (same_move(moves.moves[i], tte->best_move)) {
                found = true;
                break;
            }
        }

        if (!found)
            break;

        Undo u;
        board_make_move(&scratch, tte->best_move, &u);

        pv[len++] = tte->best_move;
    }

    return len;
}

static Move search_at_depth(
    SearchCtx* ctx,
    Board* b,
    int depth,
    Move preferred_move,
    bool has_preferred_move,
    int* out_score,
    bool* out_aborted
) {
    MoveList moves;

    generate_legal_moves(b, &moves);

    *out_aborted = false;

    if (moves.count == 0) {
        Move no_move = {0};
        if (out_score) {
            *out_score = is_in_check(b, b->side_to_move) ? -MATE_SCORE : 0;
        }
        return no_move;
    }

    order_moves(b, &moves);

    if (has_preferred_move)
        prioritize_move(&moves, preferred_move);

    TTEntry* tte = ctx->tt ? tt_table_probe(ctx->tt, b->hash) : NULL;
    if (tte && tte->has_move)
        prioritize_move(&moves, tte->best_move);

    Move best_move = moves.moves[0];

    int base = ctx->game_history_len;
    ctx->rep_stack[base] = b->hash;

    int alpha = -INF;
    int beta = INF;

    for (int i = 0; i < moves.count; i++) {
        Move m = moves.moves[i];
        Undo u;

        board_make_move(b, m, &u);
        ctx->rep_stack[base + 1] = b->hash;

        int score = -negamax_node(ctx, b, depth - 1, -beta, -alpha, 1, base);

        board_unmake_move(b, m, &u);

        if (ctx->search_aborted) {
            *out_aborted = true;
            break;
        }

        if (score > alpha) {
            alpha = score;
            best_move = m;
        }
    }

    if (!*out_aborted && ctx->tt)
        tt_table_store(ctx->tt, b->hash, depth, score_to_tt(alpha, 0), TT_EXACT, best_move, true);

    if (out_score)
        *out_score = alpha;

    return best_move;
}

Move search_ctx_best_move(SearchCtx* ctx, Board* b, int max_depth, int* out_score) {
    Move best_move = (Move){0};
    bool has_best_move = false;
    int score = 0;

    if (max_depth < 1)
        max_depth = 1;
    if (max_depth > MAX_SEARCH_DEPTH)
        max_depth = MAX_SEARCH_DEPTH;

    ctx->search_aborted = false;
    ctx->has_deadline = false;
    ctx->active_poll = NULL;
    ctx->next_poll_node = POLL_NODE_INTERVAL;

    for (int depth = 1; depth <= max_depth; depth++) {
        bool aborted = false;

        best_move = search_at_depth(ctx, b, depth, best_move, has_best_move, &score, &aborted);
        has_best_move = true;
    }

    if (out_score)
        *out_score = score;

    return best_move;
}

int search_ctx_quiesce(SearchCtx* ctx, Board* b, int alpha, int beta) {
    ctx->search_aborted = false;
    ctx->has_deadline = false;
    ctx->active_poll = NULL;
    return quiescence(ctx, b, alpha, beta, 0, 0);
}

Move search_best_move(Board* b, int max_depth) {
    SearchCtx* ctx = get_default_ctx();
    return search_ctx_best_move(ctx, b, max_depth, NULL);
}

Move search_best_move_timed(
    Board* b,
    SearchLimits limits,
    search_info_fn on_info,
    search_poll_fn poll
) {
    SearchCtx* ctx = get_default_ctx();
    Move best_move = (Move){0};
    bool has_best_move = false;

    ctx->search_aborted = false;
    ctx->active_poll = poll;
    ctx->next_poll_node = POLL_NODE_INTERVAL;

    ctx->has_deadline = limits.has_time_limit;
    ctx->time_limit_ms = limits.time_limit_ms;
    clock_gettime(CLOCK_MONOTONIC, &ctx->search_start);

    int max_depth = limits.max_depth;

    if (max_depth < 1)
        max_depth = 1;
    if (max_depth > MAX_SEARCH_DEPTH)
        max_depth = MAX_SEARCH_DEPTH;

    for (int depth = 1; depth <= max_depth; depth++) {
        int score = 0;
        bool depth_aborted = false;

        Move depth_move = search_at_depth(
            ctx, b, depth, best_move, has_best_move, &score, &depth_aborted
        );

        if (depth_aborted) {
            if (!has_best_move) {
                /*
                 * No previously completed depth to fall back on (this
                 * was depth 1 itself getting aborted). search_at_depth
                 * seeds best_move with a legal move before it starts
                 * comparing, so use that instead of leaving best_move
                 * as the zeroed-out sentinel -- we must always hand
                 * back a legal move here, not garbage.
                 */
                best_move = depth_move;
            }
            break; /* discard this depth's partial result otherwise */
        }

        best_move = depth_move;
        has_best_move = true;

        if (on_info) {
            Move pv[MAX_SEARCH_DEPTH];
            int pv_len = collect_pv(ctx, b, pv, depth);

            if (pv_len == 0) {
                pv[0] = best_move;
                pv_len = 1;
            }

            uint64_t time_ms = (uint64_t)elapsed_ms_since(ctx->search_start);

            on_info(depth, score, ctx->nodes_searched, time_ms, pv, pv_len);
        }

        if (ctx->search_aborted)
            break;

        /*
         * Simple time-management heuristic, no branching-factor model:
         * each depth usually costs several times the previous one, so
         * if more than half the budget is already gone, don't start a
         * depth we probably can't finish.
         */
        if (ctx->has_deadline &&
            elapsed_ms_since(ctx->search_start) > (double)ctx->time_limit_ms * 0.5) {
            break;
        }
    }

    return best_move;
}

void search_reset_nodes(void) {
    get_default_ctx()->nodes_searched = 0;
}

uint64_t search_get_nodes(void) {
    return get_default_ctx()->nodes_searched;
}

void search_ctx_set_history(SearchCtx* ctx, const uint64_t* hashes, int count) {
    if (!hashes || count <= 0) {
        ctx->game_history_len = 0;
        return;
    }

    if (count > MAX_GAME_HISTORY) {
        hashes += (count - MAX_GAME_HISTORY);
        count = MAX_GAME_HISTORY;
    }

    for (int i = 0; i < count; i++)
        ctx->rep_stack[i] = hashes[i];

    ctx->game_history_len = count;
}

void search_clear_history(void) {
    get_default_ctx()->game_history_len = 0;
}

void search_set_history(const uint64_t* hashes, int count) {
    search_ctx_set_history(get_default_ctx(), hashes, count);
}

static int quiescence(SearchCtx* ctx, Board* b, int alpha, int beta, int ply, int qply) {
    ctx->nodes_searched++;

    check_time_and_poll(ctx);

    if (ctx->search_aborted)
        return 0;

    if (ply >= MAX_SEARCH_DEPTH || qply >= MAX_Q_DEPTH)
        return evaluate_for_side_to_move(ctx, b);

    bool in_check = is_in_check(b, b->side_to_move);

    if (in_check) {
        MoveList moves;
        generate_legal_moves(b, &moves);

        if (moves.count == 0)
            return -MATE_SCORE + ply;

        order_moves(b, &moves);

        for (int i = 0; i < moves.count; i++) {
            Move m = moves.moves[i];
            Undo u;

            board_make_move(b, m, &u);
            int score = -quiescence(ctx, b, -beta, -alpha, ply + 1, qply + 1);
            board_unmake_move(b, m, &u);

            if (ctx->search_aborted)
                return 0;

            if (score >= beta) return beta;
            if (score > alpha) alpha = score;
        }
        return alpha;
    }

    if (b->halfmove_clock >= 100)
        return 0;

    int stand_pat = evaluate_for_side_to_move(ctx, b);

    if (stand_pat >= beta) return beta;
    if (stand_pat > alpha) alpha = stand_pat;

    MoveList moves;
    generate_all_moves(b, &moves);

    int tactical_count = 0;
    for (int i = 0; i < moves.count; i++) {
        if (is_tactical_move(b, moves.moves[i]))
            moves.moves[tactical_count++] = moves.moves[i];
    }
    moves.count = tactical_count;

    order_moves(b, &moves);

    for (int i = 0; i < moves.count; i++) {
        Move m = moves.moves[i];
        Undo u;

        board_make_move(b, m, &u);

        if (is_in_check(b, -b->side_to_move)) {
            board_unmake_move(b, m, &u);
            continue;
        }

        int score = -quiescence(ctx, b, -beta, -alpha, ply + 1, qply + 1);
        board_unmake_move(b, m, &u);

        if (ctx->search_aborted)
            return 0;

        if (score >= beta) return beta;
        if (score > alpha) alpha = score;
    }
    return alpha;
}
