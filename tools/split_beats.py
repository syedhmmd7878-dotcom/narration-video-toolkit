#!/usr/bin/env python3
"""Narration Beat Splitter — narration script to scene beats.

Splits a script into scene-sized narration beats with estimated cue
durations for video-generation and editing workflows.

Splitting rules:
  1. Split at sentence boundaries (. ? ! … । ॥), preserving decimal numbers.
     Blank lines also end a beat without adding punctuation. Sentences are never merged,
     preserving intentionally short narration cues.
  2. If a sentence exceeds --max-cue, split it at clause boundaries
     (, ; —). Very short clause fragments (<1.2s) merge with the next
     fragment within the same sentence.
  3. Use --keep-short to disable that clause-fragment merging.

Timing is an estimate based on words per second; recorded narration
provides the final timing. The default is 2.9 wps.

Usage:
  python3 split_beats.py script.txt [--wps 2.9] [--max-cue 9.0]
      [--start-scene 1] [--prefix SCENE] [--keep-short] [--out DIR]
"""
import argparse
import json
import math
import os
import re
import sys

__version__ = "0.2.0"

SENTENCE_RE = re.compile(r"(?:(?<=\d)\.(?=\d)|[^.?!…।॥])+[.?!…।॥]*", re.S)
CLAUSE_RE = re.compile(r"[^,;—]+[,;—]*", re.S)


def words(text):
    return len([w for w in re.split(r"\s+", text.strip()) if w])


def est_cue(text, wps):
    return round(words(text) / wps, 2)


def split_long_sentence(sentence, wps, max_cue, keep_short):
    """Ek lambe sentence ko clause par todo, chhote tukde merge karo (usi sentence mein)."""
    clauses = [c.strip() for c in CLAUSE_RE.findall(sentence) if c.strip()]
    if len(clauses) <= 1:
        return [sentence]  # todne ki jagah nahi; lamba hi rahega, warning milegi
    beats, buf = [], ""
    for clause in clauses:
        cand = (buf + " " + clause).strip() if buf else clause
        if est_cue(cand, wps) <= max_cue:
            buf = cand
        else:
            if buf:
                beats.append(buf)
            buf = clause
    if buf:
        beats.append(buf)
    if not keep_short and len(beats) > 1:
        merged, i = [], 0
        while i < len(beats):
            if est_cue(beats[i], wps) < 1.2 and i + 1 < len(beats):
                merged.append((beats[i] + " " + beats[i + 1]).strip())
                i += 2
            else:
                merged.append(beats[i])
                i += 1
        beats = merged
    return beats


def split_script(text, wps, max_cue, keep_short):
    # Preserve punctuation: blank lines are boundaries, not synthetic periods.
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = re.split(r"\n[ \t]*\n", text)
    sentences = []
    for paragraph in paragraphs:
        paragraph = re.sub(r"\s+", " ", paragraph).strip()
        sentences.extend(s.strip() for s in SENTENCE_RE.findall(paragraph) if s.strip())
    beats = []
    for s in sentences:
        if est_cue(s, wps) > max_cue:
            beats.extend(split_long_sentence(s, wps, max_cue, keep_short))
        else:
            beats.append(s)
    return beats


def srt_time(sec):
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def main():
    ap = argparse.ArgumentParser(description="Narration Beat Splitter")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    ap.add_argument("script", help="narration text file")
    ap.add_argument("--wps", type=float, default=2.9,
                    help="words per second (default 2.9)")
    ap.add_argument("--max-cue", type=float, default=9.0,
                    help="maximum estimated cue seconds per beat (default 9.0)")
    ap.add_argument("--start-scene", type=int, default=1)
    ap.add_argument("--prefix", default="SCENE")
    ap.add_argument("--keep-short", action="store_true",
                    help="do not merge short clause fragments")
    ap.add_argument("--out", default="beats_out")
    args = ap.parse_args()
    if args.wps <= 0:
        ap.error("--wps must be greater than 0")
    if args.max_cue <= 0:
        ap.error("--max-cue must be greater than 0")
    if args.start_scene < 1:
        ap.error("--start-scene must be at least 1")
    if not os.path.exists(args.script):
        sys.exit(f"Script file not found: {args.script}")
    text = open(args.script, encoding="utf-8").read()
    beats = split_script(text, args.wps, args.max_cue, args.keep_short)
    if not beats:
        sys.exit("The script is empty; no beats were created.")

    os.makedirs(args.out, exist_ok=True)
    scenes, t = [], 0.0
    for i, beat in enumerate(beats):
        n = args.start_scene + i
        cue = est_cue(beat, args.wps)
        scenes.append({
            "scene": f"{args.prefix}_S{n:02d}",
            "title": "",
            "image": f"{args.prefix}-S{n:02d}.png",
            "narration": beat,
            "cue_s": cue,
            "clip_s": math.ceil(cue + 0.5),
            "action": "",
            "camera": "",
            "status": "Pending",
            "_start_s": round(t, 2),
            "_end_s": round(t + cue, 2),
        })
        t += cue

    json_path = os.path.join(args.out, "beats.json")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump([{k: v for k, v in s.items() if not k.startswith("_")}
                   for s in scenes], fh, ensure_ascii=False, indent=1)

    md = []
    md.append(f"# Narration Beats — {args.prefix} (estimated timing)")
    md.append("")
    md.append(f"WPS: {args.wps} "
              f"Timing is estimated; use recorded narration for final cues.")
    md.append(f"Total beats: {len(scenes)}, total estimated narration: {t:.2f}s")
    md.append("")
    md.append("| Scene | Image | Cue (est) | Clip | Narration |")
    md.append("|---|---|---|---|---|")
    for s in scenes:
        warn = " ⚠ longer than max-cue; consider splitting" if s["cue_s"] > args.max_cue else ""
        md.append(f"| {s['scene']} | {s['image']} | {s['cue_s']:.2f}s{warn} | {s['clip_s']}s | {s['narration']} |")
    md_path = os.path.join(args.out, "beats.md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(md) + "\n")

    srt_path = os.path.join(args.out, "subtitles.srt")
    with open(srt_path, "w", encoding="utf-8") as fh:
        for i, s in enumerate(scenes, 1):
            fh.write(f"{i}\n{srt_time(s['_start_s'])} --> {srt_time(s['_end_s'])}\n{s['narration']}\n\n")

    print(f"{len(scenes)} beats created, total estimated {t:.2f}s @ {args.wps} wps")
    for s in scenes:
        print(f"{s['scene']}  cue {s['cue_s']:.2f}s  clip {s['clip_s']}s  {s['image']}  \"{s['narration']}\"")
    print(f"wrote: {json_path}, {md_path}, {srt_path}")


if __name__ == "__main__":
    main()
