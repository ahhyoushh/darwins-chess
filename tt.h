#ifndef TT_H
#define TT_H

#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "move.h"

typedef enum { TT_EXACT, TT_LOWERBOUND, TT_UPPERBOUND } TTFlag;

typedef struct {
    uint64_t hash;
    int depth;
    int score;
    TTFlag flag;
    Move best_move;
    bool has_move;   // was there a legal move stored (checkmate/stalemate nodes have none)
} TTEntry;

typedef struct {
    TTEntry* entries;
    size_t size;
} TTTable;

void tt_init(void);
void tt_clear(void);
TTTable* tt_default_table(void);
TTEntry* tt_probe(uint64_t hash);
void tt_store(uint64_t hash, int depth, int score, TTFlag flag, Move best_move, bool has_move);

bool tt_table_alloc(TTTable* t, size_t pow2_entries);
void tt_table_free(TTTable* t);
void tt_table_clear(TTTable* t);
TTEntry* tt_table_probe(TTTable* t, uint64_t hash);
void tt_table_store(TTTable* t, uint64_t hash, int depth, int score, TTFlag flag, Move best_move, bool has_move);

#endif
