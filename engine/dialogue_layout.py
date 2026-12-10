"""Web-only dialogue layout patches for the pinned CPyMO source."""
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent


def patch_dialogue(engine, sdl, replace):
    shutil.copyfile(HERE / 'dialogue_layout.h', engine / 'roost_dialogue_layout.h')
    say_header = engine / 'cpymo_say.h'
    replace(say_header, '#define INCLUDE_CPYMO_SAY', '#define INCLUDE_CPYMO_SAY\n#include "roost_dialogue_layout.h"')
    replace(say_header, 'cpymo_backend_image msgbox, namebox, msg_cursor;',
            'cpymo_backend_image msgbox, namebox, msg_cursor;\n    roost_ink cursor_ink;')

    # Probe only the wait-cursor upload, after the backend has attached any legacy mask.
    image = sdl / 'cpymo_backend_image.c'
    replace(image, 'extern SDL_Renderer * renderer;', '''#include "../../cpymo/roost_dialogue_layout.h"

static roost_ink *cursor_probe;
void roost_probe_cursor(roost_ink *ink) { cursor_probe = ink; }

extern SDL_Renderer * renderer;''')
    replace(image, 'SDL_Surface *surface =', '''if (cursor_probe && fmt == cpymo_backend_image_format_rgba)
        *cursor_probe = roost_measure_ink((const unsigned char *)px + 3, w, h, 4, 0);

    SDL_Surface *surface =''')
    say = engine / 'cpymo_say.c'
    replace(say, 'static void cpymo_say_lazy_init(', '''extern void roost_probe_cursor(roost_ink *);
extern roost_ink roost_text_ink(cpymo_backend_text);
static void cpymo_say_lazy_init(''')
    replace(say, 'out->lazy_init = true;', '''out->lazy_init = true;
        out->cursor_ink = (roost_ink){0};
        roost_probe_cursor(&out->cursor_ink);''')
    replace(say, 'if (err != CPYMO_ERR_SUCC) out->msg_cursor = NULL;', '''roost_probe_cursor(NULL);
        if (err != CPYMO_ERR_SUCC) out->msg_cursor = NULL;''')

    text = sdl / 'cpymo_backend_text.c'
    replace(text, 'extern stbtt_fontinfo font;', '''#include "../../cpymo/roost_dialogue_layout.h"
extern stbtt_fontinfo font;''')
    replace(text, '    int hd_density;', '    int hd_density;\n    roost_ink ink;')
    replace(text, '    void *screen2 = malloc', '''    t->ink = roost_measure_ink(screen, t->width, t->height, 1, 16);
    t->ink.top -= t->baseline;
    t->ink.bottom -= t->baseline;

    void *screen2 = malloc''')
    replace(text, 'float cpymo_backend_text_width(', '''roost_ink roost_text_ink(cpymo_backend_text text)
{
    return ((const cpymo_backend_text_internal *)text)->ink;
}

float cpymo_backend_text_width(''')
    replace(say, 'name_x, namebox_y + cpymo_gameconfig_font_size(&e->gameconfig) / 10.0f * 9.0f,',
            'name_x, name_baseline,')
    replace(say, '\t\t\tcpymo_backend_text_draw(', '''            float name_baseline = namebox_y + fontsize * .9f;
            if (e->gameconfig.namealign == 0) {
                float cx = namebox_x, cy = namebox_y;
                if (roost_ink_center(roost_text_ink(e->say.name), namebox_w, namebox_h, &cx, &cy)) {
                    name_x = cx;
                    name_baseline = cy;
                }
            }
            cpymo_backend_text_draw(''')

    textbox = engine / 'cpymo_textbox.c'
    replace(textbox, 'void cpymo_textbox_draw(', '''extern roost_ink roost_text_ink(cpymo_backend_text);

static bool roost_cursor_clear(const cpymo_textbox *tb, roost_ink cursor)
{
    for (size_t i = 0; i <= tb->active_line; i++) {
        const cpymo_textbox_line *line = &tb->lines[i];
        for (size_t j = 0; j < line->pool_slice_size; j++) {
            const size_t n = line->begin_pool_index + j;
            if (!tb->chars_pool[n]) continue;
            roost_ink glyph = roost_text_ink(tb->chars_pool[n]);
            if (!roost_ink_visible(glyph)) continue;
            // The original 1px right/down shadow plus a rounding allowance.
            glyph.left += tb->chars_x_pool[n] - 1;
            glyph.right += tb->chars_x_pool[n] + 2;
            glyph.top += line->y - 1;
            glyph.bottom += line->y + 2;
            if (roost_ink_overlaps(cursor, glyph)) return false;
        }
    }
    return true;
}

static void roost_place_cursor(const cpymo_engine *e, const cpymo_textbox *tb,
    float reserve_x, float w, float h, float *x, float *y)
{
    const float screen_w = e->gameconfig.imagesize_w;
    const float screen_h = e->gameconfig.imagesize_h;
    const float sx = w / e->say.msg_cursor_w, sy = h / e->say.msg_cursor_h;
    roost_ink ink = e->say.cursor_ink;
    if (!roost_ink_visible(ink)) return;
    ink.left *= sx; ink.right *= sx;
    ink.top *= sy; ink.bottom *= sy;

    // E: between the original row anchor and the low placement, then slightly
    // nearer the corner. If needed, move diagonally without losing equal insets.
    const float bottom = fminf(tb->y + tb->h, screen_h);
    const float low = bottom - h - tb->char_size * .18f;
    const float start = fmaxf(tb->y - ink.top, (*y + low) * .5f + tb->char_size / 6.f);
    for (float py = start; py + ink.bottom <= bottom; py += .5f) {
        const float px = roost_cursor_equal_x(py, ink, screen_w, screen_h);
        if (px + ink.left < reserve_x) continue;
        const roost_ink visible = {px + ink.left, py + ink.top, px + ink.right, py + ink.bottom};
        if (!roost_cursor_clear(tb, visible)) continue;
        *x = px; *y = py;
        return;
    }
    // Geometry or legacy graphics may not leave an equal-inset position.
    // Retain CPyMO's original reserved last-line placement in that case.
}

void cpymo_textbox_draw(''')
    replace(textbox, '        cpymo_backend_image_draw(\n            x + x1, y + y1,', '''        float cursor_x = x + x1, cursor_y = y + y1;
        if (drawtype == cpymo_backend_image_draw_type_text_say && tb == &e->say.textbox)
            roost_place_cursor(e, tb, x, draw_w, draw_h, &cursor_x, &cursor_y);
        cpymo_backend_image_draw(
            cursor_x, cursor_y,''')
