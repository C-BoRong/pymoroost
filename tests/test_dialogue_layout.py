"""Test the renderer-independent portions of the Web dialogue layout."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

CC = shutil.which('cc')
ENGINE = Path(__file__).resolve().parents[1] / 'engine'


@unittest.skipUnless(CC, 'C compiler unavailable')
class DialogueLayout(unittest.TestCase):
    def test_ink_center_and_cursor_geometry(self):
        source = r'''
#include <assert.h>
#include "dialogue_layout.h"
int main(void)
{
    // The texture's transparent margins must not affect its visible anchor.
    unsigned char rgba[8 * 7 * 4] = {0};
    rgba[(2 * 8 + 1) * 4 + 3] = 255;
    rgba[(4 * 8 + 6) * 4 + 3] = 255;
    roost_ink cursor = roost_measure_ink(rgba + 3, 8, 7, 4, 0);
    assert(cursor.left == 1 && cursor.top == 2);
    assert(cursor.right == 7 && cursor.bottom == 5);
    float y = 224, x = roost_cursor_equal_x(y, cursor, 320, 240);
    assert(320 - x - cursor.right == 240 - y - cursor.bottom);
    assert(roost_cursor_equal_x(y + 2, cursor, 320, 240) == x + 2);

    unsigned char alpha[] = {0, 0, 0, 0, 1, 255, 255, 0, 0, 255, 255, 0};
    roost_ink glyph = roost_measure_ink(alpha, 4, 3, 1, 16);
    assert(glyph.left == 1 && glyph.top == 1 && glyph.right == 3 && glyph.bottom == 3);
    x = 10; y = 20;
    assert(roost_ink_center(glyph, 10, 8, &x, &y));
    assert(x == 13 && y == 22);
    assert(!roost_ink_center(glyph, 2, 8, &x, &y));
    assert(!roost_ink_center((roost_ink){0}, 10, 8, &x, &y));
    assert(!roost_ink_overlaps(cursor, (roost_ink){7, 2, 8, 4}));
    assert(roost_ink_overlaps(cursor, (roost_ink){6, 2, 8, 4}));
}
'''
        with tempfile.TemporaryDirectory() as directory:
            test = Path(directory) / 'layout'
            subprocess.run([CC, '-std=c99', '-Wall', '-Wextra', '-Werror', '-x', 'c',
                            '-', '-I', str(ENGINE), '-o', str(test)],
                           input=source, text=True, check=True)
            subprocess.run([str(test)], check=True)
