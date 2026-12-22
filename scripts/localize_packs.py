#!/usr/bin/env python3
"""Add the translated packs to a built bundle.

Every English pack of the bundle gets a sibling in each language under
localizations/: the same questions, pictures, theme, music and answers, with
only the words translated, listed in the catalog after the English packs. The
app shows packs in the device's language first.

A translated question is found by its type, its English movie and its English
question text, so a pack that changed in English fails here until its
translation is updated, rather than shipping stale words. The translated pack
is checked against the pack format's text rules before anything is written.

build_bundle.py calls apply() on every build. To add the translated packs to
an existing bundle by hand, run `python3 scripts/localize_packs.py`.
"""

import argparse
import copy
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCALIZATIONS = ROOT / "localizations"
MANIFEST = ".trivia-bundle.json"
BLANK = "____"
SOURCE_CREDIT = "Question adapted from the family movie-night deck."

# The English text that identifies a question, by type, and the fields a translation replaces.
MAIN_FIELD = {
    "multiple_choice": "prompt",
    "true_false": "statement",
    "finish_the_line": "line",
    "mixed_up_title": "title",
    "emoji": "emoji",
    "mystery_star": "name",
}
TRANSLATED_FIELDS = {
    "multiple_choice": ("prompt", "options", "funFact"),
    "true_false": ("statement", "funFact"),
    "finish_the_line": ("line", "answer", "fullLine", "speaker", "funFact"),
    "mixed_up_title": ("title", "hint", "funFact"),
    "emoji": ("answer", "funFact"),
    "mystery_star": ("name", "clues", "reveal", "funFact"),
}
# The pack format's text limits, in code points (docs/api.md of the Android app, "Text").
LIMITS = {
    "prompt": 200,
    "statement": 200,
    "line": 200,
    "answer": 60,
    "name": 60,
    "reveal": 120,
    "hint": 120,
    "funFact": 240,
}
OPTION_LIMIT = 60
CLUE_LIMIT = 120
TITLE_CHARACTER_LIMIT = 32
TITLE_WORD_LIMIT = 5


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def file_manifest(output):
    files = {}
    for path in sorted(output.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink in build output: {path}")
        if path.is_dir():
            if not any(path.iterdir()):
                raise ValueError(f"Unexpected empty directory in build output: {path}")
            continue
        if not path.is_file():
            raise ValueError(f"Unexpected file type in build output: {path}")
        if path != output / MANIFEST:
            files[path.relative_to(output).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"format": "tinkernorth-trivia-bundle-v1", "files": files}


def own_cover(dist, cover, language):
    """Copy a pack's cover under a name of its own and return the new address.

    The app loads a cover by its address, and a pack list that shows two packs with one cover address
    has been seen to leave some covers blank. A translated pack therefore gets its own copy of the
    cover, named for its language.
    """
    own = re.sub(r"(-[0-9a-f]{16})?(\.\w+)$", lambda m: f"-{language}{m.group(1) or ''}{m.group(2)}", cover, count=1)
    shutil.copyfile(dist / "v1" / cover, dist / "v1" / own)
    return own


def question_key(question, movie):
    return (question["type"], movie, question[MAIN_FIELD[question["type"]]])


def load_translations(language_dir):
    """The translated questions of a language by (type, English movie, English text)."""
    table = {}
    for item in read_json(language_dir / "questions.json")["questions"]:
        key = (item["type"], item["movie"], item["en"])
        if key in table:
            raise ValueError(f"{language_dir.name}: two translations for {key}")
        table[key] = item["fields"]
    return table


def problems_with(question, english):
    """Where a translated question breaks the pack format's rules or drifts from its English."""
    found = []
    kind = question["type"]

    def point(message):
        found.append(f"{english['id']} ({kind}): {message}")

    for field, limit in LIMITS.items():
        value = question.get(field)
        if isinstance(value, str) and len(value) > limit:
            point(f"{field} has {len(value)} characters, the limit is {limit}")
    for field in ("options", "clues"):
        if field in question and len(question[field]) != len(english[field]):
            point(f"{field} has {len(question[field])} items, the English has {len(english[field])}")
    for option in question.get("options", []):
        if len(option) > OPTION_LIMIT:
            point(f"an option has {len(option)} characters, the limit is {OPTION_LIMIT}")
    for clue in question.get("clues", []):
        if len(clue) > CLUE_LIMIT:
            point(f"a clue has {len(clue)} characters, the limit is {CLUE_LIMIT}")
    if kind == "mystery_star" and any(question["name"] in clue for clue in question["clues"]):
        point("a clue gives away the name")
    if kind == "finish_the_line":
        if question["line"].count(BLANK) != 1:
            point(f"line must have exactly one {BLANK}")
        elif question["fullLine"] != question["line"].replace(BLANK, question["answer"]):
            point("fullLine is not line with the blank filled by answer")
    if kind == "mixed_up_title":
        words = [word for word in question["title"].split(" ") if word]
        if len(words) > TITLE_WORD_LIMIT or sum(len(word) for word in words) > TITLE_CHARACTER_LIMIT:
            point("title is too long")
        if not any(len(set(word)) > 1 for word in words):
            point("no word of the title has two different letters to mix up")
    for value in strings_of(question):
        if "—" in value or " – " in value:
            point(f"has a dash the copy rules avoid: {value}")
    return found


def strings_of(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from strings_of(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings_of(item)


def localize_question(question, translations, movies, source_credit):
    movie = question["movie"]
    fields = translations.get(question_key(question, movie))
    if fields is None:
        return None
    result = copy.deepcopy(question)
    for field in TRANSLATED_FIELDS[question["type"]]:
        result[field] = copy.deepcopy(fields[field])
    result["movie"] = movies[movie.casefold()]
    # The app mixes a Korean title's syllables itself, the same on every device.
    result.pop("scrambled", None)
    result["credits"] = [source_credit if line == SOURCE_CREDIT else line for line in result["credits"]]
    return result


def localize_pack(pack, texts, translations, movies, source_credit):
    result = copy.deepcopy(pack)
    result["id"] = texts["id"]
    result["title"] = texts["title"]
    questions, missing, problems = [], [], []
    for question in pack["questions"]:
        translated = localize_question(question, translations, movies, source_credit)
        if translated is None:
            missing.append(question_key(question, question["movie"]))
            continue
        problems += problems_with(translated, question)
        questions.append(translated)
    result["questions"] = questions
    return result, missing, problems


def apply(dist, localizations=LOCALIZATIONS):
    """Add each language's packs to the bundle at dist, and refresh its manifest."""
    language_dirs = sorted(path for path in localizations.iterdir() if path.is_dir()) if localizations.is_dir() else []
    if not language_dirs:
        return
    languages = {path.name for path in language_dirs}
    catalog_path = dist / "v1/catalog.json"
    catalog = read_json(catalog_path)
    sources = [entry for entry in catalog["packs"] if entry["language"] not in languages]
    catalog["packs"] = list(sources)
    errors = []
    for language_dir in language_dirs:
        language = language_dir.name
        texts = read_json(language_dir / "catalog.json")
        movies = read_json(language_dir / "movies.json")
        translations = load_translations(language_dir)
        for entry in sources:
            entry_texts = texts["packs"][entry["id"]]
            pack_id = f"{entry['id']}-{language}"
            pack = read_json(dist / "v1" / entry["url"])
            localized, missing, problems = localize_pack(
                pack, {"id": pack_id, "title": entry_texts["title"]}, translations, movies, texts["questionCredit"]
            )
            errors += [f"{language}/{entry['id']}: no translation for {key}" for key in missing]
            errors += [f"{language}/{entry['id']}: {problem}" for problem in problems]
            if errors:
                continue
            url = f"packs/{pack_id}.json"
            write_json(dist / "v1" / url, localized)
            sibling = dict(entry)
            sibling.update(
                id=pack_id,
                title=entry_texts["title"],
                description=entry_texts["description"],
                url=url,
                questionCount=len(localized["questions"]),
                language=language,
                audience=entry_texts["audience"],
                cover=own_cover(dist, entry["cover"], language),
                updated=texts["updated"],
            )
            catalog["packs"].append(sibling)
    if errors:
        raise ValueError("The translations are out of step with the English packs:\n  " + "\n  ".join(errors))
    write_json(catalog_path, catalog)
    write_json(dist / MANIFEST, file_manifest(dist))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist", help="the bundle to add the translated packs to")
    args = parser.parse_args()
    try:
        apply(args.dist.absolute())
    except (OSError, ValueError, KeyError) as error:
        print(error, file=sys.stderr)
        return 1
    catalog = read_json(args.dist / "v1/catalog.json")
    print(f"{len(catalog['packs'])} packs in {args.dist / 'v1/catalog.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
