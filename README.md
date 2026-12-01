# OpenMotion

**Turn structured lesson plans into videos, locally.**

OpenMotion is an early-stage, MIT-licensed Python command-line tool for educators and developers who need repeatable video production without a cloud rendering service or mandatory AI API. A JSON storyboard becomes an H.264 MP4 and a matching SRT subtitle file.

## Features in v0.1

- Validated JSON storyboards with frame-quantized scene durations.
- Title and body cards, solid backgrounds and optional local images.
- Automatic text wrapping and sizing, with an optional user-provided font.
- Optional local narration/audio track, trimmed or silence-padded to video length.
- SRT captions generated from the same timeline; they are separate files, not burned in.
- Offline rendering once dependencies are installed; no API keys or telemetry.
- Windows, macOS and Linux are intended targets. Linux is tested locally; CI is configured for Linux.

## Getting started

Install Python 3.10+ and [FFmpeg](https://ffmpeg.org/download.html) with the `libx264` encoder available on PATH. For integration tests, also install `ffprobe` (normally bundled with FFmpeg).

From the repository root:

```sh
python -m pip install .
openmotion validate examples/lesson.json
openmotion render examples/lesson.json -o lesson.mp4
```

Alternatively use `python -m openmotion` in place of `openmotion`. The example produces a 14-second silent video and `lesson.srt`. Output files are never intentionally overwritten; choose a new name to render again.

## Storyboard format

```json
{
  "version": 1,
  "width": 1280,
  "height": 720,
  "fps": 24,
  "scenes": [
    {
      "duration": 4,
      "title": "What is a fraction?",
      "body": "A fraction describes part of a whole.",
      "caption": "A fraction describes part of a whole.",
      "background": "#172C46",
      "foreground": "#FFFFFF"
    }
  ]
}
```

| Field | Meaning |
| --- | --- |
| `version` | Required, currently `1`. |
| `width`, `height`, `fps` | Optional, default 1280 × 720 at 30 fps. Dimensions must be even. |
| `audio` | Optional local audio filename, e.g. `narration.wav`. |
| `font` | Optional local TTF/OTF path, for scripts not supported by the default font. |
| `scenes` | Required array of 1–500 scenes. |
| `duration` | Required seconds (0.25–600), rounded to nearest whole frame. Total ≤ 2 hours. |
| `title`, `body` | Optional rendered text. |
| `caption` | Optional subtitle text, displayed via the exported SRT file. |
| `background`, `foreground` | Optional six-digit hexadecimal colors. |
| `image` | Optional local image, cropped to fit; darkened with the chosen background color when text is present. |

All assets must reside in the storyboard's directory or its descendants. Remote URLs are not accepted. Set `font` to a font covering your language when necessary. Complex-script shaping, right-to-left text and broad multilingual font coverage have not yet been systematically tested.

## Development

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```

The test suite covers validation, timing, SRT generation, local asset restrictions, encoding and optional audio. The GitHub Actions workflow is included but has not run on GitHub yet.

## Current limitations

This is a new prototype, not an established project with a measured user community. It renders static cards with hard cuts, not animated scenes. Narration must be supplied separately, and scene durations are manually authored rather than aligned to speech. Audio and subtitle timing should be reviewed before publishing. Rendering requires local CPU time, temporary disk space and rights-cleared input assets. Do not render untrusted input without an isolated environment.

## Roadmap and contributions

See [ROADMAP.md](ROADMAP.md) and [CONTRIBUTING.md](CONTRIBUTING.md). Bug reports, reproducible examples, translations and accessibility feedback are welcome.

## License

The OpenMotion source code is available under the [MIT License](LICENSE). Python dependencies and FFmpeg have their own licenses. This repository does not redistribute FFmpeg binaries or fonts. You are responsible for the rights to your input and output media.
