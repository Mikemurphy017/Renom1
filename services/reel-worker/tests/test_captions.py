"""Caption engine (Renom house standard). Run: python -m unittest discover services/reel-worker/tests
Needs Pillow only (no video, no API key)."""
import os
import sys
import unittest
from types import SimpleNamespace

HERE = os.path.dirname(__file__)
MG = os.path.abspath(os.path.join(HERE, "..", "..", "..", "vendor", "motion-graphics", "scripts"))
sys.path.insert(0, MG)

try:
    import mg_text  # noqa: E402
    from mg_core import tokens_for, glow_text, font, tw  # noqa: E402
    import mg_components as mc  # noqa: E402
    import mograph  # noqa: E402
    from PIL import Image  # noqa: E402
    HAVE = True
except Exception:  # noqa: BLE001 - the worker image has Pillow; a bare checkout may not
    HAVE = False


def W(text, start, end):
    return {"word": text, "start": start, "end": end}


def sentence(txt, t0=0.0, step=0.3):
    out, t = [], t0
    for w in txt.split():
        out.append(W(w, t, t + step - 0.04)); t += step
    return out


@unittest.skipUnless(HAVE, "Pillow not installed")
class Normalize(unittest.TestCase):
    def test_joins_fixes_and_cleans(self):
        ws = mg_text.normalize_words([W("Your", 0, .2), W("401", .2, .5), W("(k)", .5, .7), W("um,", .7, .9), W("the", .9, 1.0),
                                      W("the", 1.0, 1.1), W("roth", 1.1, 1.3), W("ira,", 1.3, 1.6), W("right?", 1.6, 1.9), W("U.S.", 2.0, 2.3)])
        self.assertEqual([w["text"] for w in ws], ["Your", "401(k)", "the", "Roth", "IRA", "right?", "U.S."])
        self.assertEqual(ws[1]["_p"], ",")          # the filler's comma stays for phrasing
        self.assertEqual(ws[4]["_p"], ",")
        self.assertEqual(ws[6]["_p"], "")           # an abbreviation is not a sentence end

    def test_shown_text_drops_commas_and_final_period(self):
        ws = mg_text.normalize_words(sentence("Plan early, save often."))
        self.assertEqual([w["text"] for w in ws], ["Plan", "early", "save", "often"])
        self.assertEqual([w["_p"] for w in ws], ["", ",", "", "."])


@unittest.skipUnless(HAVE, "Pillow not installed")
class Phrasing(unittest.TestCase):
    def chunk(self, words, **kw):
        ws = mg_text.normalize_words(words)
        return mg_text.chunk(ws, lambda p: len(" ".join(w["text"] for w in p)) <= 40, **kw)

    def test_never_ends_on_a_function_word_or_splits_money(self):
        txt = ("So your real prospect is the attorney who already knows their trusts their heirs and their worries "
               "and the plan moved $1.5 million into the trust for their kids over the next ten years")
        for ph in self.chunk(sentence(txt)):
            self.assertLessEqual(len(ph), 5)
            if ph is not None and ph[-1]["text"] != "years":
                self.assertNotIn(mg_text.bare(ph[-1]["text"]), mg_text.FUNCTION, [w["text"] for w in ph])
        flat = [" ".join(w["text"] for w in ph) for ph in self.chunk(sentence(txt))]
        self.assertTrue(any("$1.5 million" in p for p in flat), flat)

    def test_breaks_at_sentences_and_long_pauses(self):
        words = sentence("Markets fell today.") + sentence("Stay the course", 1.0) + sentence("and rebalance", 3.0)
        flat = [" ".join(w["text"] for w in ph) for ph in self.chunk(words)]
        self.assertEqual(flat, ["Markets fell today", "Stay the course", "and rebalance"])

    def test_two_lines_are_balanced(self):
        texts = "the estate attorney who already knows".split()
        k = mg_text.two_lines(texts, [len(t) * 10 for t in texts], 10, 220)
        self.assertEqual(texts[k - 1], "attorney")   # "the estate attorney / who already knows", not a widow


def ctx(vertical=True, canvas=None):
    c = SimpleNamespace(tk=tokens_for("executive_minimalist", {}), u=1.0, vertical=vertical, canvas=canvas,
                        W=1080 if vertical else 1920, H=1920 if vertical else 1080, issues=[], segments=[], words_out=[])
    c.issue = lambda sev, msg, scene=None: c.issues.append((sev, msg))
    c.safe_box = lambda: (c.W * .06, c.H * .09, c.W * .87, c.H * .80)
    c.face_box_out = lambda a, b: None
    c.seg_at = lambda t: None
    return c


@unittest.skipUnless(HAVE, "Pillow not installed")
class HouseCaptions(unittest.TestCase):
    words = sentence("Most families never ask the one question that matters. What happens to the plan when you are gone?")

    def test_house_look(self):
        cap = mc.Captions(ctx(), self.words, {})
        self.assertEqual((cap.style, cap.stroke), ("highlight", 0))         # no hard outline
        self.assertEqual(cap.shadow_at(0.5), 1.0)                          # soft shadow under white text
        self.assertFalse(any(w["text"].isupper() and len(w["text"]) > 2 for w in cap.words))   # sentence case
        for i, ph in enumerate(cap.phrases[:-1]):                          # long enough to read, no blank flicker
            nxt = cap.phrases[i + 1][0]["start"]
            self.assertGreaterEqual(ph[0]["_end"], min(nxt, ph[0]["start"] + 0.8) - 1e-6)
            self.assertLessEqual(ph[0]["_nl"], 2)

    def test_retired_and_misplaced_styles_fall_back(self):
        self.assertEqual(mc.Captions(ctx(), self.words, {"style": "reveal"}).style, "highlight")
        self.assertEqual(mc.Captions(ctx(), self.words, {"style": "stack"}).style, "highlight")   # no board to sit on
        self.assertEqual(mc.Captions(ctx(), self.words, {"style": "plain"}).shadow_at(0.5), 1.0)

    def test_long_word_shrinks_instead_of_overflowing(self):
        cap = mc.Captions(ctx(), [W("Intergenerationalwealthtransferplanning", 0, 1.0)], {})
        ph = cap.phrases[0]
        self.assertLess(ph[0]["_k"], 1.0)
        self.assertLessEqual(ph[0]["_w"], cap.maxw + 1)

    def test_glow_is_the_colour_asked_for(self):
        img = Image.new("RGBA", (400, 200), (0, 0, 0, 0))
        glow_text(img, (200, 60), "Hi", font("InterDisplay-Bold.otf", 80), (0, 0, 0, 0), glow=(255, 255, 255, 255), glow_px=10, glow_a=1.0, align="center")
        halo = [p for p in img.getdata() if p[3] > 8]   # the text itself is transparent here: every pixel is glow
        self.assertTrue(halo)
        self.assertGreater(min(p[0] for p in halo), 200)   # straight-alpha blur used to turn a white glow grey


@unittest.skipUnless(HAVE, "Pillow not installed")
class Placement(unittest.TestCase):
    def test_moves_for_whole_phrases_and_holds(self):
        c = ctx(); c.words_out = sentence("Plan early and save often because the market will test you. " * 4)
        cap = mc.Captions(c, c.words_out, {}); cap.idx = "captions"
        g = SimpleNamespace(kind="callout", start=3.05, dur=0.5, idx="cta")
        g.box = lambda: (100, cap.y + 10, 980, cap.y + 120)
        els = [cap, g]
        mograph.keep_captions_clear(c, els)
        moved = [e for e in els if e is not cap and getattr(e, "kind", "") == "captions"]
        self.assertEqual(len(moved), 1)
        (a, b), = moved[0].only
        self.assertGreaterEqual(b - a, 2.0 - 1e-6)                           # holds its spot
        starts = {round(p[0]["start"] - 0.05, 3) for p in cap.phrases}
        self.assertIn(round(a, 3), starts)                                  # starts on a phrase boundary
        self.assertIn((a, b), cap.hide)
        m = moved[0]; gb = g.box()
        self.assertTrue(m.y + m.h <= gb[1] or m.y >= gb[3])                 # clear of the graphic
        self.assertFalse(c.issues)

    def test_no_room_is_a_warning(self):
        c = ctx(); c.words_out = sentence("Plan early and save often. " * 3)
        cap = mc.Captions(c, c.words_out, {}); cap.idx = "captions"
        g = SimpleNamespace(kind="callout", start=0.0, dur=3.0, idx="wall", box=lambda: (0, 0, 1080, 1920))
        mograph.keep_captions_clear(c, [cap, g])
        self.assertTrue(c.issues and c.issues[0][0] == "warn")


if __name__ == "__main__":
    unittest.main()
