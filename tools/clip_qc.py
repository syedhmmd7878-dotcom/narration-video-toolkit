#!/usr/bin/env python3
"""Clip QC Checker — technical QC and contact sheets for generated video clips.

The tool reports measured duration, resolution, frame rate, motion,
freeze/black segments and audio presence. A human still reviews the
contact sheet for identity, clothing and narration-visual consistency.

Usage:
  python3 qc_clip.py CLIP.mp4 [CLIP2.mp4 ...] [--cue 3.85] [--reference img.png] [--out DIR]
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys

__version__ = "0.2.0"


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def probe(path):
    r = run(["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_format", "-show_streams", path])
    if r.returncode != 0:
        raise SystemExit(f"ffprobe failed for {path} par:\n{r.stderr}")
    return json.loads(r.stdout)


def fps_of(stream):
    rate = stream.get("avg_frame_rate") or stream.get("r_frame_rate") or "0/1"
    try:
        num, den = rate.split("/")
        return round(int(num) / int(den), 3) if int(den) else 0.0
    except Exception:
        return 0.0


def extract_frame(path, t, out_png, width=480):
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", path,
         "-frames:v", "1", "-vf", f"scale={width}:-2", out_png])
    return os.path.exists(out_png)


def frame_motion(frame_paths):
    """Sampled frames ke beech mean absolute difference (0-255 scale).
    PIL ho to usse, warna ffmpeg signalstats se fallback."""
    try:
        from PIL import Image
        import itertools
        imgs = []
        for p in frame_paths:
            im = Image.open(p).convert("L").resize((160, 90))
            imgs.append(list(im.getdata()))
        diffs = []
        for a, b in zip(imgs, imgs[1:]):
            diffs.append(sum(abs(x - y) for x, y in zip(a, b)) / len(a))
        return diffs, "PIL frame comparison"
    except Exception:
        return None, "Pillow unavailable; motion was not measured"


def detect_segments(path, filt, label):
    """ffmpeg freezedetect/blackdetect se segments nikalo."""
    r = run(["ffmpeg", "-v", "info", "-i", path, "-vf", filt,
             "-an", "-f", "null", "-"])
    segs = []
    starts = re.findall(rf"{label}_start: ([\d.]+)", r.stderr)
    ends = re.findall(rf"{label}_end: ([\d.]+)", r.stderr)
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else "end"
        segs.append((float(s), e))
    return segs


def audio_mean_volume(path):
    r = run(["ffmpeg", "-v", "info", "-i", path, "-vn",
             "-af", "volumedetect", "-f", "null", "-"])
    m = re.search(r"mean_volume: ([-\d.]+) dB", r.stderr)
    mx = re.search(r"max_volume: ([-\d.]+) dB", r.stderr)
    return (float(m.group(1)) if m else None,
            float(mx.group(1)) if mx else None)


def contact_sheet(frame_paths, labels, out_jpg):
    """PIL se labelled grid; PIL na ho to ffmpeg tile fallback."""
    try:
        from PIL import Image, ImageDraw
        imgs = [Image.open(p).convert("RGB") for p in frame_paths]
        w, h = imgs[0].size
        label_h = 28
        sheet = Image.new("RGB", (w * len(imgs), h + label_h), (20, 18, 16))
        d = ImageDraw.Draw(sheet)
        for i, (im, lab) in enumerate(zip(imgs, labels)):
            sheet.paste(im, (i * w, 0))
            d.text((i * w + 10, h + 6), lab, fill=(245, 239, 230))
        sheet.save(out_jpg, quality=88)
        return "PIL labelled grid"
    except Exception as e:
        return f"contact sheet failed: {e}"


def qc_one(path, cue, reference, out_dir, write_json=False):
    os.makedirs(out_dir, exist_ok=True)
    name = os.path.splitext(os.path.basename(path))[0]
    info = probe(path)
    streams = info.get("streams", [])
    v = next((s for s in streams if s["codec_type"] == "video"), None)
    a = next((s for s in streams if s["codec_type"] == "audio"), None)
    if not v:
        raise SystemExit(f"{path}: no video stream found")
    dur = float(info["format"].get("duration") or v.get("duration") or 0)
    width, height = int(v["width"]), int(v["height"])
    fps = fps_of(v)
    codec = v.get("codec_name", "?")
    size_mb = os.path.getsize(path) / 1e6

    checks = []   # (status, text) status: PASS / CHECK / INFO
    ar = width / height if height else 0
    if abs(ar - 16 / 9) < 0.02:
        checks.append(("PASS", f"Aspect ratio is 16:9 ({width}x{height})"))
    else:
        checks.append(("CHECK", f"Aspect ratio is not 16:9: {width}x{height} = {ar:.3f}"))
    if height >= 720:
        checks.append(("PASS", f"Resolution {width}x{height} (720p or higher)"))
    else:
        checks.append(("CHECK", f"Low resolution: {width}x{height}"))

    if cue is not None:
        need = cue + 0.5
        if dur >= need:
            checks.append(("PASS", f"Cue coverage: clip {dur:.3f}s >= cue {cue}s + 0.5 handle = {need:.2f}s"))
        elif dur >= cue:
            checks.append(("CHECK", f"Tight cue coverage: clip {dur:.3f}s, cue {cue}s covers the cue but lacks the 0.5s handle "
                                     f"needs {need:.2f}s). Trim carefully; do not stretch it into slow motion."))
        else:
            checks.append(("CHECK", f"Cue coverage FAIL: clip {dur:.3f}s < cue {cue}s. "
                                     f"The clip is too short; regenerate it or add a cutaway instead of stretching it."))

    # Frames + motion
    fracs = [0.02, 0.25, 0.50, 0.75, 0.97]
    frame_paths, labels = [], []
    for i, f in enumerate(fracs):
        t = max(0.0, dur * f)
        fp = os.path.join(out_dir, f"{name}_f{i}.png")
        if extract_frame(path, t, fp):
            frame_paths.append(fp)
            labels.append(f"{t:.2f}s ({int(f*100)}%)")
    diffs, motion_method = frame_motion(frame_paths)
    mean_diff = None
    motion_text = "not measured"
    if diffs:
        mean_diff = sum(diffs) / len(diffs)
        motion_text = (f"mean frame diff {mean_diff:.2f}/255 "
                       f"(pairwise: {', '.join(f'{d:.2f}' for d in diffs)}) [{motion_method}]")
        if mean_diff < 0.8:
            checks.append(("CHECK", f"Very low motion ({motion_text}) — it may look like a still image; inspect the contact sheet"))
        elif mean_diff < 2.0:
            checks.append(("CHECK", f"Low motion ({motion_text}) — confirm from the contact sheet that the intended action is visible"))
        else:
            checks.append(("PASS", f"Motion detected ({motion_text})"))
    checks.append(("INFO", "This tool cannot conclusively distinguish slow motion from natural speed. "
                            "Judge speed from playback using the motion measurement above."))

    freeze = detect_segments(path, "freezedetect=n=0.003:d=1.0", "freeze")
    if freeze:
        checks.append(("CHECK", "Freeze segments (1s or longer): " +
                       ", ".join(f"{s:.2f}s->{e}" for s, e in freeze)))
    else:
        checks.append(("PASS", "No freeze segment of 1s or longer"))
    black = detect_segments(path, "blackdetect=d=0.5:pix_th=0.10", "black")
    if black:
        checks.append(("CHECK", "Black segments: " +
                       ", ".join(f"{s:.2f}s->{e}" for s, e in black)))
    else:
        checks.append(("PASS", "No black segment detected"))

    audio = {"present": False, "codec": None, "mean_volume_db": None, "max_volume_db": None}
    if a:
        mean_v, max_v = audio_mean_volume(path)
        audio = {
            "present": True,
            "codec": a.get("codec_name"),
            "mean_volume_db": mean_v,
            "max_volume_db": max_v,
        }
        checks.append(("INFO", f"Audio stream present ({a.get('codec_name')}, mean {mean_v} dB, max {max_v} dB). "
                                f"Recorded for review; whether to keep or mute it is an editing decision."))
    else:
        checks.append(("PASS", "No audio stream (silent clip)"))

    sheet_path = os.path.join(out_dir, f"{name}_contact.jpg")
    sheet_method = contact_sheet(frame_paths, labels, sheet_path) if frame_paths else "no frames extracted"

    verdict = "CHECK" if any(s == "CHECK" for s, _ in checks) else "PASS"
    reasons = [t for s, t in checks if s == "CHECK"]

    lines = []
    lines.append(f"# QC Report — {os.path.basename(path)}")
    lines.append("")
    lines.append(f"**Verdict: {verdict}**" + ("" if verdict == "PASS" else " — " + "; ".join(reasons)))
    lines.append("")
    lines.append("## Measured")
    lines.append(f"- Duration: {dur:.3f}s")
    lines.append(f"- Resolution: {width}x{height}, fps: {fps}, codec: {codec}, size: {size_mb:.2f} MB")
    if cue is not None:
        lines.append(f"- Narration cue: {cue}s, required clip duration >= {cue + 0.5:.2f}s (cue + 0.5s handle)")
    lines.append(f"- Motion: {motion_text}")
    lines.append(f"- Contact sheet: {sheet_path} ({sheet_method})")
    if reference:
        lines.append(f"- Reference image for comparison: {reference}")
    lines.append("")
    lines.append("## Checks")
    for s, t in checks:
        lines.append(f"- [{s}] {t}")
    lines.append("")
    lines.append("## Honest limits")
    lines.append("- This script does not judge face, clothing or setting consistency, or narration-visual match. "
                 "Review the contact sheet manually.")
    lines.append("- Confirm slow motion versus natural speed during playback; the tool only measures motion.")
    lines.append("- Check the contact sheet visually for watermarks, text and anachronistic objects.")
    report = "\n".join(lines) + "\n"
    report_path = os.path.join(out_dir, f"{name}_qc.md")
    with open(report_path, "w", encoding="utf-8") as fh:
        fh.write(report)

    json_path = None
    if write_json:
        json_path = os.path.join(out_dir, f"{name}_qc.json")
        payload = {
            "schema_version": 1,
            "tool": {"name": "clip_qc", "version": __version__},
            "clip": {"path": path, "name": os.path.basename(path)},
            "verdict": verdict,
            "measured": {
                "duration_s": round(dur, 3),
                "width": width,
                "height": height,
                "aspect_ratio": round(ar, 6),
                "fps": fps,
                "codec": codec,
                "size_mb": round(size_mb, 6),
            },
            "cue": None if cue is None else {
                "cue_s": cue,
                "required_clip_s": round(cue + 0.5, 3),
                "handle_s": 0.5,
            },
            "motion": {
                "mean_frame_diff": None if mean_diff is None else round(mean_diff, 6),
                "pairwise_frame_diffs": [] if not diffs else [round(d, 6) for d in diffs],
                "method": motion_method,
            },
            "segments": {
                "freeze": [
                    {"start_s": start, "end_s": None if end == "end" else end}
                    for start, end in freeze
                ],
                "black": [
                    {"start_s": start, "end_s": None if end == "end" else end}
                    for start, end in black
                ],
            },
            "audio": audio,
            "reference": reference,
            "contact_sheet": {"path": sheet_path, "method": sheet_method},
            "checks": [
                {"status": status, "message": message}
                for status, message in checks
            ],
        }
        with open(json_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
            fh.write("\n")

    print(f"{os.path.basename(path)}: {verdict} | {dur:.3f}s {width}x{height} {fps}fps {codec} | motion: {motion_text}")
    for s, t in checks:
        if s == "CHECK":
            print(f"  CHECK: {t}")
    print(f"  report: {report_path}")
    if json_path:
        print(f"  json report: {json_path}")
    print(f"  contact sheet: {sheet_path}")
    return verdict


VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}


def _scene_clip_candidates(scene):
    """Return filename stems that can identify a scene's clip."""
    scene = str(scene).strip()
    candidates = {scene, scene.replace("_", "-"), scene.replace("-", "_")}
    match = re.search(r"S(\d+)$", scene, flags=re.IGNORECASE)
    if match:
        number = int(match.group(1))
        candidates.update({f"S{number:02d}", f"S{number}", f"scene-{number:02d}", f"scene_{number:02d}"})
    return {candidate.lower() for candidate in candidates if candidate}


def find_clip_for_scene(scene, clips_dir):
    """Find one clip whose filename stem matches a scene identifier."""
    candidates = _scene_clip_candidates(scene)
    matches = []
    for entry in sorted(os.listdir(clips_dir)):
        path = os.path.join(clips_dir, entry)
        stem, extension = os.path.splitext(entry)
        if os.path.isfile(path) and extension.lower() in VIDEO_EXTENSIONS:
            if stem.lower() in candidates:
                matches.append(path)
    if len(matches) > 1:
        raise ValueError(
            f"scene {scene} matches multiple clips: {', '.join(matches)}; "
            "rename the clips or add an explicit 'clip' field in beats.json"
        )
    return matches[0] if matches else None


def load_beats(path):
    """Load and validate a beats.json file produced by split_beats.py."""
    with open(path, encoding="utf-8") as fh:
        beats = json.load(fh)
    if not isinstance(beats, list) or not beats:
        raise ValueError("beats file must contain a non-empty JSON list")
    seen = set()
    for index, beat in enumerate(beats, 1):
        if not isinstance(beat, dict):
            raise ValueError(f"beat {index} is not a JSON object")
        scene = beat.get("scene")
        if not scene or not isinstance(scene, str):
            raise ValueError(f"beat {index} is missing a string 'scene' field")
        if scene in seen:
            raise ValueError(f"duplicate scene in beats file: {scene}")
        seen.add(scene)
        cue = beat.get("cue_s")
        if not isinstance(cue, (int, float)) or isinstance(cue, bool) or cue < 0:
            raise ValueError(f"scene {scene} has an invalid 'cue_s' value: {cue!r}")
    return beats


def batch_qc(beats_path, clips_dir, out_dir, write_json=False):
    """QC every scene in beats.json and write an episode summary.

    Returns 0 when every clip passes, 1 when a checked clip needs review,
    and 2 when input is missing or a scene cannot be matched to a clip.
    """
    os.makedirs(out_dir, exist_ok=True)
    results = []
    errors = []
    try:
        beats = load_beats(beats_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        errors.append(f"Could not load beats file {beats_path}: {exc}")
        beats = []
    if beats and not os.path.isdir(clips_dir):
        errors.append(f"Clips directory not found: {clips_dir}")
        beats = []

    for beat in beats:
        scene = beat["scene"]
        cue = float(beat["cue_s"])
        explicit = beat.get("clip") or beat.get("video") or beat.get("file")
        try:
            if explicit:
                clip = explicit if os.path.isabs(explicit) else os.path.join(clips_dir, explicit)
                if not os.path.isfile(clip):
                    raise ValueError(f"clip not found: {clip}")
            else:
                clip = find_clip_for_scene(scene, clips_dir)
                if clip is None:
                    raise ValueError(
                        f"no clip matched scene {scene} in {clips_dir}; "
                        "name it after the scene or add an explicit 'clip' field"
                    )
        except (OSError, ValueError) as exc:
            message = f"{scene}: {exc}"
            errors.append(message)
            results.append({
                "scene": scene, "cue_s": cue, "clip": explicit,
                "verdict": "MISSING", "error": str(exc),
            })
            print(f"ERROR: {message}", file=sys.stderr)
            continue

        verdict = qc_one(clip, cue, None, out_dir, write_json=write_json)
        stem = os.path.splitext(os.path.basename(clip))[0]
        result = {
            "scene": scene,
            "cue_s": cue,
            "clip": clip,
            "verdict": verdict,
            "report": os.path.join(out_dir, f"{stem}_qc.md"),
            "contact_sheet": os.path.join(out_dir, f"{stem}_contact.jpg"),
        }
        if write_json:
            result["json_report"] = os.path.join(out_dir, f"{stem}_qc.json")
        results.append(result)

    passed = sum(1 for result in results if result["verdict"] == "PASS")
    checked = sum(1 for result in results if result["verdict"] == "CHECK")
    missing = sum(1 for result in results if result["verdict"] == "MISSING")
    summary = {
        "schema_version": 1,
        "tool": {"name": "clip_qc", "version": __version__},
        "beats_file": beats_path,
        "clips_dir": clips_dir,
        "total_scenes": len(results),
        "passed": passed,
        "needs_check": checked,
        "missing_or_unmatched": missing,
        "errors": errors,
        "results": results,
    }
    summary_json = os.path.join(out_dir, "episode_qc_summary.json")
    with open(summary_json, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    lines = [
        "# Episode QC Summary",
        "",
        f"- Scenes: {len(results)}",
        f"- PASS: {passed}",
        f"- CHECK: {checked}",
        f"- Missing/unmatched: {missing}",
        "",
        "| Scene | Cue | Clip | Verdict |",
        "|---|---:|---|---|",
    ]
    for result in results:
        lines.append(
            f"| {result['scene']} | {result['cue_s']:.2f}s | "
            f"{result.get('clip') or '—'} | {result['verdict']} |"
        )
    if errors:
        lines.extend(["", "## Errors", ""])
        lines.extend(f"- {error}" for error in errors)
    summary_md = os.path.join(out_dir, "episode_qc_summary.md")
    with open(summary_md, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

    print(f"Episode QC: {passed} PASS, {checked} CHECK, {missing} missing/unmatched")
    print(f"  summary: {summary_md}")
    print(f"  summary json: {summary_json}")
    if errors or missing:
        return 2
    if checked:
        return 1
    return 0


def main():
    ap = argparse.ArgumentParser(description="Clip QC Checker")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    ap.add_argument("clips", nargs="*", help="video file(s)")
    ap.add_argument("--cue", type=float, default=None, help="narration cue seconds")
    ap.add_argument("--reference", default=None, help="reference image path to note in the report")
    ap.add_argument("--out", default="qc_out", help="output folder")
    ap.add_argument("--json", action="store_true",
                    help="also write a structured <clip>_qc.json report")
    ap.add_argument("--beats", default=None,
                    help="batch-check scenes from a beats.json file")
    ap.add_argument("--clips-dir", default=".",
                    help="folder containing scene clips for --beats (default: current folder)")
    args = ap.parse_args()
    if args.cue is not None and args.cue < 0:
        ap.error("--cue must not be negative")
    if args.beats:
        if args.clips:
            ap.error("do not pass clip files together with --beats")
        if args.cue is not None:
            ap.error("--cue cannot be combined with --beats; cues come from beats.json")
        if args.reference:
            ap.error("--reference cannot be combined with --beats")
        return batch_qc(args.beats, args.clips_dir, args.out, write_json=args.json)
    if not args.clips:
        ap.error("pass at least one clip, or use --beats beats.json")
    missing = [clip for clip in args.clips if not os.path.exists(clip)]
    for clip in missing:
        print(f"NOT FOUND: {clip}", file=sys.stderr)
    if missing:
        return 2
    for clip in args.clips:
        qc_one(clip, args.cue, args.reference, args.out, write_json=args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
