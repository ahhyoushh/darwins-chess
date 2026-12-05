#include "tt.h"
#include <stdlib.h>
#include <string.h>

#define TT_SIZE (1 << 20)   // ~1M entries — power of 2 so masking works

static TTEntry default_entries[TT_SIZE];
static TTTable default_table = { default_entries, TT_SIZE };

void tt_init(void) {
    memset(default_entries, 0, sizeof(default_entries));
}

void tt_clear(void) {
    memset(default_entries, 0, sizeof(default_entries));
}

TTTable* tt_default_table(void) {
    return &default_table;
}

TTEntry* tt_probe(uint64_t hash) {
    return tt_table_probe(&default_table, hash);
}

void tt_store(uint64_t hash, int depth, int score, TTFlag flag, Move best_move, bool has_move) {
    tt_table_store(&default_table, hash, depth, score, flag, best_move, has_move);
}

bool tt_table_alloc(TTTable* t, size_t pow2_entries) {
    if (!t || pow2_entries == 0 || (pow2_entries & (pow2_entries - 1)) != 0)
        return false;

    t->entries = calloc(pow2_entries, sizeof(TTEntry));
    if (!t->entries) {
        t->size = 0;
        return false;
    }
    t->size = pow2_entries;
    return true;
}

void tt_table_free(TTTable* t) {
    if (!t)
        return;
    free(t->entries);
    t->entries = NULL;
    t->size = 0;
}

void tt_table_clear(TTTable* t) {
    if (!t || !t->entries || t->size == 0)
        return;
    memset(t->entries, 0, t->size * sizeof(TTEntry));
}

TTEntry* tt_table_probe(TTTable* t, uint64_t hash) {
    if (!t || !t->entries || t->size == 0)
        return NULL;
    TTEntry* e = &t->entries[hash & (t->size - 1)];
    if (e->hash == hash && e->depth > 0)   // depth > 0 excludes zeroed/never-written slots
        return e;
    return NULL;
}

void tt_table_store(TTTable* t, uint64_t hash, int depth, int score, TTFlag flag, Move best_move, bool has_move) {
    if (!t || !t->entries || t->size == 0)
        return;
    TTEntry* e = &t->entries[hash & (t->size - 1)];

    // simplest replacement policy for now: always overwrite.
    e->hash = hash;
    e->depth = depth;
    e->score = score;
    e->flag = flag;
    e->best_move = best_move;
    e->has_move = has_move;
}
