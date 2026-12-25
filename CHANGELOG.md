# Changelog

All notable changes to this project will be documented here.

## Unreleased

### Added

- Optional structured JSON output for Clip QC reports with `--json`.
- Automated tests for narration splitting and clip QC.
- GitHub Actions test workflow for Python 3.10, 3.11 and 3.12.
- Bug report, feature request and pull request templates.
- Roadmap and security policy.
- `--version` support for both command-line tools.

### Changed

- Invalid timing options and missing clips now fail with clear nonzero exit codes.

## 0.1.0 - 2026-12-25

### Added

- Narration Beat Splitter with JSON, Markdown and SRT output.
- Clip QC Checker with cue coverage, motion, freeze/black detection and contact sheets.
- Sample narration script, contributing guide and MIT license.
