# Northern Reel trivia packs

The Northern Reel Android TV app reads `v1/catalog.json` from this static site. The
ready-to-serve copy is in [dist](dist/). It ships three English packs, each with a
Korean version (see [Translated packs](#translated-packs)):

| Pack | Questions | Theme & audio |
| --- | ---: | --- |
| All movie trivia | 180 | Default TinkerNorth theme & built-in music |
| Halloween movie night | 60 | Halloween Night photography, fonts, Lucide emblems & 3-song playlist |
| Christmas movie night | 60 | Christmas Night photography, fonts, Lucide emblems & 3-song playlist |

**All movie trivia** combines all 180 questions from the family classics,
Halloween, and Christmas decks into one interleaved collection. **Halloween
movie night** and **Christmas movie night** each contain the 60 questions
themed for their holiday, paired with their own slide theme (open-source
Wikimedia Commons photography covers, round-aware backgrounds, and circular
question medallions; custom OFL fonts; Lucide corner emblems) and a 3-song
looping background music playlist. Each 60-question deck covers all nine rounds
for children ages 6 to 12.

## Translated packs

Each English pack has a sibling in every language under
[`localizations/`](localizations/): the same questions, pictures, theme, music
and answers with only the words translated, listed in the catalog after the
English packs. The app shows packs in the device's language first, and names a
pack's language when it differs from the app's.

| Language | Packs | Folder |
| --- | --- | --- |
| Korean (`ko`) | `all-movie-trivia-ko`, `halloween-night-ko`, `christmas-night-ko` | `localizations/ko/` |

A language folder holds three files: `catalog.json` (each pack's title,
description, audience and `updated` date, and the credit line that opens every
question), `movies.json` (each film's English title, in lower case, and its
title in the language) and `questions.json` (every question's translated
words, found by its type, English movie and English question text).
`scripts/localize_packs.py` builds the translated packs from the English ones,
and `build_bundle.py` runs it on every build. When an English question
changes, the build stops until its translation matches, so no pack ships stale
words. A mixed-up title's tiles are left to the app, which mixes the letters
of the translated title itself, the same on every device. A translated pack
gets its own copy of its pack's cover under a name that carries the language:
the app loads a cover by its address, and a pack list with two packs that share
one cover address has been seen to leave some covers blank.

To add a language, add a folder named for its language tag with those three
files, then run `python3 scripts/localize_packs.py` to add its packs to an
existing `dist/`, or rebuild. Run the tests with
`cd scripts && python3 -m unittest test_localize_packs`.

## Build

Install Python 3.10 or newer with Pillow. Place the original
`trivia-builder` and [Android source](https://github.com/TinkerNorth/northern-reel-android)
beside this checkout, or pass their locations explicitly.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/build_bundle.py
```

`--builder-root PATH` supplies the deck JSON and artwork in `spec/` and
`assets/`. The supplemental photographs and emoji for these decks live in
this checkout's `assets/`. Each portrait in the build is checked against
the file hashes in [the attribution list](assets/portrait-attribution.json).
Update the list and the full licence record when replacing photographs.
A question's source number becomes its permanent ID within that pack.
Reordering questions preserves their IDs.

`--android-root PATH` supplies the two sample packs, fonts, notices and
current `PRIVACY.md`. The hosted movie sample contains eleven supported
questions. The published Android example also contains a deliberately
unsupported question and an unavailable optional image for testing
compatibility. The source example is kept separately in the Android
repository.

The builder prepares the full site in a temporary directory before
replacing `dist/`. It checks the previous build manifest and file hashes before replacing any files. Use a new or empty directory with `--out PATH` for a separate build. The complete
source and licence of every picture are listed in [CREDITS.md](CREDITS.md).
Photographs are credited on the answer slides. The pause screen credits
each pack's pictures and licences. Every question also carries a
`credits` array for readers that expose per-question attribution.

## Play locally

With the Android repository beside this checkout, run the following
commands in separate terminals.

```sh
python3 ../trivia-android/scripts/serve_sample_api.py --root dist --port 8798
```

```sh
python3 ../trivia-android/scripts/check_trivia_server.py --strict http://127.0.0.1:8798
adb reverse tcp:8798 tcp:8798
```

Install a debug build of Northern Reel, choose
`http://127.0.0.1:8798` in Settings and select **Start new trivia**.
Release builds use HTTPS servers.

## Hosting

The static site in [dist](dist/) is deployed to **GitHub Pages** by
[`.github/workflows/pages.yml`](.github/workflows/pages.yml) on every push to
`main` and served at `https://northern-reel.tinkernorth.com` via a Route 53 CNAME
pointing to `tinkernorth.github.io`. See [hosting instructions](infra/README.md)
for DNS setup and verification.

The checked-in [privacy page](dist/privacy/index.html) is generated from
the Northern Reel privacy policy (`northern-reel-android/PRIVACY.md`). Keep the privacy policy's
hosting disclosure aligned with GitHub Pages.
