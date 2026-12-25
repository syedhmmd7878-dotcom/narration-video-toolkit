# Narration examples

These small original scripts are safe to copy, modify and redistribute with
this project. They demonstrate the same four-beat structure in Hindi
(Devanagari), Roman Hindi and English.

| Example | Suggested starting rate | Expected beats |
|---|---:|---:|
| `hindi_devanagari.txt` | 2.9 words per second | 4 |
| `roman_hindi.txt` | 2.9 words per second | 4 |
| `english.txt` | 2.6 words per second | 4 |

The rates are starting assumptions, not universal narration speeds. Measure
the recorded voice and adjust `--wps` for the speaker, language and delivery.

```bash
python3 tools/split_beats.py examples/hindi_devanagari.txt --wps 2.9 --out beats_hindi
python3 tools/split_beats.py examples/roman_hindi.txt --wps 2.9 --out beats_roman_hindi
python3 tools/split_beats.py examples/english.txt --wps 2.6 --out beats_english
```

Each command writes `beats.json`, `beats.md` and `subtitles.srt`. Sentence
boundaries are preserved, so each example produces four scene beats. The
estimated cue for a beat is its word count divided by the selected
words-per-second rate.
