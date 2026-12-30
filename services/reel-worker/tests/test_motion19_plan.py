"""Post-trim transcript examples for the Motion 19 overlay planner."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from motion19 import MAX_CUES, caption_words, plan  # noqa: E402


def captions(line, start=0.0, interval=0.4):
    return [{"w": w, "s": round(start + i * interval, 2), "e": round(start + (i + 1) * interval, 2)}
            for i, w in enumerate(line.split())]


class Motion19Plan(unittest.TestCase):
    def test_hook_uses_the_spoken_channel_and_line_timings_without_rendering_a_brand(self):
        for medium, title in (("LinkedIn messages", "DMs"), ("Cold emails", "emails")):
            words = captions(f"{medium} fail in the opening sentence or the final line.", 2.5)
            [cue] = plan(words, 10)
            self.assertEqual((cue["kind"], cue["label"], cue["text"]), ("hook", "OUTREACH", f"Why {title}\nget ignored."))
            self.assertEqual(cue["marks"], [w["s"] for w in words if w["w"] in ("opening", "final")])
        self.assertEqual(plan(captions("Emails never fail in the first line or the last line."), 9), [])

    def test_invitation_bubbles_quote_only_the_questions(self):
        a, b = "Could we chat for 20 minutes?", "Are you free for coffee?"
        words = captions(a, 5) + captions(b, 8) + captions("That looks like a sales pitch from a stranger.", 13)
        messages, inbox = plan(words, 22)
        self.assertEqual((messages["kind"], messages["text"], messages["marks"]), ("messages", a + "\n" + b, [5, 8]))
        self.assertEqual((inbox["kind"], inbox["text"]), ("inbox", "Sales pitch\nUnknown sender"))
        for unsafe in ("Could we chat about a 20% return?", "Are you free on Instagram?", "Can I call 5551234?"):
            self.assertEqual(plan(captions(a) + captions(unsafe, 3), 10), [])

    def test_checklist_reveals_are_anchored_to_each_complete_item(self):
        intro = captions("A reply needs three ingredients.", 1)
        words = intro + captions("A pain they feel, an idea they have not considered, and a low-pressure ask.", 3.5)
        [cue] = plan(words, 12)
        self.assertEqual(cue["kind"], "checklist")
        self.assertEqual(cue["text"], "A pain they feel\nA new idea\nA low-pressure ask")
        self.assertEqual(cue["marks"], [3.5, 5.1, 7.9])
        self.assertEqual(plan(intro + captions("One item, and a second.", 3.5), 12), [])
        alternate = captions("A response has two parts. Clarity and brevity.")
        [other] = plan(alternate, 9)
        self.assertEqual((other["label"], other["text"]), ("What gets\na response?", "Clarity\nBrevity"))

    def test_calendar_contrast_and_close_need_actual_evidence(self):
        words = (captions("Avoid asking for their calendar.", 2)
                 + captions("Spark their curiosity.", 4.5)
                 + captions("Focus on their needs.", 6.7))
        cues = plan(words, 12)
        self.assertEqual([(c["kind"], c["text"]) for c in cues], [
            ("calendar", "Their\ncalendar"), ("curiosity", "Their\ncuriosity"),
            ("door", "Make it about\ntheir needs."),
        ])
        self.assertTrue(all(a["end"] <= b["start"] for a, b in zip(cues, cues[1:])))
        self.assertTrue(all(c["end"] - c["start"] >= 1.4 for c in cues))
        self.assertLess(len(plan(words, 12, light=True)), len(cues))
        self.assertEqual(plan(captions("Use their calendar. Never focus on their needs."), 12), [])

    def test_checklists_work_outside_outreach_without_filling_missing_rows(self):
        words = captions("Here are three steps. Set goals, plan ahead, and check progress.")
        [cue] = plan(words, 12)
        self.assertEqual((cue["label"], cue["text"]), ("Three\nsteps", "Set goals\nPlan ahead\nCheck progress"))
        self.assertEqual(cue["marks"], [words[i]["s"] for i in (4, 6, 9)])
        self.assertEqual(plan(captions("Here are three steps. Plan ahead and check progress."), 12), [])

    def test_split_whisper_amount_and_rapid_steps(self):
        words = captions("Your monthly budget is $2 ,500.")
        merged = caption_words(words)
        self.assertEqual(merged[-1], {"w": "$2,500.", "s": 1.6, "e": 2.4})
        self.assertEqual(words[-2]["w"], "$2")
        self.assertEqual(plan(merged, 6)[0]["text"], "$2,500")
        self.assertEqual(caption_words(captions("Fee is 2 .75%."))[-1]["w"], "2.75%.")
        steps = captions("First, track your spending.") + captions("Second, build a reserve.", 1.8)
        self.assertEqual([c["label"] for c in plan(steps, 8)], ["First", "Second"])

    def test_advisor_reel(self):
        words = (captions("Your monthly budget is about $2,500.", 0.3)
                 + captions("First, track your spending.", 6)
                 + captions("Second, build a reserve.", 11)
                 + captions("Let's talk about Roth conversions.", 16))
        cues = plan(words, 20)
        self.assertEqual([(c["kind"], c["label"], c["text"], c["start"]) for c in cues], [
            ("metric", "Your monthly budget", "about $2,500", 2.3),
            ("step", "First", "track your spending", 6),
            ("step", "Second", "build a reserve", 11),
            ("topic", "", "Roth conversions", 17.2),
        ])
        self.assertEqual(cues, plan(words, 20))

    def test_preserve_exact_sign_basis_units_and_qualifiers(self):
        for measure in ("−2.75%", "negative 0.5 percent", "0 basis points", "about +$8,000",
                        "roughly three months of expenses", "twenty-five basis points",
                        "at least 6 months of expenses", "$1.2 million", "up to 5% of gross pay",
                        "less than $20 per month", "£1,234.56 annually"):
            with self.subTest(measure):
                [cue] = plan(captions(f"The change is {measure}."), 10)
                self.assertEqual((cue["kind"], cue["label"], cue["text"]), ("metric", "The change", measure))

    def test_no_partial_range_unlabeled_number_or_invented_comparison(self):
        for line in ("The fee is 1% to 2%.", "We had 7% in 2024.", "Balance: 32,000.", "$2,000.",
                     "Call 212-555-0101.", "A form 1099.", "We saw 529 people.", "That is 4%.",
                     "Fees are between two and five percent.", "A total of one hundred five percent.",
                     "The extra cost is $50 per month unless you opt out.",
                     "The fee is $5 per month for households meeting additional conditions."):
            with self.subTest(line):
                self.assertEqual(plan(captions(line), 15), [])

    def test_no_claims_brands_personal_details_or_hypothetical_figures(self):
        for line in ("Guaranteed 8% returns.", "Your portfolio could grow 9%.", "Imagine you save $500.",
                     "The fee isn't $90.", "Is the fee $90?", "Risk-free retirement income.",
                     "First, open Instagram.", "Join @advisors for retirement advice.",
                     "First, check the views.", "Your social security number is private."):
            with self.subTest(line):
                self.assertEqual(plan(captions(line), 12), [])

    def test_source_topics_and_confirmed_keywords_only(self):
        words = captions("Check your 401(k) for Matching Contributions.")
        [cue] = plan(words, 10)
        self.assertEqual((cue["kind"], cue["text"]), ("topic", "401(k)"))
        [preferred] = plan(words, 10, keywords=["growth", "matching contributions", ".*"])
        self.assertEqual(preferred["text"], "Matching Contributions")
        self.assertEqual(preferred["start"], 1.6)
        self.assertEqual(plan(captions("One unmatched word."), 8, keywords=["match", "IRA", ".*"]), [])
        self.assertEqual(plan(captions("This isn't safe."), 8, keywords=["safe"]), [])

    def test_spoken_steps_and_silent_gaps(self):
        words = (captions("Step one: review your budget, step two: check your coverage.", interval=0.6)
                 + captions("Finally, update your beneficiaries.", 9))
        self.assertEqual([(c["label"], c["text"]) for c in plan(words, 14)], [
            ("Step one", "review your budget"), ("step two", "check your coverage"),
            ("Finally", "update your beneficiaries"),
        ])
        self.assertEqual(plan(captions("First class travel."), 6), [])
        [step] = plan(captions("Step 1: save $500 per month."), 6)
        self.assertEqual((step["label"], step["text"]), ("Step 1", "save $500 per month"))

    def test_make_room_for_first_step_without_truncating_the_previous_figure(self):
        words = (captions("Your monthly budget is about $2,500.", interval=0.43)
                 + captions("First, track your spending.", 4.8)
                 + captions("Second, build a reserve.", 8.2))
        metric, first, second = plan(words, 12)
        self.assertLessEqual(2.15 - metric["start"], 0.45)
        self.assertAlmostEqual(metric["end"], 4.65)
        self.assertEqual((first["start"], second["start"]), (4.8, 8.2))
        for cue in (metric, first, second):
            count = len((cue["label"] + " " + cue["text"]).split())
            self.assertGreaterEqual(cue["end"] - cue["start"] + 1e-6, 1.25 + count / 3.3)

    def test_bounded_nonoverlapping_and_lighter_edits(self):
        words = [w for i in range(80) for w in captions(f"Expenses are ${100 + i}.", i * 4)]
        full, light = plan(words, 320), plan(words, 320, light=True)
        self.assertEqual(len(full), MAX_CUES)
        self.assertLess(len(light), len(full))
        self.assertGreater(light[1]["start"], full[1]["start"])
        for a, b in zip(full, full[1:]):
            self.assertLess(a["end"], b["start"])
        repeated = captions("Income tax.") + captions("Income tax.", 8)
        self.assertEqual(len(plan(repeated, 12)), 1)

    def test_silence_invalid_time_or_too_little_room(self):
        self.assertEqual(plan([], 30), [])
        self.assertEqual(plan(captions("Medicare.", 9.8), 10), [])
        for bad in ({}, {"s": -1, "e": 0}, {"s": 4, "e": 3}, {"s": float("nan"), "e": 4}):
            self.assertEqual(plan(captions("A fee is") + [dict(bad, w="not")] + captions("$5.", 2), 10), [])


if __name__ == "__main__":
    unittest.main()
