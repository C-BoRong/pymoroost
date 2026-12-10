#ifndef ROOST_DIALOGUE_LAYOUT_H
#define ROOST_DIALOGUE_LAYOUT_H

#include <stdbool.h>
#include <stddef.h>
#include <math.h>

typedef struct {
    float left, top, right, bottom;
} roost_ink;

static inline bool roost_ink_visible(roost_ink bounds)
{
    return bounds.left < bounds.right && bounds.top < bounds.bottom;
}

static inline roost_ink roost_measure_ink(const unsigned char *alpha,
    int w, int h, size_t stride, unsigned char cutoff)
{
    roost_ink ink = {(float)w, (float)h, 0, 0};
    for (int y = 0; y < h; y++) {
        for (int x = 0; x < w; x++) {
            if (alpha[((size_t)y * w + x) * stride] <= cutoff) continue;
            if (x < ink.left) ink.left = x;
            if (y < ink.top) ink.top = y;
            if (x + 1 > ink.right) ink.right = x + 1;
            if (y + 1 > ink.bottom) ink.bottom = y + 1;
        }
    }
    return ink;
}

static inline bool roost_ink_center(roost_ink ink, float w, float h, float *x, float *y)
{
    if (!roost_ink_visible(ink) || ink.right - ink.left + 2 > w ||
        ink.bottom - ink.top + 2 > h) return false;
    *x += (w - ink.left - ink.right) * .5f;
    *y += (h - ink.top - ink.bottom) * .5f;
    return true;
}

static inline bool roost_ink_overlaps(roost_ink a, roost_ink b)
{
    return a.left < b.right && a.right > b.left &&
        a.top < b.bottom && a.bottom > b.top;
}

static inline float roost_cursor_equal_x(float y, roost_ink ink, float w, float h)
{
    return w - (h - y - ink.bottom) - ink.right;
}

#endif
