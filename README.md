# Narration Video Toolkit

[![Tests](https://github.com/syedhmmd7878-dotcom/narration-video-toolkit/actions/workflows/tests.yml/badge.svg)](https://github.com/syedhmmd7878-dotcom/narration-video-toolkit/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)

Small, dependency-light Python tools for narration-led video production.
They help creators turn a script into scene-sized narration beats and check
generated clips before editing.

## Quick start

```bash
git clone https://github.com/syedhmmd7878-dotcom/narration-video-toolkit.git
cd narration-video-toolkit
python3 -m pip install -r requirements.txt
python3 tools/split_beats.py examples/sample_script.txt --out beats_out
```

Clip QC also requires FFmpeg and ffprobe on your `PATH`.

## Tools

### Narration Beat Splitter

Splits a narration script into scene beats and estimates each cue duration
from a configurable words-per-second rate. It writes:

- `beats.json` for production tools and prompt workflows
- `beats.md` as a readable scene table
- `subtitles.srt` with estimated subtitle timing

```bash
python3 tools/split_beats.py examples/sample_script.txt --out beats_out
```

Original Hindi (Devanagari), Roman Hindi and English examples, with suggested
words-per-second starting rates, are in [`examples/`](examples/README.md).

Useful options:

```bash
python3 tools/split_beats.py script.txt --wps 2.9 --max-cue 9 --prefix SCENE
```

Timing is an estimate. Recorded narration remains the source of truth for
final cue durations.

### Clip QC Checker

Checks generated video clips for:

- duration and narration-cue coverage, including a 0.5-second handle
- resolution, aspect ratio, frame rate and codec
- visible motion between sampled frames
- freeze and black segments
- audio-stream presence and volume
- a labelled contact sheet for human review

```bash
python3 tools/clip_qc.py clip.mp4 --cue 3.85 --out qc_out
```

Add `--json` to also write a structured `<clip>_qc.json` report for
automation and episode-level summaries:

```bash
python3 tools/clip_qc.py clip.mp4 --cue 3.85 --json --out qc_out
```

Multiple clips can be checked in one run:

```bash
python3 tools/clip_qc.py scene-01.mp4 scene-02.mp4 --out qc_out
```

For a full episode, batch-check the `beats.json` produced by the splitter.
Name clips after their scenes (for example `SCENE_S01.mp4`) or add an
explicit `"clip"` field to each scene in the JSON:

```bash
python3 tools/clip_qc.py --beats beats_out/beats.json --clips-dir clips --json --out qc_out
```

Batch mode writes one report and contact sheet per clip plus
`episode_qc_summary.md` and `episode_qc_summary.json`. It exits with `0`
when every scene passes, `1` when a clip needs review, and `2` when a scene
is missing or cannot be matched to a clip.

The checker does not claim to judge character identity, clothing continuity,
historical accuracy or narration-visual match. Those decisions still require
reviewing the contact sheet and playing the clip at natural speed.

## Requirements

- Python 3.10 or newer
- FFmpeg and ffprobe for Clip QC
- Pillow for motion measurement and labelled contact sheets

Install the Python dependency with:

```bash
python3 -m pip install -r requirements.txt
```

## Why this exists

AI-generated narration videos often fail in predictable ways: a clip is
shorter than its narration cue, movement is nearly static, a freeze slips
into the edit, or a scene does not show what the narration describes. This
toolkit separates measurable technical checks from human creative judgement,
so defects are caught before assembly without pretending automation can make
every quality decision.

## Development

Run the test suite with:

```bash
python3 -m unittest discover -s tests -v
```

See [ROADMAP.md](ROADMAP.md) for planned work and
[CHANGELOG.md](CHANGELOG.md) for release notes.

## Contributing

Bug reports, sample scripts, additional language examples and focused pull
requests are welcome. Please include the command you ran and the relevant
output when reporting a problem.

## License

MIT. See `LICENSE`.
