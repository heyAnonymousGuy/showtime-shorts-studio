# Showtime Shorts Studio

A local agent skill for editing vertical gameplay videos.

## Install

Copy `skills/showtime-shorts` into your agent's skills directory.
From the skill folder, run `python -m pip install -r requirements.txt`.
Install ffmpeg and ffprobe and add them to PATH. Launch the editor with
`python scripts/editor.py`. See `SKILL.md` and `references/guide.md`.

## Fonts and assets

The default font is Ninja Naruto by sk89q. Its embedded license permits
personal and commercial use and free redistribution of the unmodified font.
It prohibits modification and sale of the font alone or with another product.
The font and its license are included unchanged in
`skills/showtime-shorts/assets/fonts`. The original type rights are credited
in the license. This project is unofficial and has no affiliation with Naruto
rights holders.

The included license text was extracted from the supplied font's name
table. The font is also listed on [DaFont](https://www.dafont.com/ninja-naruto.font).
Keep the license alongside any free redistribution.

Bangers and Roboto are also included under the SIL Open Font License.
Their license files are in the same folder. To use Bangers or another font,
set `SHOWTIME_CAPTION_FONT` to its absolute path. Placeholder art is generated
for this project.

## Layout

- `skills/showtime-shorts/scripts` — editor, renderer and CLI tools
- `skills/showtime-shorts/assets` — fonts and sample art
- `skills/showtime-shorts/references` — usage guide
- `skills/showtime-shorts/tests` — unit tests

Local settings and generated files default to `~/ShowtimeShorts`.
