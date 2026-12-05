#include "uci.h"
#include "tt.h"
#include "eval.h"

#include <stdio.h>
#include <string.h>

static Genome cli_genome;

int main(int argc, char** argv) {
    tt_init();

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--genome") == 0 && i + 1 < argc) {
            const char* path = argv[++i];
            if (!eval_load_genome(&cli_genome, path)) {
                fprintf(stderr, "failed to load genome: %s\n", path);
                return 1;
            }
            eval_set_genome(&cli_genome);
        } else if (strcmp(argv[i], "--blank") == 0) {
            eval_init_blank_genome(&cli_genome, 42, 0, 0);
            eval_set_genome(&cli_genome);
        } else {
            fprintf(stderr, "usage: %s [--genome path | --blank]\n", argv[0]);
            return 1;
        }
    }

    uci_loop();
    return 0;
}
