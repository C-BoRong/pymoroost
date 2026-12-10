/* Web adapter for CPyMO's SDL2 text backend. Like the desktop path, keep
 * logical metrics and rerasterize the font outline at drawable scale.
 * Included by the pinned SDL2 backend via build.py. */
extern SDL_Renderer *renderer;

static void roost_prepare_text(cpymo_backend_text_internal *t, int density)
{
    if (t->hd_density == density || !t->utf8) return;
    t->hd_density = density;
    if (t->hd_img) cpymo_backend_image_free(t->hd_img);
    t->hd_img = NULL;

    SDL_RendererInfo info;
    if (SDL_GetRendererInfo(renderer, &info) != 0) return;
    if (t->width > 4096 / density || t->height > 4096 / density) return;
    int w = t->width * density, h = t->height * density;
    if (w <= 0 || h <= 0 || (size_t)w * h > 2000000 ||
        (info.max_texture_width && w > info.max_texture_width) ||
        (info.max_texture_height && h > info.max_texture_height)) return;

    size_t area = (size_t)w * h;
    unsigned char *mask = calloc(area, 1), *rgba = malloc(area * 4);
    if (!mask || !rgba) goto done;

    cpymo_str text = cpymo_str_pure(t->utf8);
    float x = 0, y = 0, scale = t->scale * density, baseline = t->baseline * density;
    while (text.len > 0) {
        int code = (int)cpymo_str_utf8_try_head_to_utf32(&text);
        if (code == '\n') { x = 0; y += baseline; continue; }

        int x0, y0, x1, y1, advance;
        float shift = x - floorf(x);
        stbtt_GetCodepointBitmapBoxSubpixel(&font, code, scale, scale, shift, 0,
            &x0, &y0, &x1, &y1);
        if (x1 > x0 && y1 > y0) {
            int left = (int)floorf(x) + x0, top = (int)(baseline + y0 + y);
            /* Keep the original logical box. Unusual glyph bearings can fall
             * outside it; fall back rather than overrunning the bitmap. */
            if (left < 0 || top < 0 || x1 - x0 > w - left || y1 - y0 > h - top)
                goto done;
            stbtt_MakeCodepointBitmapSubpixel(&font, mask + (size_t)top * w + left,
                x1 - x0, y1 - y0, w, scale, scale, shift, 0, code);
        }
        stbtt_GetCodepointHMetrics(&font, code, &advance, NULL);
        cpymo_str rest = text;
        int next = (int)cpymo_str_utf8_try_head_to_utf32(&rest);
        x += scale * advance;
        if (next) x += scale * stbtt_GetCodepointKernAdvance(&font, code, next);
    }

    memset(rgba, 255, area * 4);
    cpymo_utils_attach_mask_to_rgba(rgba, mask, w, h);
    if (cpymo_backend_image_load(&t->hd_img, rgba, w, h, cpymo_backend_image_format_rgba) == CPYMO_ERR_SUCC)
        rgba = NULL; /* ownership transferred */
done:
    free(rgba);
    free(mask);
}
