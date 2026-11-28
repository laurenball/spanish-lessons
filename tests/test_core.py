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

    def test_review_spacing(self):
        # gaps after 0,1,2,3… reuses: 1, 2, 4, 7, 14, 30 days
        self.add_word("nuevo")                                    # never reused: due
        self.add_word("ayer", times_reused=1, last_reused=days_ago(1))   # gap 2: not due
        self.add_word("hace3", times_reused=1, last_reused=days_ago(3))  # gap 2: due
        self.add_word("sabida", known=1)                          # learned: never reviewed
        self.assertEqual(sorted(r["term"] for r in core.review_candidates(self.con)), ["hace3", "nuevo"])

    def test_unknown_rate(self):
        self.assertIsNone(core.unknown_rate(self.con))
        self.con.execute("INSERT INTO lessons(date, word_count, created_at, opened_at) VALUES('2026-01-01', 100, 'x', 'x')")
        for w in ("a", "b", "c", "d", "e"):
            self.con.execute("INSERT INTO marks VALUES('2026-01-01', ?)", (w,))
        self.assertAlmostEqual(core.unknown_rate(self.con), 0.05)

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

    def test_tts_text(self):
        self.assertEqual(core.tts_text({"speaker": "Juli", "text": "¡Dale!"}), "¡Dale!")


if __name__ == "__main__":
    unittest.main()
