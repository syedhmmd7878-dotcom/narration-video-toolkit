# Contributing

Thanks for helping improve Narration Video Toolkit.

## Reporting bugs

Please include:

- your operating system and Python version
- the exact command you ran
- the relevant error or report output
- a small sample script or clip description when possible

Do not upload private, copyrighted or personally identifying media.

## Pull requests

Keep changes focused. Explain the production problem the change solves and
how you tested it. For timing or QC thresholds, include the measurements or
examples behind the proposed change.

## Development setup

```bash
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests -v
```

Clip QC integration tests also require FFmpeg and ffprobe.
