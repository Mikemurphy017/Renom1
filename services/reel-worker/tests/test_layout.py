"""Graphics must never be hidden by the advisor's head. Needs numpy, opencv and pillow (skipped without them)."""
import os
import sys
import unittest

try:
    import numpy as np
    import cv2  # noqa: F401
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "vendor", "reel-effects", "scripts"))
    import fx
except Exception:  # pragma: no cover - the worker image always has these
    fx = None


@unittest.skipIf(fx is None, "video libraries not installed")
class HeadClear(unittest.TestCase):
    def frame(self):
        """A tightly framed talking head: the head almost touches the top of a 1080x1920 frame."""
        W, H = 1080, 1920
        c = fx.Ctx(); c.W, c.H, c.t, c.fps, c.lt = W, H, 1.0, 30, 0.0
        c.img = np.zeros((H, W, 3), np.float32); c.m = np.zeros((H, W), np.float32)
        cv2.ellipse(c.m, (540, 480), (230, 330), 0, 0, 360, 1.0, -1)          # head
        cv2.rectangle(c.m, (120, 860), (960, H), 1.0, -1)                      # shoulders and body
        c.fx, c.fy, c.fw = 540.0, 480.0, 420.0
        c.act, c.cardbot, c.cur, c.rec, c.seen, c.caps_y = set(), None, None, None, {}, 1056.0
        return c

    def run_fx(self, d):
        c = self.frame(); e = fx.Fx(d, 30); e.med = (c.fx, c.fy, c.fw); e.top = 150.0
        fx.plan_layout(c, e)
        return c, e

    def test_card_moves_clear_of_the_head(self):
        c, e = self.run_fx({"fx": "info-card", "start": 0, "end": 3, "label": "Tip", "title": "The attorney already knows",
                            "points": "Their trusts|Their heirs"})
        self.assertTrue(e.layout, "the card would have been hidden behind the head")
        mv = e.layout["mv"]; x0, y0, x1, y1 = e.layout["box"]
        (nx0, ny0), (nx1, ny1) = mv.pt(x0, y0), mv.pt(x1, y1)
        head = c.m.copy(); head[int(c.fy + c.fw * 0.9):] = 0
        covered = head[max(0, int(ny0)):int(ny1), max(0, int(nx0)):int(nx1)].mean()
        self.assertLess(covered, 0.03)
        self.assertGreater(mv.s, 0.4)

    def test_every_word_and_panel_effect_lands_clear(self):
        for d in ({"fx": "pop-word", "text": "TAXES"}, {"fx": "duo-words", "text": "Fastest way|ultra-wealthy"},
                  {"fx": "huge-strike", "text": "ESTATE"}, {"fx": "crayon-write", "text": "FIRM"}, {"fx": "backdrop-word", "text": "SECOND"},
                  {"fx": "slider-panel", "title": "The math", "text": "Years::10|Clients::25", "max": 30},
                  {"fx": "question-bar", "text": "Who do I reach first?"}):
            c, e = self.run_fx(dict(d, start=0, end=3))
            self.assertTrue(e.layout, d["fx"])
            mv = e.layout["mv"]; x0, y0, x1, y1 = e.layout["box"]
            (nx0, ny0), (nx1, ny1) = mv.pt(x0, y0), mv.pt(x1, y1)
            head = c.m.copy(); head[int(c.fy + c.fw * 0.9):] = 0
            self.assertLess(head[max(0, int(ny0)):int(ny1), max(0, int(nx0)):int(nx1)].mean(), 0.03, d["fx"])


if __name__ == "__main__":
    unittest.main()
