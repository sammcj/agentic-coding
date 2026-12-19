# ACE Music V1 Flash Prompt Guide

ACE Music V1 Flash writes a complete song (up to 600 seconds, 48 kHz stereo, about 30 sung languages or instrumental) from a **description** and optional **lyrics**. The HTTP API and ComfyUI call the description `caption`. It takes a plain paragraph or a tag list, so MiniMax Music 3's labelled caption fields do not belong here. There is no negative prompt.

Checked against the ACE Music app and `acemusic` 0.3.2 source on 2026-12-18, and audio.cpp's `main` branch and ComfyUI's native nodes on 2026-12-16. Items marked _reported_ come from users' issues rather than the official docs.

## Contents

- [Pick the mode](#pick-the-mode)
- [How the model reads a prompt](#how-the-model-reads-a-prompt)
- [Tools](#tools)
- [Description](#description)
- [Lyrics and section tags](#lyrics-and-section-tags)
- [Avoiding a pop sound](#avoiding-a-pop-sound)
- [Making it distinctive](#making-it-distinctive), including metre, percussion, harsh vocals and hip-hop
- [Length](#length)
- [Instrumentals](#instrumentals)
- [Language](#language)
- [Settings that override words](#settings-that-override-words)
- [Edit the plan](#edit-the-plan)
- [Scores and covers](#scores-and-covers)
- [Iterating](#iterating)
- [Desktop app](#desktop-app)
- [audio.cpp](#audiocpp)
- [ComfyUI specifics](#comfyui-specifics)
- [Worked example](#worked-example)
- [Review checklist](#review-checklist)
- [Sources](#sources)

## Pick the mode

| Goal | Lyrics input | Also needed | audio.cpp | ComfyUI |
| - | - | - | - | - |
| Vocal song | Tags and words | - | Yes | Yes |
| Instrumental | Empty or tags | - | Yes | Yes |
| Exact wording kept | Either | Edited plan | No | Yes |
| Editable melody | Either | Score | No | Yes |
| Cover | New or original | SheetSage2 | No | Manual wiring |
| Redo the ending | Unchanged | `retake` | No | No |

The desktop app and the CLI do all of these. Hand the prompt over in the form the user's tool takes: an inputs file for the [desktop app](#desktop-app), a command for [audio.cpp](#audiocpp), or a supplied plan for [ComfyUI](#comfyui-specifics).

## How the model reads a prompt

1. A 2B language model reads the description and lyrics, then writes a **plan** with the fields `bpm`, `caption`, `duration`, `keyscale`, `language` and `timesignature`, in that order.
2. It optionally writes a score in ABC notation.
3. It writes 25 music tokens per second. These fix the melody, rhythm, voice and arrangement.
4. A diffusion model renders the tokens to audio, reading the plan's caption and your lyrics. It does not read your description unless the plan has no caption.

What follows from that:

- **The plan rewrites your description.** It expands short prompts into a full arrangement and can drop details. _Reported:_ three solo-instrument prompts of about 90 characters came back as plan captions of 556-726 characters, with extra instruments added.
- **Read the plan before rewording a prompt that missed.** The CLI prints it, `acemusic show ID --json` returns it, and ComfyUI's Generate ABC node outputs it.
- **Keep description plus lyrics to 4,074 characters.** The model's input is cut at 4,096, including 22 characters of headings and line breaks. The app refuses more than 4,096 before headings are added, so a prompt between the two limits loses the end of its lyrics without a warning. ComfyUI cuts any longer prompt without a warning.
- **The renderer reads less text than the language model.** It takes the first 512 tokens of the plan caption block and the first 2,048 tokens of lyrics.

## Tools

Work from the user's ACE Music app when it's installed. Its `acemusic` CLI lists the examples, and the checker reads the repo at the app's version tag, because `main` can be ahead of what the app runs. Without the app, use the latest `main`.

1. Find the app, then get the source at its version:

```sh
A="/Applications/ACE Music.app/Contents/MacOS/acemusic"; [ -x "$A" ] || A="$(command -v acemusic)"; R="$HOME/git/ACE-Music-V1-Flash"
[ -d "$R/.git" ] || git clone -q --depth 2 https://github.com/ACE-Music/ACE-Music-V1-Flash.git "$R"
if [ -n "$A" ]; then T="v$("$A" --version | awk '{print $2}')"; git -C "$R" fetch -q --depth 1 origin tag "$T"; else T=HEAD; git -C "$R" pull -q --ff-only; fi
echo "Source: $T"; [ "$(git -C "$R" rev-parse --verify -q "$T:docs/PROMPTING.md")" = d87a40d0b5b4f412a202f29b23edda4038d9b131 ] || echo "PROMPTING.md has changed or is missing"
```

2. Before drafting, list the official examples in a similar style, then read the closest one or two:

```sh
A="/Applications/ACE Music.app/Contents/MacOS/acemusic"; [ -x "$A" ] || A=acemusic
"$A" examples --json | jq -r '.[] | select([.family, .style, .caption] | join(" ") | test("\\bbossa\\b"; "i")) | "\(.id) \(.language) \(.family), \(.style)"'
"$A" examples --json | jq -r '.[] | select(.id == "168") | .caption, "", .lyrics'
```

3. Save the finished description and lyrics as two separate files and check them. The script is in this skill's directory:

```sh
uv run "<skill directory>/scripts/check_ace_music_prompt.py" --description-file description.txt --lyrics-file lyrics.txt
```

- `--language ja` or `--style metal` after `examples` narrows the list without jq. With no `acemusic` at all, run the jq filters on `$R/acemusic/data/examples.json`.
- The checker runs the repo's own prompt function at the app's version and names it (`Checked with v0.3.1`). It ends with `OK` or the number of problems to fix. `CHECK` lines need your judgement and don't fail it. A `NOTE` line means the app's tag isn't in the clone, so it checked `HEAD`: run the fetch it prints.
- "PROMPTING.md has changed or is missing": read it with `git -C "$R" show "$T:docs/PROMPTING.md"`, or at `HEAD` if the clone lacks `$T`. It wins over this guide where they differ, except on [tag-only lyrics](#instrumentals), which were checked in the code.
- If the fetch or pull fails (offline, local changes, a read-only `~/git`), use the clone as it is.
- No clone and none can be made in `~/git`: clone to a temporary directory, pass it to the checker with `--repo` and tell the user.

## Description

Say what a listener would hear, in rough order of effect:

1. Genre and style, as specific as possible: "honky tonk", "synthwave", "bossa nova". Blends work.
2. Voice: gender, register, manner, backing vocals. For two lead voices use a man and a woman, because several men [came out as one voice](#underground-hip-hop).
3. The instruments that matter, named plainly. Uncommon ones work ("oud", "guzheng").
4. Mood and energy, including how it changes ("builds to a full final chorus").
5. Production: "lo-fi", "wide, spacious mix", "vinyl crackle".
6. Tempo, as a BPM or a feel. Words are a hint, so [fix the value](#settings-that-override-words) when it matters.

Rules:

- A sentence or two of concrete detail is usually enough, or a comma-separated tag list. The 200 official examples run 29-597 characters with a median of about 350.
- Write it in English, whatever language the song is sung in.
- Describe the sound instead of naming an artist.
- Remove contradictions ("slow, high-energy dance track"). The plan picks one side.
- State what is present. Only 7 of the 200 examples use "no", "not" or "without".
- Keep lyric lines out of it.

_Reported_ as ignored when written in the description: exact drum patterns, EQ bands ("200-300 Hz punch on the snare") and "only instrument" constraints. For the last one, [edit the plan](#edit-the-plan).

## Lyrics and section tags

Put each tag on its own line with a short arrangement note after a spaced hyphen:

```text
[Verse 1 - Whispered Female Vocal, Piano Only]
[Chorus - Full Band, Stacked Harmonies]
[Guitar Solo - Twangy Telecaster]
```

- **Always add the note.** The training lyrics were tagged this way, and it is the most direct control over each section. All 160 vocal examples do it, on 91% of their tags, mostly with a hyphen and sometimes a colon. A tag that already describes the sound, such as `[Piano fades out]`, needs no note.
- Two or three items per note is typical: who sings, what plays, what changes.
- Common tags: `Intro`, `Verse 1`, `Pre-Chorus`, `Chorus`, `Post-Chorus`, `Bridge`, `Breakdown`, `Instrumental Break`, `Guitar Solo`, `Interlude`, `Final Chorus`, `Outro`. Free-form names also appear in the examples (`Build`, `Climax`, `Spoken Word`). None of them is required, and [other song shapes](#making-it-distinctive) are fine.
- A tag with no lines under it is an instrumental passage.
- Number the verses. Write the chorus out in full every time it returns, because the model sings only what is written.
- **Parentheses are sung.** Use them for backing vocals and ad-libs: `(oh yeah)`. Put stage directions in the tag, so `[Intro - Music Box]` rather than `(music box)` on its own line. _Reported:_ bare tags plus `(4 bars heavy guitar riff)` produced songs that ignored the lyrics, and moving the directions into the tags fixed it.
- Spell out vocalisations: `Whoo-ee!`, `Na na na`.
- One phrase per line, with similar line lengths inside a section. Long lines get rushed.
- Leave out line numbers, emoji and anything else that should not be sung.

## Avoiding a pop sound

Do this by default, unless the request is for pop. There is no negative prompt, so describe what replaces the pop sound. Step 1 follows from how the code works. Steps 4 to 6 come from two listening tests of one dark progressive song: with chorus tags its choruses sounded poppy and corny, and rewritten with all three steps its vocals were clearly less poppy. Which of the three did the most is unknown. The other steps come from the official examples and judgement and have not been tested by ear.

1. **Control the plan's caption.** [Use your description as the caption](#edit-the-plan), or delete the pop wording the model added to it. The renderer reads that caption instead of your description.
2. **Name a narrow genre and a concrete sound.** "Doom metal, dry close vocal, live drums, tape saturation" leaves less for the model to fill in than "dark rock".
3. **Leave out pop-leaning words.** "Bright" is in 48% of the 27 official pop vocal examples and 19% of the other 133, "catchy" in 15% and 7%, "anthemic" in 15% and 8%. Treat "polished", "modern" and "radio-ready" the same way.
4. **Leave out `Chorus`, `Pre-Chorus` and `Final Chorus` tags in dark, heavy or experimental songs.** In the official examples 84% of the chorus tags with a note ask for a full, big, stacked or belted sound, against 6% of the verse tags. Tag every sung section as a numbered `Verse`, give each one new words, and bring back at most a single line. Call the song "through-composed" in the description. In other styles keep the chorus small: same singer, same volume, no stacked voices.
5. **Keep the singing and the heaviest playing apart.** Hold the voice at one level and in a narrow range, and put the weight in instrumental sections: `[Verse 3 - Near-Spoken Male Vocal, Bass Drone, Sparse Rimshots]`, then `[Instrumental - Slow Doom Riff, Busy Toms, Double Kick]`.
6. **Swap the power ballad and nu-metal cues:**
   - "long held vocal", "soaring", "belted": use "murmured", "near-spoken", "narrow range".
   - "slow heavy chords", "half-time drums" under a voice: use a drone, a single guitar line or sparse percussion.
   - "downtuned guitars", "syncopated riffs", "palm-muted": use "dissonant arpeggios", "droning, unresolved chords", "dry baritone guitar".
   - "wide dynamics", "builds to": use "patient", "hushed from start to end".
   - Slogan lines in rhymed pairs: use concrete details, mostly unrhymed.
7. **Name the grain of the voice as well as its volume.** In the same tests, "murmured" and "near-spoken" gave a quiet voice that was still slightly too clean. Add a texture word the official examples use, such as "hoarse", "worn", "raspy", "gritty" or "husky", to the description and to every verse tag: `[Verse 1 - Hoarse Murmured Male Vocal, Bass Pulse]`. Keep the quiet word beside it, because "gritty" alone often goes with belting.
   - Match the grain to the singer. "Low, hoarse, worn baritone", and the genre word "sludge metal", gave a deep, gruff, thick-sounding voice. "Single-tracked male tenor" with "a thin, nasal tone that turns slightly raspy when pushed" gave a lighter, cooler one.
   - Keep echo, reverb and "pitch wobble" words off the voice, because they came out as a doubled, chorused voice. "Dry and unprocessed" and "bone-dry, mono and centred, sung straight into one microphone" reduced it over two tests without removing it.
8. **Make the rhythm more interesting** where the genre supports it, using [Metre and percussion](#metre-and-percussion).

## Making it distinctive

By default, aim for detailed, unusual music instead of the most typical version of the genre. Keep it plain where plain is the point: a lullaby, a jingle, punk, a track to dance to, or when the user asks for something simple. Most of this section is judgement, but three songs written this way have come out well in listening tests: the [worked example](#worked-example), [black metal](#harsh-vocals-and-extreme-metal) and [underground hip-hop](#underground-hip-hop). All three use the description as the plan's caption, have no chorus and give each section its own tag.

1. **Start from one unusual idea and build on it.** It can be two styles that rarely meet, an instrument from outside the genre, an odd metre or an unexpected subject. One or two strong ideas do more than a list of adjectives.
2. **Name what makes it complex.** "Complex" and "unique" describe nothing the model can play. Say "interlocking guitar lines", "unexpected chord changes", "call and response between oud and bass clarinet", "polyrhythmic drums" or "tempo shift".
3. **Give every section its own job.** Change the instruments, rhythm, register or density at each tag, so no two tags have the same note.
4. **The standard song format is optional.** Use another shape when it suits the idea better:
   - through-composed, with nothing repeated
   - one long build that stops dead (`[Song ends abruptly]` is in the official examples)
   - a long instrumental with a single verse in the middle
   - two contrasting halves in different metres
   - a theme that comes back changed each time
5. **Put the detail in the section tags.** Keep the description to a few sentences with three or four main ideas, because a plan can drop details from a crowded one.
6. **Generate several seeds and keep the most interesting.** If they all play it safe, raise the music temperature a little from its default of 1.0. That gives more variety and more mistakes.

All 160 official vocal examples have a chorus, so the model has probably seen other shapes less often. The worked example has none and still came out well.

### Metre and percussion

Odd metres and intricate drums suit progressive rock and metal, math rock, jazz fusion and some folk traditions. Leave them out where the style depends on a plain, steady pulse.

- **Odd metres reach the plan, but the drums don't hold them.** The plan's `timesignature` takes other whole numbers, such as `5` or `7`, though the official docs only mention `3`, `4` and `6`. In four 7/8 songs at 92 BPM (two prompts, seed 42, 8-bit, with and without a score), the drums played 4/4 for most of each song and 3/4 or 6/8 for the rest, measured on a separated drum stem. 5/4 is untested. Get the complexity from polyrhythm, toms and hand drums over the pulse.
- The field holds the top number only, so 7/8 and 7/4 are both `7`. Write the full metre and its feel in the description too: "7/8, grouped 2+2+3".
- Repeat it in the tags. Official progressive examples use `Odd-Meter Riffs`, `Odd-Meter Groove` and `Polyrhythmic Drums` (013, 091 and 096).
- The plan has one metre for the whole song, so put a change in the tag of the section that changes: `[Bridge - Switches to 5/4, Bass and Toms]`.
- **Fit the words to the bar.** Give each sung line one or two whole bars, and every line in a section the same number of syllables. Put a stressed syllable at the start of each beat group, and finish a word before the next group starts. At one syllable per eighth note, holding the last one before each break:

```text
5/4 as 3+2:    GLASS aCROSS the CRACK, | GLUED and SIGNED
7/8 as 2+2+3:  MEN with | ROPE and | PICKS
```

- A [score](#scores-and-covers) doesn't fix the drums. The model writes its own score in `M:4/4` whatever the plan's metre (2 of 2 runs). A hand-converted `M:7/8` score set the plan to 7/8, but the drums still played mostly 4/4. The score holds only a vocal line, an instrument line and chord names, with no drum part.
- For percussion, name the playing and what changes between sections: "syncopated ghost notes, snappy rim clicks", `[Verse 1 - Ghost-Note Snare, Ride Bell]`, `[Percussion Break - Congas, Timbales]`.
- Neither a kit inventory nor the official drum words gave a big, open, organic kit in one progressive song. "Many tuned rack and floor toms, octobans, a gong drum, china and splash cymbals" gave a generic rock beat. `Polyrhythmic Drums`, `Odd-Meter Groove`, `Tom-Heavy Drums` and `Virtuoso Drum Fills` gave busier drums that sounded closer to a drum machine.
- Describe the feel of the drums rather than a beat-by-beat pattern. Exact patterns are _reported_ as ignored.

### Harsh vocals and extreme metal

Black metal with screamed vocals works, in both style and voice. That comes from one listening test. None of the 200 official examples is black metal, so a style missing from them is still worth trying.

- Ask for the voice in the description and again in every vocal tag. The test used all of these in one song, and they were not compared: `Shrieked Black Metal Vocals`, `High-Pitched Screamed Male Vocal`, `Distant Tortured Screams`, `Harsh Rasping Growl`.
- For a single scream, official example 015 uses its own section, `[Scream - Raw Male Scream, Distorted Guitars]`, with `Aaaaaaah!` as the line under it.
- Keep the lyrics short and leave long instrumental sections between verses. The test had 21 sung lines in 185 seconds, with no chorus.

The tested description, also used as the plan's caption, with `bpm: 180`, `keyscale: E minor` and `timesignature: 6`:

```text
Raw second-wave black metal, 180 BPM in 6/8. Harsh, high-pitched male vocals, shrieked and screamed from the first line to the last, torn, rasping and soaked in cavernous reverb. Fast tremolo-picked guitars with thin, icy distortion play dissonant minor melodies over relentless blast beats and double kick, with bass rumbling underneath. One slow, droning middle passage with rolling toms. Cold, hateful and desolate. Lo-fi cassette recording, treble-heavy, with tape hiss and room noise.
```

### Underground hip-hop

Grimy early-1990s boom-bap with rapped verses works well, with one rapper or with a man and a woman. That comes from listening tests of two songs, with two versions of one and three of the other. The official rap examples are mostly pop rap, trap and gospel.

- Put `Male Rap` or `Female Rap` in every vocal tag, as the official examples do, with the voice before it and the flow or beat after it: `[Verse 1 - Gruff Deep Male Rap, Dusty Boom-Bap Drums, Detuned Piano Loop]`, `[Verse 2 - Husky Raspy Grown Woman, Hard Smoky Female Rap, Wild Off-Beat Flow, Loop Drops Out and Returns]`, `[Verse 4 - Male and Female Rap Trading Lines, Shouted Female Ad-libs, Drums and Bass Only]`.
- **For two voices, use a man and a woman.** That gave separate rappers. Three men, each described differently in the description and the tags, came out as one voice. Say who takes which part in the description as well: "taking separate verses and then trading lines".
- **Describe the woman as grown, with a mid-range voice.** In one song, "raspy, high-pitched woman", with lyrics that mentioned a kid, came out sounding like a child. Her median pitch on the separated vocal rose from 251 Hz to 278 Hz, and the top of her range to 320 Hz. "Husky, raspy grown woman with a hard, smoky mid-range voice", in the description and her verse tag, brought her back to 257 Hz and gave the best of three versions by ear. Keep words like "kid" and cute ad-libs out of her verse.
- Write one line per bar, about 8-11 syllables at 90 BPM, so the rapper can breathe at the end of each bar. Lines averaging 14 syllables sounded breathless. Put ad-libs in parentheses: `Smoke on the east side (look up!), wind on the turn`.
- Use scratches, film dialogue and bare-drum breaks between verses instead of a hook.

The duo description, with the voice wording from the best version, also used as the plan's caption, with `bpm: 90`, `keyscale: D minor`, `timesignature: 4` and `duration: 165`. For one rapper, replace its duo sentence with a single voice:

```text
Grimy underground East Coast hip-hop, early 1990s basement sound, 90 BPM in 4/4. Male and female rap duo: a gruff, deep baritone man with a laid-back, unhurried flow and a husky, raspy grown woman with a hard, smoky mid-range voice and a wild, off-beat flow, taking separate verses and then trading lines, close and dry. Swung boom-bap drums cut from dusty breakbeats, hard cracking snare, detuned piano loop, eerie chopped soul strings, rumbling bass, record scratches and old martial-arts film atmosphere. Sparse, menacing and raw, with the loop dropping out under the voices. Gritty sampler texture, vinyl crackle, narrow murky mix.
```

## Length

Without a set duration, the plan picks one from the amount of lyrics and the number of sections, with a 30 second minimum.

- **Work out the length from the bars:** seconds = bars x quarter notes per bar x 60 / BPM. A 5/4 bar is 5 quarter notes, a 6/8 bar is 3 and a 7/8 bar is 3.5, so 16 bars of 7/8 at 140 BPM last 24 seconds. Count the instrumental sections too, then set the total as the duration.
- A 3 minute pop song usually has two verses, a pre-chorus, two or three choruses and a bridge.
- Most official vocal examples have 27-60 sung lines, 9-14 tags and 1,000-2,500 characters of lyrics.
- Too many lyrics for the duration are rushed or dropped. Too few leave long instrumental gaps.
- The song can end before the requested duration, so check the reported length.

## Instrumentals

- Put "instrumental" in the description and leave the lyrics empty or tag-only.
- **Write the section order in the description too.** The official guide says a tag-only list sets the order of the sections. In the code, the app and ComfyUI both replace tag-only lyrics with `[Instrumental]` before the language model sees them. Only the renderer receives the tags, after the arrangement is fixed.
- Keep the annotated tag list as well. All 40 official instrumental examples have one.

```text
Instrumental G-funk, 94 BPM. Opens on a talkbox synth lead over a filtered beat, then rolling bass and a full drum groove. A bright whistle synth takes the hook with claps. Breaks down to bass and kick, returns at full weight, ends on a synth tail.
```

## Language

- Write sung lines in the song's own script. Romanised lyrics can be detected as the wrong language.
- Name the sung language in the description when it isn't English, then check `language` in the plan. Set it as a code (`ja`, `ko`) if it is wrong.
- ComfyUI falls back to English when the plan has no language, so supply it there for other languages.
- _Reported:_ Thai pronunciation is poor in Thai script at every precision. The maintainers have no evidence that romanising helps.

## Settings that override words

These are written into the plan, and everything after the plan follows them.

| Value | CLI | HTTP API | ComfyUI |
| - | - | - | - |
| Length | `--duration` | `duration` | `duration` |
| Tempo | plan file | `bpm` | supplied plan |
| Key | plan file | `keyscale` | supplied plan |
| Metre | plan file | `timesignature` | supplied plan |
| Language | plan file | `language` | supplied plan |
| Plan caption | `--plan-caption` | `plan_caption` | supplied plan |
| Write a score | `--abc` | `abc` | Generate ABC |
| Follow a score | `--score` | `score` | `abc` input |

- A plan file can hold only the fields you want to fix, one `field: value` per line, such as `bpm: 84`. Pass it with `--plan`. The [desktop app](#desktop-app) has fields for all of these. [audio.cpp](#audiocpp) can only set the length and language, and turn the score on.
- Tempo is quarter notes per minute in every metre, including 6/8 and 7/8.
- Spell keys `B♭ major` or `F# minor`. Metre is beats per bar: `3`, `4`, `6`, or an [odd metre](#metre-and-percussion).
- When you fix a key or metre, put the same value in the description or leave it out. The plan writes its caption before those fields, so a conflicting key stays in the caption.
- Send `abc` explicitly over HTTP. The CLI leaves the score off by default, but the service's own default is on.
- Leave the sampling settings alone at first. A lower music temperature gives safer, more repetitive songs. A higher one gives more variety and more mistakes.

## Edit the plan

**By default, use the finished description as the plan's `caption`**, so the model can't reword it. In the CLI that is `--plan-caption-file description.txt`, or a `caption` line in the `--plan` file when other fields are fixed too. Let the model write the caption when the description is short and you want it filled out.

Edit a plan the model wrote when it drops a detail, adds instruments or smooths out an unusual style:

1. Write the plan only: `acemusic plan "DESCRIPTION" --lyrics-file words.txt --seed 42 -o song.plan.yaml`
2. Edit its `caption`. Restore what was dropped and delete what was added. Delete any other line to let the model choose that field.
3. Generate from it: `acemusic run "DESCRIPTION" --lyrics-file words.txt --seed 42 --plan song.plan.yaml --plan-caption-prompt -o song.flac`

`--plan-caption-prompt` makes the score and music stages read the edited caption in place of the original description. Without it they read both. It needs a `caption` in the plan file, and that caption plus the lyrics must fit 4,074 characters.

Keep the caption to a few sentences, although up to 2,048 characters are accepted. The renderer reads 512 tokens, and the tempo, key and length come after the caption, so a long one pushes them out.

In ComfyUI, copy the `plan` output of Generate ABC and edit it. On **Generate ABC**, set `plan_mode` to `use supplied plan` and paste it there. Leave both wires to Generate Music connected, so the score and the music follow the new plan. Put the edited caption in the Caption box too, because the score and music stages still read that box.

The plan must be a YAML mapping, so quote a caption that contains a colon. Keep the `duration` line in place. ComfyUI replaces its value with the node's duration:

```yaml
bpm: 108
caption: "Solo upright bass, walking jazz line, close and dry, one player in a small room."
duration: 90
keyscale: F major
timesignature: 4
```

This keeps your wording intact. The maintainers have not confirmed that it reliably produces a single instrument.

## Scores and covers

- Write a score first when you want to edit the melody, or keep it while changing the style. Save the `.abc`, edit it, then pass it back with `--score` and a new description.
- A score is not a general quality setting. In the published benchmarks it lowers the song quality scores slightly. Lyric accuracy improves on one benchmark and drops on the other.
- **Check the model's score before keeping the song.** One run's score repeated a single riff on one chord for 150 bars, with only rests in the vocal part, and the song came out flat with almost no singing. The score is the `text` of the last `abc` event in the song's `events.jsonl` (see [Desktop app](#desktop-app)). Change the seed if it loops.
- For a cover, describe only the new style, voice and instruments: `acemusic run "NEW STYLE" --cover song.mp3 -o cover.flac`. It needs SheetSage2, set up as in `docs/COVER.md`. The melody, chords, tempo, key and metre come from the score.
- Without lyrics, `--cover` reuses the original's if it has any, so pass a tag list for an instrumental cover. With `--score`, set `--duration` to the original's length, because only `--cover` sets it for you.
- To suit a different voice over HTTP, use `score_octaves` (vocal line only) or `score_semitones` (whole score).
- Long covers can lose their place in the score and end early. The maintainers confirm this is a model limit. _Reported:_ 1 of 12 runs followed a 158 second score to the end. Try more seeds, because retakes and forced lengths did not help.

## Iterating

1. Try a few seeds before rewriting a prompt that is nearly right. Each seed is a different song.
2. If every seed misses the same way, read the plan and fix the part of the description it misread.
3. Change one thing at a time with the seed fixed.
4. When one section sounds wrong, ask which one and when, then read its tag first. The tag is the most direct control over that section.
5. If a song starts well and goes wrong later, keep the good part: `acemusic retake ID --at 30`.

- A seed only reproduces a song with the same weights, backend, precision, loop depth and concurrency.
- _Reported:_ background hiss and rough vocals across many prompts and setups. The maintainers say some hiss is a limit of the model. Compare precision and backend before rewording.
- **A chorus-like split on the voice changes from song to song.** In seven songs from three prompts at seed 42, with and without a score, at 4-bit and 8-bit, the median left/right correlation of the separated vocal stem ranged from 0.84 to 0.97. Precision, the score and the wording didn't control it, so try more seeds and keep the driest voice. Same inputs and seed at 8-bit gave a different, slightly richer song than at 4-bit.
- To version saved prompts, follow "Iteratively improving or varying a song" at the end of [minimax-music-3.md](minimax-music-3.md). Read only that section.

## Desktop app

The app takes the whole song as one inputs file. Build it from the two checked files, and leave out any plan field the model should choose:

```sh
jq -n --rawfile caption description.txt --rawfile lyrics lyrics.txt '{format: "acemusic-generation-inputs", version: 1, runtime: {model: "flash"}, options: {caption: $caption, lyrics: $lyrics, plan_caption: $caption, language: "en", bpm: 92, keyscale: "C minor", timesignature: "5", duration: 330, seed: 42, abc: false, music: true, streaming: true}}' > song.json
```

1. Press **Import inputs JSON** at the top of Compose and choose the file. It fills in the form without starting a song.
2. Press **Generate**.

- `seed`, `abc`, `music` and `streaming` are required, and `timesignature` is a string. The import is refused while a LoRA is loaded or another model is selected.
- To enter it by hand, open **Edit plan** and put the description in its **Description** field too. In **Time signature** type the top number only (`5`), because the app passes the text on as typed.
- **Preview plan** writes a plan without audio. Select it in the library and press **Reuse inputs** to edit it.
- The app's `acemusic` CLI ([Tools](#tools)) uses the same service, so its songs and plans appear in the app's library.
- **Import inputs JSON** refuses a score, and the format can't carry one. To follow a score, open a Score + audio song, then **Score**, **Import** the `.abc` and **Generate audio**. Or send it to the app's service, whose URL is in `~/.config/acemusic/service.json`: `POST /api/sessions` with `caption`, `plan_caption`, `lyrics`, `score` and the plan fields.
- The precision switch lists only installed MLX folders. `acemusic download --precision int8` (or `bf16`) adds one. A download that stops leaves `.part` files in `lm-mlx-8bit`, and the app then falls back to 4-bit with no warning. Confirm with `rg weight_precision ~/.config/acemusic/service.log | tail -n 1`.
- **Passes through the core** (1-3, default 2) sets the language model's loop depth. The repo's benchmark puts 3 highest on the SongBench mean (6.51, against 6.48 at 2). It's slower and changes the song on the same seed.
- Each song's files are in `~/.local/share/acemusic/outputs/versions/<id>/` on a Mac. `session.json` has the inputs, precision and loop depth. `events.jsonl` has the plan (the `metadata` event) and the score (the last `abc` event). `audio.f32` is 48 kHz stereo float32: `ffmpeg -f f32le -ar 48000 -ac 2 -i audio.f32 song.wav`.

## audio.cpp

Needs v0.9.8-mr3-acemusic or later and its own GGUF of the model. Its docs recommend Q8_0 over Q4_0 for sung lyrics.

```sh
audiocpp_cli --task gen --family ace_music --model ace-music-v1-flash-q8_0.gguf --backend metal --text "$(cat description.txt)" --request-option "lyrics=$(cat lyrics.txt)" --request-option duration_sec=330 --request-option language=en --seed 42 --out song.wav
```

- **Always set `duration_sec`.** The default is 30 seconds, whatever the lyrics.
- **The plan can't be supplied or edited.** Tempo, key and metre are only hints in the description, and the model rewrites the caption, so pop wording can get back in. When those matter, use the desktop app with its built-in backend.
- It can write a score (`generate_score=true`) but can't follow one, and has no covers or retakes.
- A prompt over the character limit is refused instead of cut. Tag-only lyrics reach the language model as written.
- With audio.cpp selected as the desktop app's backend, the plan can't be fixed there either: the plan fields and the JSON import are hidden.

## ComfyUI specifics

- **Setup.** Needs ComfyUI 0.49.0 or later, with `ace_music_v1_flash_int8_convrot.safetensors` in `models/checkpoints/`. The template is "ACE Music V1 Flash: Text to Music".
- **Duration.** It is a ceiling that is always written into the plan, so there is no automatic length. The template is set to 60 seconds. Raise it to suit the lyrics.
- **Seeds.** The seed on Generate ABC and Generate Music changes the song. The KSampler seed changes only the rendering. The template wires one seed to all three, so disconnect the KSampler's to re-render the same song.
- **Sampler.** The template uses `ab3`, `simple`, 15 steps, CFG 1.
- **Skipping the score.** Disconnect both the `abc` and `plan` wires and set `plan_mode` to `generate`. Bypassing Generate ABC with Ctrl+B sends the caption into the `plan` input.
- **Covers.** No official template. The SheetSage2 Audio to ABC node outputs a score that can be wired into `abc` on Generate Music. Set `bpm`, `keyscale` and `timesignature` in the plan to match it, because ComfyUI does not copy them from the score. This wiring comes from reading the nodes and is untested.
- **Not available.** Retakes, streaming and stems.

## Worked example

An excerpt of the song from the listening tests, in the version without choruses. The voice came out slightly too clean, so a new song should also name its [grain](#avoiding-a-pop-sound).

Description, also used as the plan's caption, with `bpm: 92`, `keyscale: C minor`, `timesignature: 5` and `duration: 335`:

```text
Through-composed progressive doom and dark art rock, 92 BPM in 5/4 grouped 3+2, moving to 7/8 late in the song. Low, weary male vocal, murmured close to the microphone in a narrow range and hushed from start to end. Dry baritone guitars play dissonant arpeggios and slow, droning, unresolved chords over woody bass and Mellotron. Intricate live acoustic drums lead the band: rolling toms, ghost-note snare, double kick and tabla-like hand drums in polyrhythm. The band plays at full weight only in long instrumental passages while the singer rests. Bleak, patient and uneasy. Dry, natural live-room recording.
```

Lyrics:

```text
[Intro - Clean Guitar Harmonics in 5/4, Mellotron, Tabla-Like Hand Drums]

[Verse 1 - Low Murmured Male Vocal, Bass Pulse in 5/4, Ghost-Note Snare]
Glass across the crack, glued and signed
Pencil marks and dates down the wall
You read out the gap, I write less
Neither of us looks up at all

[Instrumental - Slow Doom Riff in 5/4, Busy Toms, Double Kick, Droning Chords]

[Verse 3 - Near-Spoken Male Vocal, Bass Drone, Sparse Rimshots]
Paper says it moved, says how far
Kettle, plate and chair, on the tilt

[Instrumental Break - Switches to 7/8, Bass and Toms, Interlocking Guitar Lines]

[Verse 5 - Whispered Male Vocal in 7/8, Bass Drone, Hand Drums]
Men with rope and picks
Took the hill apart

[Instrumental - Returns to 5/4, Full Band, Dissonant Chords, Loudest Section]

[Outro - Quiet Male Vocal, Mellotron, Drums Drop Out]
Glass across the crack, clean in two
```

## Review checklist

1. The description names genre, voice, main instruments and mood, with no contradictions and no artist names.
2. The description is in English and the lyrics are in the song's own script.
3. Parentheses contain only words to be sung.
4. Any chorus is written out in full each time.
5. `check_ace_music_prompt.py` ends with `OK`, and you have read its `CHECK` lines.
6. Lyric volume suits the duration, and the bars add up to it, going by [Length](#length).
7. Tempo, key, metre and language that must be exact are set as values, and the description agrees with them.
8. An instrumental has its section order in the description as well as in the tags.
9. The plan's caption is the finished description, unless the model is meant to fill out a short one or the song runs in audio.cpp.
10. Unless the request is for pop, the steps in [Avoiding a pop sound](#avoiding-a-pop-sound) have been applied.
11. The song has at least one idea that a typical song in its genre would not, and its shape was chosen for the idea, unless a simple song was wanted.

## Sources

- [Official prompting guide](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/main/docs/PROMPTING.md), [how it works](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/main/docs/HOW_IT_WORKS.md), [HTTP API](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/main/docs/API.md), [covers](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/main/docs/COVER.md), [desktop app](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/main/docs/APP.md)
- [audio.cpp's ACE Music page](https://github.com/0xShug0/audio.cpp/blob/main/docs/models/ace_music.md)
- Reported items: GitHub issues [#7](https://github.com/ACE-Music/ACE-Music-V1-Flash/issues/7) and [#111](https://github.com/ACE-Music/ACE-Music-V1-Flash/issues/111) (hiss, vocals), [#38](https://github.com/ACE-Music/ACE-Music-V1-Flash/issues/38) (plan rewriting, solo instruments), [#40](https://github.com/ACE-Music/ACE-Music-V1-Flash/issues/40) and [#58](https://github.com/ACE-Music/ACE-Music-V1-Flash/issues/58) (covers ending early), [#93](https://github.com/ACE-Music/ACE-Music-V1-Flash/issues/93) (Thai). Hugging Face discussions [6](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/discussions/6) (ignored lyrics) and [13](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/discussions/13) (drum patterns, EQ).
