"""Captions and on-screen text must stand out from what's behind them (both editing engines)."""
import os
import sys
import types
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..", "..", "..")
MG = os.environ.get("MOGRAPH_DIR") or os.path.join(ROOT, "vendor", "motion-graphics")
FX = os.path.join(os.environ.get("REEL_EFFECTS_DIR") or os.path.join(ROOT, "vendor", "reel-effects"), "scripts")

try:
    import numpy as np
    from PIL import Image
    sys.path.insert(0, os.path.join(MG, "scripts"))
    import mg_core
    HAVE = True
except ImportError:
    HAVE = False


@unittest.skipUnless(HAVE, "needs numpy and Pillow")
class Contrast(unittest.TestCase):
    def test_fit_contrast_reaches_the_ratio_and_keeps_direction(self):
        white_bg, dark_bg = mg_core.rel_lum("#F4F5F8"), mg_core.rel_lum("#0E1310")
        sage = "#B8D4AC"   # the pale accent that vanished on a white board
        self.assertLess(mg_core.contrast(mg_core.rel_lum(sage), white_bg), 2)
        on_light = mg_core.fit_contrast(sage, white_bg, 4.5)
        self.assertGreaterEqual(mg_core.contrast(mg_core.rel_lum(on_light), white_bg), 4.5)
        self.assertLess(mg_core.rel_lum(on_light), mg_core.rel_lum(sage))
        r, g, b = mg_core.rgba(on_light)[:3]
        self.assertGreater(g, r)   # still green, just darker
        on_dark = mg_core.fit_contrast("#1C3229", dark_bg, 4.5, lighter=True)
        self.assertGreaterEqual(mg_core.contrast(mg_core.rel_lum(on_dark), dark_bg), 4.5)

    def test_halo_backs_the_letters(self):
        img = Image.new("RGBA", (200, 80), (0, 0, 0, 0))
        img.paste((255, 255, 255, 255), (60, 30, 140, 50))
        out = mg_core.add_halo(img, "#000000", 2, 0.7)
        self.assertEqual(out.getpixel((100, 40))[:3], (255, 255, 255))   # the letters are unchanged
        self.assertGreater(out.getpixel((100, 26))[3], 100)               # a dark glow right around them
        self.assertEqual(out.getpixel((2, 2))[3], 0)                       # nothing far away

    def test_backup_engine_sees_a_light_background(self):
        try:
            sys.path.insert(0, FX)
            import fx
        except Exception as e:   # the backup engine needs OpenCV and its models
            self.skipTest(f"backup engine not importable: {type(e).__name__}")
        c = types.SimpleNamespace(W=100, H=100, img=np.full((100, 100, 3), 0.95, np.float32))
        self.assertTrue(fx.light_behind(c, 10, 10, 90, 40))
        c.img[:] = 0.08
        self.assertFalse(fx.light_behind(c, 10, 10, 90, 40))


if __name__ == "__main__":
    unittest.main()
