---
name: demo-recorder
description: Use when the user wants a scripted screen-recording demo video of a web app, a storyboard, narration script or text-to-speech voice-over for one, or a dubbed cut.
metadata:
  version: 2026-12-01
---

Drives headless Chromium through a scripted walkthrough, encodes a silent 3K 60fps `demo.mp4`, then optionally voices the narration with Cloney, fits the recording to the voice and dubs it on. Below, `$M` means `make -f <this-skill-dir>/Makefile` and `<out>` means `~/Downloads/demo-recorder/<demo>/`; run `$M` from the directory holding `demos/`. `$M help` lists the targets and variables; each script in `scripts/` takes `--help`.

## Workflow

1. Create a task per step below, phrased with its completion criterion, then work them to completion.
2. Write `demos/<demo>.mjs` exporting `options`, `setup()`, `run(h, ctx)` and `teardown(ctx)`, modelled on `assets/examples/openspeccer.mjs`; the `h` helpers are in `scripts/lib/recorder.mjs`.
3. In `setup()`, record against a throwaway copy of the target so on-camera edits leave the user's repo untouched.
4. Call `h.scene("<name>")` at the start of each narrated section, and put an `h.wait` after each thing the narration names.
5. Write `demos/<demo>.md`: one `## N. Title` section per scene in recording order, an `_On screen: ..._` note, then the spoken text (example: `assets/examples/openspeccer.md`). Each sentence describes what is on screen while it is spoken. A section with no spoken text is a silent scene.
6. Run `$M record encode DEMO=demos/<demo>.mjs`. Done when `<out>/timings.tsv` lists every scene and you have viewed every image in `<out>/stills/`.
7. Fix what the stills show (missed click, wrong tab, personal paths via `options.hide`), then repeat step 6.
8. Spell-check the narration, run `$M storyboard DEMO=demos/<demo>.mjs` and give the user the page it prints, which shows each scene's still with its narration as subtitles. Done when they approve the screens and the narration. Audio renders are slow and a reworded section re-renders, so no audio is rendered before this.
9. Ask which Cloney character and engine to use (offer `$M voices`; defaults are in `scripts/narrate.sh --help`), unless the user records clips themselves as `N.wav` in `<out>/audio/`. If a `cloney` skill is available, activate it first; otherwise `cloney --help` covers the CLI.
10. Run `$M fitted DEMO=demos/<demo>.mjs VOICE=<character> ENGINE=<engine>`. It renders the clips, scales each scene's `h.wait` pauses so the scene ends just after its clip, records again and dubs. Done when the narrate table has no FAILED row, the fit table has no note asking for more or fewer actions, and the dub table has no "runs past scene" and no `(no clip)` row other than silent scenes.
11. View the new images in `<out>/stills/`, then report `<out>/demo-dubbed.mp4`.

## Storyboard first

When the story or the screens are unsettled (a pitch, mocked screens, several segments), get a storyboard approved before writing any `.mjs`:

1. Write the `.md` scripts, and each screen as a local HTML page with one URL per state (`page.html?step=2`); storyboard shots cannot be clicked.
2. Under each section's `_On screen:_` note add `_Shots: ../mocks/page.html, ../mocks/page.html?step=2_`, and write one paragraph of narration per shot.
3. Run `$M storyboard DEMOS='demos/*.md' CAP=<target seconds> PREVIEWS=1` unsandboxed. Done when it reports no missing shot, the estimate is under the cap, and you have viewed every PNG in the previews folder it prints.
4. Fix what the previews show, then give the user the page path. They step through with the arrow keys, type notes per beat and paste back what "Copy my notes" gives them.
5. Apply their notes and rebuild. Done when they approve; then continue the workflow at step 2, opening the same pages in the demo.

`scripts/storyboard.mjs --help` lists where shots come from and the estimate's settings. To change the page itself, copy `assets/storyboard.html` beside the demos, edit the copy and pass it as `TEMPLATE`.

## Longer videos and more voices

- **Segments:** write one demo per segment so each re-records alone. `$M each DO="record encode" DEMOS="demos/*.mjs"` runs targets for every demo; `$M join DEMOS="demos/*.mjs"` joins the cuts in filename order without re-encoding.
- **Another voice:** add `TAKE=<label>` to every command. A take has its own recording, clips and cut in `<out>-<label>/`, because a fitted recording suits one voice.
- **Unattended runs:** one `$M each DO=fitted ...` per take is one command to approve. A chain of separate commands stalls at the first unanswered prompt.

## Gotchas

- Chromium needs its own sandbox and Cloney needs Metal; both fail inside the agent sandbox, so run `record`, `narrate` and `fitted` unsandboxed.
- `record` installs Playwright into the skill directory on first run; that needs network access.
- Check clips with `ffprobe` and `ffmpeg -af volumedetect`; never play audio, leave listening to the user.
- Voices speak at 2 to 3.5 words per second, so a scene's length comes from `fit`, measured from the rendered clip. `fit` scales `h.wait` only; a scene with no `h.wait` cannot be fitted.
- A re-take of one scene: edit its text and run `$M fitted` again. `narrate.sh` re-renders only sections whose text or voice changed; `FORCE=1` re-renders all.
- Pass `VOICE`/`ENGINE` on every `narrate` and `fitted` for a non-default voice; omitting them re-renders every clip in the default voice.
- `narrate` transcribes every take and rejects one that says the wrong words (a fresh run usually fixes it); `TAKES=3` keeps the shortest that passes. `VERIFY=0` skips the check.
- Without Cloney, `narrate` and `dub` skip with a message; `$M demo` still produces the silent cut.
- `dub.sh` pairs clip `N.wav` with the Nth scene in `timings.tsv`; keep section numbers in scene order.
- The cursor is an injected overlay that only moves on mouse events; `h.moveTo` onto whatever the narration names. `h.cursor(false)` hides it on a slide.
- Small app text: `h.zoom(1.25)` after the page loads enlarges that page and keeps the cursor aligned.
- Title cards, slides and mocked screens are local HTML files opened with `h.page.goto` on a `file://` URL. Wait for the first screen to load before the first `h.scene`: the video opens on that frame, which is also its share preview.
- A full-page screenshot of the storyboard shows frames below the fold blank, because Chromium paints a frame only once it is in view; use `PREVIEWS=1` or scroll to the beat first.
- Keep spaces out of the `DEMO` path; make splits it and mangles the output folder name.
- `<out>/frames/` runs to about 800 MB per 90 s; offer to delete it once the cut is final.
