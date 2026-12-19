"""Core logic: reading Claude's output, word normalisation, spaced review, adaptive difficulty, audio wiring.
Run from the repo root: python3 -m unittest discover -s tests"""
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import core  # noqa: E402

TODAY = dt.date.today()


def days_ago(n):
    return (TODAY - dt.timedelta(days=n)).isoformat()


class CoreTest(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        patches = {"DATA": tmp, "LESSONS": tmp / "lessons", "DB_PATH": tmp / "test.db", "AUDIO": tmp / "audio",
                   "CONFIG_PATH": tmp / "config.json"}
        for name, value in patches.items():
            p = mock.patch.object(core, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.con = core.db()

    def add_word(self, term, times_reused=0, last_reused=None, known=0):
        self.con.execute("INSERT INTO words(term, norm, meaning, times_reused, last_reused, known) VALUES(?,?,?,?,?,?)",
                         (term, core.norm(term), "m", times_reused, last_reused, known))

    def test_extract_json_tolerates_fences_and_prose(self):
        self.assertEqual(core.extract_json('Here you go:\n```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(core.extract_json('Sure! {"lines": []}'), {"lines": []})

    def test_norm(self):
        self.assertEqual(core.norm("  ¿Bárbaro?! "), "bárbaro")
        self.assertEqual(core.norm("Vienen  con gimnasio."), "vienen con gimnasio")

    def test_explain_is_given_the_lessons_own_translation(self):
        text = "Sacate las zapatillas, que me vas a mojar las láminas."
        core.lesson_path("2026-01-01").write_text(json.dumps({
            "scene": "s", "lines": [{"speaker": "Juli", "text": text, "neutral": "n", "en": "get my prints wet"}],
            "glossary": [{"term": "láminas", "meaning": "presentation sheets"}, {"term": "bondi", "meaning": "bus"}]}))
        with mock.patch.object(core, "ask_claude", return_value={"meaning": "m"}) as ask:
            core.explain("láminas", text, "2026-01-01")
            core.explain("láminas", text, "2026-01-01")   # cached
            core.explain("otra", "not in any lesson")      # still works without a lesson
        self.assertEqual(ask.call_count, 2)
        prompt = ask.call_args_list[0].args[0]
        self.assertIn("get my prints wet", prompt)
        self.assertIn("presentation sheets", prompt)
        self.assertNotIn("bondi", prompt)

    def test_invented_words_are_not_reviewed_again(self):
        self.add_word("vienen con gimnasio")
        self.add_word("bondi")
        core.retire_invented(self.con, {"corrections": [{"not_real": "Vienen con gimnasio", "fix": "x"}, {"not_real": ""}]})
        self.assertEqual([r["term"] for r in core.review_candidates(self.con)], ["bondi"])

    def test_translate_words(self):
        lesson = {"lines": [{"text": "¿Avisaste?"}, {"text": "Sí."}], "glossary": []}
        with mock.patch.object(core, "ask_claude", return_value={"0": {"Avisaste": ["you warned", "avisar"]}}):
            self.assertEqual(core.translate_words(lesson), [{"avisaste": {"meaning": "you warned", "base_form": "avisar"}}, {}])
        with mock.patch.object(core, "ask_claude", side_effect=RuntimeError("offline")):
            self.assertEqual(core.translate_words(lesson), [])

    def test_lesson_check_corrects_problems(self):
        lesson = {"lines": [{"text": "malo"}], "glossary": [{"term": "x"}]}
        fixed = {"lines": [{"text": "bueno"}], "glossary": [{"term": "x"}]}
        problems = [{"text": "malo", "problem": "invented", "fix": "bueno"}]
        with mock.patch.object(core, "ask_claude", side_effect=[{"problems": problems}, fixed]) as ask:
            out = core.check_lesson(lesson)
        self.assertEqual(ask.call_args_list[0].kwargs["tools"], "WebSearch")
        self.assertEqual(out, {**fixed, "checked": True, "corrections": problems})

    def test_lesson_check_without_problems_or_on_failure_keeps_the_lesson(self):
        lesson = {"lines": [{"text": "a"}], "glossary": [{"term": "x"}]}
        with mock.patch.object(core, "ask_claude", return_value={"problems": []}):
            self.assertEqual(core.check_lesson(lesson), {**lesson, "checked": True, "corrections": []})
        with mock.patch.object(core, "ask_claude", side_effect=RuntimeError("offline")):
            self.assertEqual(core.check_lesson(lesson), {**lesson, "checked": False})

    def test_review_spacing(self):
        # gaps after 0,1,2,3… reuses: 1, 2, 4, 7, 14, 30 days
        self.add_word("nuevo")                                    # never reused: due
        self.add_word("ayer", times_reused=1, last_reused=days_ago(1))   # gap 2: not due
        self.add_word("hace3", times_reused=1, last_reused=days_ago(3))  # gap 2: due
        self.add_word("sabida", known=1)                          # learned: never reviewed
        self.assertEqual(sorted(r["term"] for r in core.review_candidates(self.con)), ["hace3", "nuevo"])

    def test_history_is_recorded_and_not_repeated(self):
        lesson = {"title": "t", "lines": [{"speaker": "Maelo", "text": "Wepa"}], "glossary": [{"term": "Wepa"}],
                  "historia": {"title": "La Ley de la Mordaza", "when_where": "Puerto Rico, 1948"},
                  "sociologia": {"title": "La coalición populista", "author": "Torcuato Di Tella"}}
        with mock.patch.object(core, "ask_claude", return_value=lesson), \
                mock.patch.object(core, "check_lesson", side_effect=lambda l: l), \
                mock.patch.object(core, "translate_words", return_value=[]), mock.patch.object(core, "make_audio"):
            core.generate("2026-01-01")
        prompt = core.build_lesson_prompt(core.db())
        self.assertIn("La Ley de la Mordaza · Puerto Rico, 1948", prompt)
        self.assertIn("La coalición populista · Torcuato Di Tella", prompt)

    def test_unknown_rate(self):
        self.assertIsNone(core.unknown_rate(self.con))
        self.con.execute("INSERT INTO lessons(date, word_count, created_at, opened_at) VALUES('2026-01-01', 100, 'x', 'x')")
        for w in ("a", "b", "c", "d", "e"):
            self.con.execute("INSERT INTO marks VALUES('2026-01-01', ?)", (w,))
        self.assertAlmostEqual(core.unknown_rate(self.con), 0.05)

    def test_unopened_lesson_is_offered_instead_of_a_new_one(self):
        self.assertEqual(core.current_lesson_id(), core.today())  # nothing yet: write today's
        old = days_ago(3)
        core.lesson_path(old).write_text("{}")
        self.con.execute("INSERT INTO lessons(date, created_at) VALUES(?, ?)", (old, old + "T07:00:00"))
        self.con.commit()
        self.assertEqual(core.current_lesson_id(), old)  # never opened: offer it again, don't write another
        self.con.execute("UPDATE lessons SET opened_at=? WHERE date=?", (old + "T09:00:00", old))
        self.con.commit()
        self.assertEqual(core.current_lesson_id(), core.today())  # opened: time for a new one
        self.con.execute("UPDATE lessons SET opened_at=NULL WHERE date=?", (old,))
        self.con.commit()
        core.lesson_path(core.today()).write_text("{}")
        self.assertEqual(core.current_lesson_id(), core.today())  # today's already written: offer it

    def test_next_lesson_id(self):
        core.LESSONS.mkdir(exist_ok=True)
        self.assertEqual(core.next_lesson_id(), core.today())
        core.lesson_path(core.today()).write_text("{}")
        self.assertEqual(core.next_lesson_id(), core.today() + "-2")

    def test_config_override(self):
        core.CONFIG_PATH.write_text(json.dumps({"voice": "none", "morning_hour": 9}))
        cfg = core.config()
        self.assertEqual((cfg["voice"], cfg["morning_hour"], cfg["quiet_hour"]), ("none", 9, 22))

    def test_audio_only_with_kokoro(self):
        core.CONFIG_PATH.write_text(json.dumps({"voice": "mac"}))
        with mock.patch.object(core.subprocess, "run") as run:
            core.make_audio({"lines": [{"speaker": "Juli", "text": "Hola"}]}, "2026-01-01")
        run.assert_not_called()
        self.assertEqual(core.audio_lines("2026-01-01", 2), [False, False])

    def add_lessons(self, n, marked=1, start=0, step=1, done=True, feel=None, quiz="2/2", corrections=None):
        """n opened lessons of 100 words, every `step` days from `start` days ago, oldest first."""
        first = self.con.execute("SELECT COUNT(*) FROM lessons").fetchone()[0]
        for i in range(n):
            d = f"lesson-{first + i}"
            self.con.execute("INSERT INTO lessons(date, word_count, created_at, opened_at, completed_at, quiz_score, feel) "
                             "VALUES(?, 100, ?, 'x', ?, ?, ?)",
                             (d, days_ago(start - i * step) + f"T08:{i % 60:02d}:00", "x" if done else None, quiz, feel))
            for k in range(marked):
                self.con.execute("INSERT INTO marks VALUES(?, ?)", (d, f"w{k}"))
            if corrections is not None:
                self.con.execute("INSERT INTO writing(date, feedback) VALUES(?, ?)",
                                 (d, json.dumps({"notes": [{"why": "x"}] * corrections})))

    def at_level(self, idx):
        core.set_state(self.con, "level", str(idx))
        return idx

    # --- first 3 weeks: find the right level quickly, but only from the learner's own ratings
    def test_calibration_few_marked_words_alone_never_moves_up(self):
        lv = core.current_level(self.con)
        self.assertEqual(core.LEVELS[lv][0], core.config()["start_level"])
        self.add_lessons(8, marked=0, start=8)
        self.assertEqual(core.update_level(self.con), lv)

    def test_calibration_two_too_easy_moves_up_once(self):
        lv = self.at_level(1)
        self.add_lessons(1, start=3, feel="ok")
        self.add_lessons(2, start=2, feel="easy")
        self.assertEqual(core.update_level(self.con), 2)
        self.assertEqual(core.update_level(self.con), 2)   # needs new ratings at the new level

    def test_calibration_too_hard_steps_down_at_once(self):
        self.at_level(2)
        self.add_lessons(1, start=1, feel="hard")
        self.assertEqual(core.update_level(self.con), 1)

    # --- after that: months per step, and every signal has to agree
    def test_moves_up_after_months_of_good_work(self):
        self.at_level(0)
        self.add_lessons(32, start=100, step=3)             # ~3 months, 1% marked, quizzes right
        self.assertEqual(core.update_level(self.con), 1)

    def test_not_before_the_levels_minimum_time(self):
        self.at_level(0)
        self.add_lessons(10, start=200)                     # app in use for a long time...
        core.set_state(self.con, "level_since", days_ago(50) + "T00:00:00")
        self.add_lessons(40, start=49)                      # ...but only 50 days at this level
        self.assertEqual(core.update_level(self.con), 0)

    def test_not_with_weak_quizzes_a_too_hard_rating_or_many_corrections(self):
        for kwargs in ({"quiz": "1/2"}, {"corrections": 3}):
            self.setUp(); self.at_level(0)
            self.add_lessons(32, start=100, step=3, **kwargs)
            self.assertEqual(core.update_level(self.con), 0, kwargs)
        self.setUp(); self.at_level(0)
        self.add_lessons(31, start=100, step=3)
        self.add_lessons(1, start=0, feel="hard")
        self.assertEqual(core.update_level(self.con), 0)

    def test_skimmed_lessons_dont_count(self):
        self.at_level(0)
        self.add_lessons(32, marked=0, start=100, step=3, done=False)
        self.assertEqual(core.update_level(self.con), 0)

    def test_two_too_hard_steps_down(self):
        self.at_level(2)
        self.add_lessons(20, start=100, step=3)
        self.add_lessons(2, start=1, feel="hard")
        self.assertEqual(core.update_level(self.con), 1)

    def test_tts_text(self):
        self.assertEqual(core.tts_text({"speaker": "Juli", "text": "¡Dale!"}), "¡Dale!")


if __name__ == "__main__":
    unittest.main()
