#include "cpymo_engine.h"
#include "cpymo_movie.h"
#include <stdlib.h>
#include <string.h>
extern void roost_movie(const char *name);

error_t cpymo_movie_play(cpymo_engine *e, cpymo_str video) {
    char *name = cpymo_str_copy_malloc(video);
    if (!name) return CPYMO_ERR_OUT_OF_MEM;
    const char *current = cpymo_audio_get_bgm_name(e);
    char *bgm = current ? strdup(current) : NULL;
    cpymo_audio_bgm_stop(e);
    cpymo_audio_se_stop(e);
    cpymo_audio_vo_stop(e);
    roost_movie(name);
    free(name);
    if (bgm) {
        cpymo_audio_bgm_play(e, cpymo_str_pure(bgm), true);
        free(bgm);
    }
    return CPYMO_ERR_SUCC;
}
