#include "eval.h"
#include "board.h"

#include <stdio.h>
#include <stdlib.h>

#define PAWN_VALUE   100
#define KNIGHT_VALUE 320
#define BISHOP_VALUE 330
#define ROOK_VALUE   500
#define QUEEN_VALUE  900

/* eval.c */

const Genome EVAL_DEFAULT_GENOME = {
    .material = {
        0,
        PAWN_VALUE,
        KNIGHT_VALUE,
        BISHOP_VALUE,
        ROOK_VALUE,
        QUEEN_VALUE,
        0
    },
    .pst = {
        /* PAWN */
        {
             0,  0,  0,  0,  0,  0,  0,  0,
             5, 10, 10,-20,-20, 10, 10,  5,
             5, -5,-10,  0,  0,-10, -5,  5,
             0,  0,  0, 20, 20,  0,  0,  0,
             5,  5, 10, 25, 25, 10,  5,  5,
            10, 10, 20, 30, 30, 20, 10, 10,
            50, 50, 50, 50, 50, 50, 50, 50,
             0,  0,  0,  0,  0,  0,  0,  0
        },
        /* KNIGHT */
        {
           -50,-40,-30,-30,-30,-30,-40,-50,
           -40,-20,  0,  5,  5,  0,-20,-40,
           -30,  5, 10, 15, 15, 10,  5,-30,
           -30,  0, 15, 20, 20, 15,  0,-30,
           -30,  5, 15, 20, 20, 15,  5,-30,
           -30,  0, 10, 15, 15, 10,  0,-30,
           -40,-20,  0,  0,  0,  0,-20,-40,
           -50,-40,-30,-30,-30,-30,-40,-50
        },
        /* BISHOP */
        {
           -20,-10,-10,-10,-10,-10,-10,-20,
           -10,  5,  0,  0,  0,  0,  5,-10,
           -10, 10, 10, 10, 10, 10, 10,-10,
           -10,  0, 10, 10, 10, 10,  0,-10,
           -10,  5,  5, 10, 10,  5,  5,-10,
           -10,  0,  5, 10, 10,  5,  0,-10,
           -10,  0,  0,  0,  0,  0,  0,-10,
           -20,-10,-10,-10,-10,-10,-10,-20
        },
        /* ROOK */
        {
             0,  0,  5, 10, 10,  5,  0,  0,
            -5,  0,  0,  0,  0,  0,  0, -5,
            -5,  0,  0,  0,  0,  0,  0, -5,
            -5,  0,  0,  0,  0,  0,  0, -5,
            -5,  0,  0,  0,  0,  0,  0, -5,
            -5,  0,  0,  0,  0,  0,  0, -5,
             5, 10, 10, 10, 10, 10, 10,  5,
             0,  0,  5, 10, 10,  5,  0,  0
        },
        /* QUEEN */
        {
           -20,-10,-10, -5, -5,-10,-10,-20,
           -10,  0,  0,  0,  0,  0,  0,-10,
           -10,  0,  5,  5,  5,  5,  0,-10,
            -5,  0,  5,  5,  5,  5,  0, -5,
             0,  0,  5,  5,  5,  5,  0, -5,
           -10,  5,  5,  5,  5,  5,  5,-10,
           -10,  0,  5,  0,  0,  0,  0,-10,
           -20,-10,-10, -5, -5,-10,-10,-20
        },
        /* KING */
        {
            20, 30, 10,  0,  0, 10, 30, 20,
            20, 20,  0,  0,  0,  0, 20, 20,
           -10,-20,-20,-20,-20,-20,-20,-10,
           -20,-30,-30,-40,-40,-30,-30,-20,
           -30,-40,-40,-50,-50,-40,-40,-30,
           -30,-40,-40,-50,-50,-40,-40,-30,
           -30,-40,-40,-50,-50,-40,-40,-30,
           -30,-40,-40,-50,-50,-40,-40,-30
        }
    }
};

static const Genome* active_genome = &EVAL_DEFAULT_GENOME;

void eval_set_genome(const Genome* g) {
    active_genome = g ? g : &EVAL_DEFAULT_GENOME;
}

const Genome* eval_get_genome(void) {
    return active_genome;
}

void eval_init_default_genome(Genome* g) {
    *g = EVAL_DEFAULT_GENOME;
}

static uint64_t splitmix64(uint64_t* state) {
    uint64_t z = (*state += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}

static int rand_symmetric(uint64_t* state, int amplitude) {
    if (amplitude <= 0)
        return 0;
    uint64_t span = (uint64_t)(2 * amplitude + 1);
    return (int)(splitmix64(state) % span) - amplitude;
}

void eval_init_blank_genome(Genome* g, uint64_t seed, int mat_jitter, int pst_jitter) {
    uint64_t rng = seed ? seed : 1ULL;

    g->material[0] = 0;
    g->material[PAWN] = PAWN_VALUE; /* fixed unit ruler */
    g->material[KING] = 0;

    for (int t = KNIGHT; t <= QUEEN; t++)
        g->material[t] = rand_symmetric(&rng, mat_jitter);

    for (int p = 0; p < 6; p++) {
        for (int sq = 0; sq < 64; sq++) {
            /* Keep promotion/back ranks for pawns zeroed since pawns never occupy them */
            if (p == 0 && (sq < 8 || sq >= 56))
                g->pst[p][sq] = 0;
            else
                g->pst[p][sq] = rand_symmetric(&rng, pst_jitter);
        }
    }
}

bool eval_save_genome(const Genome* g, const char* path) {
    FILE* f = fopen(path, "w");
    if (!f)
        return false;

    fprintf(f, "# darwins-chess genome v1\n");
    fprintf(f, "material %d %d %d %d %d\n",
            g->material[PAWN],
            g->material[KNIGHT],
            g->material[BISHOP],
            g->material[ROOK],
            g->material[QUEEN]);

    static const char* names[6] = {"pawn", "knight", "bishop", "rook", "queen", "king"};
    for (int p = 0; p < 6; p++) {
        fprintf(f, "pst %s\n", names[p]);
        for (int row = 0; row < 8; row++) {
            for (int col = 0; col < 8; col++) {
                fprintf(f, "%s%d", col == 0 ? "" : " ", g->pst[p][row * 8 + col]);
            }
            fprintf(f, "\n");
        }
    }

    fclose(f);
    return true;
}

bool eval_load_genome(Genome* g, const char* path) {
    FILE* f = fopen(path, "r");
    if (!f)
        return false;

    Genome tmp = {0};
    char line[512];
    bool got_mat = false;
    int psts_read = 0;

    while (fgets(line, sizeof(line), f)) {
        if (line[0] == '#' || line[0] == '\n' || line[0] == '\r')
            continue;

        if (sscanf(line, "material %d %d %d %d %d",
                   &tmp.material[PAWN],
                   &tmp.material[KNIGHT],
                   &tmp.material[BISHOP],
                   &tmp.material[ROOK],
                   &tmp.material[QUEEN]) == 5) {
            got_mat = true;
            continue;
        }

        char tag[32];
        if (sscanf(line, "pst %31s", tag) == 1 && psts_read < 6) {
            for (int row = 0; row < 8; row++) {
                if (!fgets(line, sizeof(line), f)) {
                    fclose(f);
                    return false;
                }
                int* dst = &tmp.pst[psts_read][row * 8];
                if (sscanf(line, "%d %d %d %d %d %d %d %d",
                           &dst[0], &dst[1], &dst[2], &dst[3],
                           &dst[4], &dst[5], &dst[6], &dst[7]) != 8) {
                    fclose(f);
                    return false;
                }
            }
            psts_read++;
        }
    }

    fclose(f);
    if (!got_mat || psts_read != 6)
        return false;

    *g = tmp;
    return true;
}

static inline int pst_value(const Genome* g, int type, int row, int col, int color) {
    int pst_row = (color == WHITE) ? row : 7 - row;
    int square = pst_row * 8 + col;
    if (type < PAWN || type > KING)
        return 0;
    return g->pst[type - 1][square];
}

int material_value(int type) {
    switch (type) {
        case PAWN: return PAWN_VALUE;
        case KNIGHT: return KNIGHT_VALUE;
        case BISHOP: return BISHOP_VALUE;
        case ROOK: return ROOK_VALUE;
        case QUEEN: return QUEEN_VALUE;
        case KING: return 0;
        default: return 0;
    }
}

int evaluate_with_genome(const Board* b, const Genome* g) {
    int score = 0;

    for (int row = 0; row < 8; row++) {
        for (int col = 0; col < 8; col++) {
            int piece = b->squares[row][col];

            if (piece == EMPTY)
                continue;

            int color = (piece > 0) ? WHITE : BLACK;
            int type = abs(piece);

            int material = g->material[type];
            int positional = pst_value(g, type, row, col, color);

            score += color * (material + positional);
        }
    }

    return score;
}

int evaluate(const Board* b) {
    return evaluate_with_genome(b, active_genome);
}
