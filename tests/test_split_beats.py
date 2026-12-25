import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "split_beats", ROOT / "tools" / "split_beats.py"
)
split_beats = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(split_beats)


class SplitBeatsTests(unittest.TestCase):
    def test_sentences_are_not_merged(self):
        beats = split_beats.split_script(
            "Pehla chhota sentence. Dusra sentence bhi chhota hai.",
            wps=2.9,
            max_cue=9.0,
            keep_short=False,
        )
        self.assertEqual(
            beats,
            ["Pehla chhota sentence.", "Dusra sentence bhi chhota hai."],
        )

    def test_long_sentence_splits_at_clauses(self):
        text = (
            "Subah ke waqt bazaar khul gaya, dukaanon par log aane lage, "
            "aur galiyon mein dheere dheere bheed badhne lagi."
        )
        beats = split_beats.split_script(text, wps=2.0, max_cue=4.0, keep_short=False)
        self.assertGreater(len(beats), 1)
        self.assertTrue(all(split_beats.est_cue(beat, 2.0) <= 4.0 for beat in beats))

    def test_hindi_sentence_boundaries(self):
        beats = split_beats.split_script(
            "सुबह हुई। बाजार खुला॥ लोग आए!", 2.9, 9.0, False
        )
        self.assertEqual(beats, ["सुबह हुई।", "बाजार खुला॥", "लोग आए!"])

    def test_decimal_points_stay_inside_numbers(self):
        beats = split_beats.split_script(
            "The cue lasts 3.85 seconds. Speed is 2.9 words per second.",
            2.9, 9.0, False,
        )
        self.assertEqual(beats, [
            "The cue lasts 3.85 seconds.", "Speed is 2.9 words per second."
        ])

    def test_paragraph_boundaries_do_not_add_punctuation(self):
        beats = split_beats.split_script(
            "Pehla scene\r\n  \r\nDusra scene.\n\nTeesra scene",
            2.9, 9.0, False,
        )
        self.assertEqual(beats, ["Pehla scene", "Dusra scene.", "Teesra scene"])

    def test_single_newline_is_not_a_sentence_boundary(self):
        beats = split_beats.split_script("Aaj subah\nbazaar khula.", 2.9, 9.0, False)
        self.assertEqual(beats, ["Aaj subah bazaar khula."])

    def test_srt_time_format(self):
        self.assertEqual(split_beats.srt_time(65.432), "00:01:05,432")

    def test_cli_writes_json_markdown_and_srt(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            script = tmp_path / "script.txt"
            out = tmp_path / "out"
            script.write_text(
                "Pehla scene yahan hai. Dusra scene uske baad aata hai.",
                encoding="utf-8",
            )
            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools" / "split_beats.py"),
                    str(script),
                    "--out",
                    str(out),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            scenes = json.loads((out / "beats.json").read_text(encoding="utf-8"))
            self.assertEqual(len(scenes), 2)
            self.assertEqual(scenes[0]["scene"], "SCENE_S01")
            self.assertTrue((out / "beats.md").exists())
            self.assertIn("-->", (out / "subtitles.srt").read_text(encoding="utf-8"))

    def test_cli_rejects_invalid_wps(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "script.txt"
            script.write_text("Ek sentence.", encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools" / "split_beats.py"),
                    str(script),
                    "--wps",
                    "0",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("--wps must be greater than 0", result.stderr)


if __name__ == "__main__":
    unittest.main()


class ExampleScriptTests(unittest.TestCase):
    def test_multilingual_examples_have_four_beats(self):
        examples = Path(__file__).resolve().parents[1] / "examples"
        cases = [
            ("hindi_devanagari.txt", 2.9),
            ("roman_hindi.txt", 2.9),
            ("english.txt", 2.6),
        ]
        for filename, wps in cases:
            with self.subTest(filename=filename):
                text = (examples / filename).read_text(encoding="utf-8")
                beats = split_beats.split_script(text, wps, 9.0, False)
                self.assertEqual(len(beats), 4)
