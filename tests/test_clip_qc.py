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


class BatchQcTests(unittest.TestCase):
    def make_clip(self, path):
        ClipQcIntegrationTests().make_clip(path)

    def test_batch_qc_multi_scene_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            clips = tmp_path / "clips"
            out = tmp_path / "qc"
            clips.mkdir()
            self.make_clip(clips / "SCENE_S01.mp4")
            self.make_clip(clips / "custom-name.mp4")
            beats = tmp_path / "beats.json"
            beats.write_text(json.dumps([
                {"scene": "SCENE_S01", "cue_s": 1.0},
                {"scene": "SCENE_S02", "cue_s": 3.0, "clip": "custom-name.mp4"},
            ]), encoding="utf-8")

            exit_code = clip_qc.batch_qc(
                str(beats), str(clips), str(out), write_json=True
            )

            self.assertEqual(exit_code, 1)
            summary = json.loads(
                (out / "episode_qc_summary.json").read_text(encoding="utf-8")
            )
            self.assertEqual(summary["total_scenes"], 2)
            self.assertEqual(summary["passed"], 1)
            self.assertEqual(summary["needs_check"], 1)
            self.assertEqual(summary["missing_or_unmatched"], 0)
            self.assertTrue((out / "episode_qc_summary.md").exists())
            self.assertTrue((out / "SCENE_S01_qc.json").exists())
            self.assertTrue((out / "custom-name_qc.json").exists())

    def test_batch_qc_missing_clip_is_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            clips = tmp_path / "clips"
            out = tmp_path / "qc"
            clips.mkdir()
            beats = tmp_path / "beats.json"
            beats.write_text(json.dumps([
                {"scene": "SCENE_S01", "cue_s": 1.0},
            ]), encoding="utf-8")

            exit_code = clip_qc.batch_qc(str(beats), str(clips), str(out))

            self.assertEqual(exit_code, 2)
            summary = json.loads(
                (out / "episode_qc_summary.json").read_text(encoding="utf-8")
            )
            self.assertEqual(summary["missing_or_unmatched"], 1)
            self.assertIn("no clip matched scene SCENE_S01", summary["errors"][0])
