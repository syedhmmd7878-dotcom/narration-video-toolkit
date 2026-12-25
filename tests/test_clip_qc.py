import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("clip_qc", ROOT / "tools" / "clip_qc.py")
clip_qc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(clip_qc)


class ClipQcHelperTests(unittest.TestCase):
    def test_fps_of_valid_rate(self):
        self.assertEqual(clip_qc.fps_of({"avg_frame_rate": "30000/1001"}), 29.97)

    def test_fps_of_invalid_rate(self):
        self.assertEqual(clip_qc.fps_of({"avg_frame_rate": "0/0"}), 0.0)

    def test_missing_clip_returns_nonzero(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "clip_qc.py"), "missing.mp4"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("NOT FOUND", result.stderr)


@unittest.skipUnless(
    shutil.which("ffmpeg") and shutil.which("ffprobe"),
    "ffmpeg and ffprobe are required",
)
class ClipQcIntegrationTests(unittest.TestCase):
    def make_clip(self, path):
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc=size=1280x720:rate=24:duration=2",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(path),
            ],
            check=True,
        )

    def test_qc_report_and_contact_sheet_are_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            clip = tmp_path / "scene.mp4"
            out = tmp_path / "qc"
            self.make_clip(clip)
            verdict = clip_qc.qc_one(str(clip), cue=1.0, reference=None, out_dir=str(out))
            self.assertEqual(verdict, "PASS")
            self.assertTrue((out / "scene_qc.md").exists())
            self.assertTrue((out / "scene_contact.jpg").exists())
            self.assertFalse((out / "scene_qc.json").exists())

    def test_short_clip_is_flagged_for_cue(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            clip = tmp_path / "scene.mp4"
            out = tmp_path / "qc"
            self.make_clip(clip)
            verdict = clip_qc.qc_one(
                str(clip), cue=3.0, reference=None, out_dir=str(out), write_json=True
            )
            self.assertEqual(verdict, "CHECK")
            report = (out / "scene_qc.md").read_text(encoding="utf-8")
            self.assertIn("Cue coverage FAIL", report)
            payload = json.loads((out / "scene_qc.json").read_text(encoding="utf-8"))
            self.assertEqual(payload["schema_version"], 1)
            self.assertEqual(payload["verdict"], "CHECK")
            self.assertEqual(payload["measured"]["width"], 1280)
            self.assertEqual(payload["measured"]["height"], 720)
            self.assertEqual(payload["cue"]["cue_s"], 3.0)
            self.assertEqual(payload["cue"]["required_clip_s"], 3.5)
            self.assertIsNotNone(payload["motion"]["mean_frame_diff"])
            self.assertTrue(
                any(check["status"] == "CHECK" for check in payload["checks"])
            )

    def test_json_report_for_passing_clip(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            clip = tmp_path / "scene.mp4"
            out = tmp_path / "qc"
            self.make_clip(clip)
            verdict = clip_qc.qc_one(
                str(clip), cue=1.0, reference=None, out_dir=str(out), write_json=True
            )
            self.assertEqual(verdict, "PASS")
            payload = json.loads((out / "scene_qc.json").read_text(encoding="utf-8"))
            self.assertEqual(payload["verdict"], "PASS")
            self.assertEqual(payload["clip"]["name"], "scene.mp4")
            self.assertFalse(payload["audio"]["present"])


if __name__ == "__main__":
    unittest.main()
