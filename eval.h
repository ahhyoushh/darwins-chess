#ifndef EVAL_H
#define EVAL_H

#include "board.h"
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    int material[7]; /* indexed by piece type: PAWN(1)..KING(6); PAWN fixed at 100 */
    int pst[6][64];  /* [type - 1][pst_row * 8 + col], rank 1..8 for White */
} Genome;

extern const Genome EVAL_DEFAULT_GENOME;

void eval_set_genome(const Genome* g);
const Genome* eval_get_genome(void);

void eval_init_default_genome(Genome* g);
void eval_init_blank_genome(Genome* g, uint64_t seed, int mat_jitter, int pst_jitter);

bool eval_save_genome(const Genome* g, const char* path);
bool eval_load_genome(Genome* g, const char* path);

int evaluate_with_genome(const Board* b, const Genome* g);
int evaluate(const Board* b);

int material_value(int type); // baseline ordering values (decoupled from evolving genome)
#endif
