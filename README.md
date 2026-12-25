# Showtime Shorts Studio

A local agent skill for editing vertical gameplay videos.

## Install

Copy `skills/showtime-shorts` into your agent's skills directory.
From the skill folder, run `python -m pip install -r requirements.txt`.
Install ffmpeg and ffprobe and add them to PATH. Launch the editor with
`python scripts/editor.py`. See `SKILL.md` and `references/guide.md`.

## Fonts and assets

The bundled Bangers and Roboto fonts include their SIL Open Font License
files in `skills/showtime-shorts/assets/fonts`. Placeholder art is generated
for this project. To use your own caption font, set
`SHOWTIME_CAPTION_FONT` to its path. No proprietary fonts are bundled.

## Layout

- `skills/showtime-shorts/scripts` — editor, renderer and CLI tools
- `skills/showtime-shorts/assets` — fonts and sample art
- `skills/showtime-shorts/references` — usage guide
- `skills/showtime-shorts/tests` — unit tests

Local settings and generated files default to `~/ShowtimeShorts`.
