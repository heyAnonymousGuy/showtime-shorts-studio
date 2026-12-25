# Showtime Shorts Studio

Run from the extracted project directory. Install Python dependencies with
`python -m pip install -r requirements.txt`. Install ffmpeg and ffprobe and
make them available on PATH. Tkinter is included with standard Windows Python.
The existing SKILL.md describes the voice and rendering setup.

## Visual editor and preview

    python scripts/editor.py
    python scripts/editor.py "C:/path/to/plan.json"

Open a plan, drag timeline rows to reorder, select a shot to edit its fields,
then apply changes and save. Scrub or play the approximate preview. The final
game card stays last. Preview uses estimated speech timing and does not
simulate every render effect. Save a copy before large changes. Changing
spoken lines or caption styles requires running the voice step again.

## Find highlights

    python scripts/studio_tools.py highlights "C:/Gameplay"

The report ranks moments by visual change. Review candidates for actual scares
or reactions and use the original scan and label commands to populate the
clip library. Motion alone cannot identify the meaning of a scene.

## Match a reference

    python scripts/shorts.py reference analyze "C:/Videos/reference.mp4"
    python scripts/shorts.py reference apply "C:/Users/User/ShowtimeShorts/references/reference.json" --output PLAN

The profile estimates cuts, zoom, color and caption position. Applying it
updates the plan and nudges nearby cuts during rendering. Estimates need
review and cannot guarantee a frame-for-frame match. Use authorized footage.
Regenerate voice timing after applying a reference to update caption placement.

## Music and captions

    python scripts/studio_tools.py beats "C:/Audio/my-track.wav"
    python scripts/studio_tools.py sync PLAN "C:/Audio/my-track.wav" "C:/Users/User/ShowtimeShorts/beats.json" --music-db -24

Use audio you have permission to edit and publish. The renderer mixes the
provided track under narration and nudges nearby cuts toward detected onsets.
The track begins at zero and is padded with silence if shorter than the video.
Choose classic, clean or neon in the editor's Caption style field.

## Hooks and variations

    python scripts/studio_tools.py hooks PLAN
    python scripts/studio_tools.py variations PLAN --count 3 --folder "C:/Plans/variants" --hooks "C:/Users/User/ShowtimeShorts/hooks.json"

Review suggested hooks for accuracy. Each variant is a separate plan. Supply
its voice and word timings before rendering. Without --hooks, variants change
the opening zoom and transition while keeping the spoken text.

## Render, export and check

    python scripts/shorts.py voice PLAN --audio voice.mp3 --words words.json
    python scripts/studio_tools.py batch PLAN OTHER_PLAN
    python scripts/studio_tools.py preview PLAN --time 2
    python scripts/studio_tools.py quality video.mp4 --plan PLAN
    python scripts/studio_tools.py export video.mp4 reels.mp4 --preset reels

Batch uses existing voice timing and never purchases voice credits. Export
presets are tiktok, shorts, reels and draft. Quality reports flag dark frames,
abrupt changes and optionally long captions or short shots for review.
No command here posts videos. Run tests with
`python -m unittest discover -s tests`.
