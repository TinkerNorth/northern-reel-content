#!/usr/bin/env python3
"""Build the static movie-night catalogue from the deck materials and Android sample."""

import argparse
import hashlib
import json
import re
import shutil
import tempfile
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from build_pages import write_pages


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ".trivia-bundle.json"
PACKS = (
    ("back-to-the-future-night", "Back to the Future night", "questions60", "stars",
     "A family movie quiz to play before Back to the Future. Guess the films, fill in the lines and name the mystery stars."),
    ("halloween-night", "Halloween movie night", "halloween60", "stars_halloween",
     "Match the monsters, untangle movie titles and name the stars in a family Halloween quiz."),
)
ROUNDS = {"standard": "standard", "odd": "odd_one_out", "where": "where_in_the_world", "who": "who_said_it"}
TWEMOJI = "Twemoji by Twitter, Inc. and other contributors. CC BY 4.0. Rendered from SVG. https://creativecommons.org/licenses/by/4.0/"
SAMPLE = "Trivia sample artwork, CC0 1.0."
NASA = {"star-armstrong": ("Neil Armstrong", "Neil_Armstrong_pose.jpg", "NASA", "Cut-out and silhouette"),
        "star-jemison": ("Mae Jemison", "Mae_Carol_Jemison.jpg", "NASA", "Cut-out"),
        "star-ride": ("Sally Ride", "Sally_Ride_(1984).jpg", "NASA, retouched by Coffeeandcrumbs", "Cropped photograph")}
STAR_REVEALS = {
    "Dwayne Johnson": ("Moana", "He voices Maui in Moana and Moana 2."),
    "Tom Hanks": ("Toy Story", "He voices Woody in the Toy Story movies."),
    "Jack Black": ("Kung Fu Panda", "He voices Po in Kung Fu Panda."),
    "Zendaya": ("Spider-Man: Homecoming", "She plays MJ in the Spider-Man movies."),
    "Emma Watson": ("Harry Potter and the Sorcerer's Stone", "She plays Hermione Granger in the Harry Potter films."),
    "Chris Pratt": ("The Super Mario Bros. Movie", "He voices Mario and Garfield."),
    "Jim Carrey": ("Sonic the Hedgehog", "He plays the Grinch and Sonic's Dr. Robotnik."),
    "Will Smith": ("Aladdin", "He plays the Genie in the 2019 live-action Aladdin."),
    "Steve Carell": ("Despicable Me", "He voices Gru in Despicable Me."),
    "Awkwafina": ("Raya and the Last Dragon", "She voices Sisu the dragon and Zhen the fox."),
    "Adam Sandler": ("Hotel Transylvania", "He voices Dracula in Hotel Transylvania."),
    "Selena Gomez": ("Hotel Transylvania 2", "She voices Mavis in Hotel Transylvania."),
    "Jenna Ortega": ("Beetlejuice Beetlejuice", "She plays Wednesday Addams and Astrid Deetz."),
    "Owen Wilson": ("Cars", "He voices Lightning McQueen in the Cars movies."),
    "Catherine O'Hara": ("Home Alone", "She plays Delia Deetz and Kevin's mum, and voices Sally."),
    "Jamie Lee Curtis": ("Haunted Mansion", "She plays Madame Leota and the mum in Freaky Friday."),
    "Paul Rudd": ("Ghostbusters: Frozen Empire", "He plays Ant-Man and Mr. Grooberson in Ghostbusters."),
    "Anne Hathaway": ("The Witches", "She plays Princess Mia and the Grand High Witch, and voices Jewel in Rio."),
    "Michael Keaton": ("Beetlejuice", "He plays Batman and Beetlejuice, and voices Ken in Toy Story 3."),
    "Bette Midler": ("Hocus Pocus", "She plays Winifred Sanderson in Hocus Pocus."),
}


def document(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def text(value):
    if isinstance(value, list):
        return [text(item) for item in value]
    value = value.replace("...", "…").replace(" NOT ", " not ")
    value = re.sub(r"^(?:True|False)!\s+", "", value)
    value = re.sub(r"; (\w)", lambda m: ". " + m[1].upper(), value)
    if "—" in value or " – " in value:
        raise ValueError(f"Revise this sentence for the pack: {value}")
    return value


def webp(im, *, lossless=False):
    im = im.copy()
    im.info.clear()
    out = BytesIO()
    im.save(out, "WEBP", quality=88, method=5, lossless=lossless, exact=True)
    return out.getvalue()


class Media:
    def __init__(self, dist, builder):
        self.directory = dist / "v1" / "media"
        self.directory.mkdir(parents=True)
        self.builder = builder
        self.emoji_urls = {}
        self.emoji_files = {f.stem: f for f in (builder / "assets/emoji").glob("*.png")}
        self.emoji_files.update({f.stem: f for f in (ROOT / "assets/emoji").glob("*.png")})

    def store(self, name, data):
        p = Path(name)
        digest = hashlib.sha256(data).hexdigest()[:16]
        target = self.directory / f"{p.stem}-{digest}{p.suffix.lower()}"
        target.write_bytes(data)
        return "media/" + target.name

    def emoji(self, line):
        # The PNG names are Unicode code points. Longest first keeps joined glyphs together.
        by_glyph = {"".join(chr(int(part, 16)) for part in code.split("-")): code
                    for code in self.emoji_files}
        remaining = line.replace("\ufe0f", "").replace(" ", "")
        codes = []
        while remaining:
            glyph = max((g for g in by_glyph if remaining.startswith(g)), key=len, default="")
            if not glyph:
                raise ValueError(f"Missing Twemoji for {remaining!r} in {line!r}")
            codes.append(by_glyph[glyph])
            remaining = remaining[len(glyph):]
        if not 1 <= len(codes) <= 8:
            raise ValueError(f"Emoji clue has {len(codes)} glyphs")
        for code in codes:
            if code not in self.emoji_urls:
                self.emoji_urls[code] = self.store("twemoji-" + code + ".png", self.emoji_files[code].read_bytes())
        return ["../" + self.emoji_urls[code] for code in codes]

    def cover(self, pack, code, base, light):
        size = (960, 540)
        canvas = Image.linear_gradient("L").resize(size)
        canvas = ImageOps.colorize(canvas, base, light).convert("RGBA")
        icon = Image.open(self.emoji_files[code]).convert("RGBA")
        icon.thumbnail((354, 354), Image.Resampling.LANCZOS)
        xy = ((size[0] - icon.width) // 2, (size[1] - icon.height) // 2)
        canvas.alpha_composite(icon, xy)
        return self.store(pack + "-cover.webp", webp(canvas.convert("RGB")))

    def portrait(self, folder, credit):
        result = {}
        pair_size = None
        for role in ("silhouette", "cutout", "original"):
            key = "file_photo" if role == "original" else "file_" + role
            source = folder / credit[key]
            if not source.exists():
                source = ROOT / "assets/originals" / credit[key]
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            if digest != credit["input_sha256"].get(source.name):
                raise ValueError(f"Attribution has not been checked for this file: {source.name}")
            with Image.open(source) as im:
                im = ImageOps.exif_transpose(im)
                if role == "original":
                    im = im.convert("RGB")
                else:
                    if "A" not in im.getbands():
                        raise ValueError(f"Missing alpha in {source}")
                    opacity = sum(im.getchannel("A").histogram()[128:]) / (im.width * im.height)
                    if not .05 <= opacity <= .95 or (pair_size and im.size != pair_size):
                        raise ValueError(f"Invalid portrait dimensions or transparency in {source}")
                    pair_size = im.size
                im.thumbnail((1120, 1120), Image.Resampling.LANCZOS)
                result[role] = "../" + self.store(source.stem + ".webp", webp(im, lossless=role == "silhouette"))
        result["credit"] = credit["creditLine"]
        return result


def photo_lines(c):
    return [c["creditLine"], "Source: " + c["source_url"],
            c["license"] + ": " + c["license_url"],
            "Photo resized and converted to WebP. Cropped cut-out and silhouette share the source licence."]


def make_question(src, media, folder, stars):
    number = src["n"]
    q = {"id": f"q{number:02d}"}
    kind = src["type"]
    if kind == "mc":
        prompt = text(src["question"])
        if src["round"] == "who":
            prompt = prompt.removeprefix('"').removesuffix('"')
        q.update(type="multiple_choice", round=ROUNDS[src["round"]], prompt=prompt,
                 options=text(src["options"]), answer=src["answerIndex"])
    elif kind == "tf":
        q.update(type="true_false", statement=text(src["statement"]), answer=src["answer"])
    elif kind == "line":
        q.update(type="finish_the_line", line=text(src["line"]), answer=text(src["answer"]),
                 fullLine=text(src["fullLine"]), speaker=text(src["character"]))
    elif kind == "anagram":
        q.update(type="mixed_up_title", title=src["movie"], hint=text(src["hint"]))
    elif kind == "emoji":
        q.update(type="emoji", emoji=src["emoji"], images=media.emoji(src["emoji"]),
                 answer=src["movie"], credits=[TWEMOJI])
    elif kind == "star":
        c = stars[src["name"]]
        movie, reveal = STAR_REVEALS.get(src["name"], (src.get("movie"), None))
        q.update(type="mystery_star", name=src["name"], clues=text(src["clues"]),
                 reveal=reveal or text(src["revealLine"]), portrait=media.portrait(folder, c), credits=photo_lines(c))
        if movie:
            q["movie"] = movie
    else:
        raise ValueError(f"Unknown deck question type {kind}")
    if "movie" in src:
        q["movie"] = src["movie"]
    if "funFact" in src:
        fact = src["funFact"]
        if src.get("name") == "Tom Hanks" and "—" in fact:
            fact = "He first voiced Woody in Toy Story in 1995."
        q["funFact"] = text(fact)
    q.setdefault("credits", []).insert(0, "Question adapted from the family movie-night deck.")
    return q


def sample_packs(media, android, dist):
    source = android / "api/sample/v1"
    catalog = document(source / "catalog.json")
    paths = {}

    def rewrite(value, in_pack=False):
        if isinstance(value, dict):
            return {k: rewrite(v, in_pack) for k, v in value.items()}
        if isinstance(value, list):
            return [rewrite(item, in_pack) for item in value]
        prefix = "../media/" if in_pack else "media/"
        if not isinstance(value, str) or not value.startswith(prefix):
            return value
        rel = value.removeprefix("../")
        if rel not in paths:
            f = source / rel
            # Use one web image format for photographs throughout the catalogue.
            if f.suffix == ".jpg":
                with Image.open(f) as im:
                    paths[rel] = media.store(f.stem + ".webp", webp(im.convert("RGB")))
            else:
                paths[rel] = media.store(f.parent.name + "-" + f.name, f.read_bytes())
        return ("../" if in_pack else "") + paths[rel]

    for entry in catalog["packs"]:
        pack = document(source / entry["url"])
        questions = []
        for q in pack["questions"]:
            if entry["id"] == "sample-movie-night":
                if q["id"] == "castle-picture":
                    continue
                if q["id"] == "dwarfs-odd-one-out":
                    del q["image"]
            if q["id"] in NASA:
                name, source_name, photographer, modification = NASA[q["id"]]
                q["portrait"]["credit"] = f"Photo: {photographer}, public domain, via Wikimedia Commons"
                q["credits"] = [f"{name} photograph. {photographer}. Public domain in the United States.",
                                "Source: https://commons.wikimedia.org/wiki/File:" + source_name,
                                modification + ". Repackaged for the Trivia sample."]
            elif q.get("images"):
                q["credits"] = [TWEMOJI]
            elif q.get("image") or q.get("portrait"):
                q["credits"] = [SAMPLE]
            q.setdefault("credits", []).insert(0, "Trivia sample question text, CC0 1.0.")
            questions.append(q)
        entry["questionCount"] = len(questions)
        pack["questions"] = questions
        write_json(dist / "v1" / entry["url"], rewrite(pack, True))
    (dist / "licenses").mkdir(exist_ok=True)
    shutil.copyfile(source / "media/fonts/OFL.txt", dist / "licenses/RobotoMono-OFL.txt")
    return rewrite(catalog)


def read_stars(folder):
    credits = document(folder / "credits.json")
    verified = document(ROOT / "assets/portrait-attribution.json")
    result = {}
    for credit in credits:
        c = dict(credit)
        rights = verified[c["name"]]
        c.update(author=rights["credit_name"], source_url=rights["source_url"], source_file=rights["source_title"],
                 license=rights["license"], license_url=rights["license_url"], input_sha256=rights["input_sha256"])
        if c["license"] == "CC0":
            c["license"] = "CC0 1.0"
        if not re.fullmatch(r"CC (BY|BY-SA) (1|2|2\.5|3|4)(\.0)?|CC0 1\.0", c["license"]):
            raise ValueError(f"Unrecognised portrait licence for {c['name']}: {c['license']}")
        c["creditLine"] = f"Photo: {c['author']}, {c['license']}, via Wikimedia Commons"
        result[c["name"]] = c
    return result


def build_deck(spec, builder, media, dist):
    pack_id, title, source, assets, description = spec
    folder = builder / "assets" / assets
    spec_dir = builder / "specs" if (builder / "specs").is_dir() else builder / "spec"
    deck = document(spec_dir / (source + ".json"))
    stars = read_stars(folder)
    questions = [make_question(q, media, folder, stars) for q in deck["questions"]]
    if len({q["id"] for q in questions}) != len(questions) or len(questions) != deck["meta"]["count"]:
        raise ValueError(f"Question count or duplicate ID in {source}")
    credits = [TWEMOJI, "Cover: Twemoji on a coloured background, CC BY 4.0.",
               "Portraits have been resized, cropped, cut out and converted to WebP. Each derivative keeps its source licence."]
    for q in questions:
        if q["type"] == "mystery_star":
            c = stars[q["name"]]
            credits.extend([q["name"] + ". " + c["creditLine"], c["source_url"], c["license_url"]])
    pack = {"schemaVersion": 1, "id": pack_id, "title": title, "credits": credits, "questions": questions}
    url = "packs/" + pack_id + ".json"
    write_json(dist / "v1" / url, pack)
    if assets == "stars":
        cover = media.cover(pack_id, "1f3ce", "#27374d", "#587487")
    else:
        cover = media.cover(pack_id, "1f383", "#302633", "#705043")
    entry = {"id": pack_id, "title": title, "description": description, "url": url,
             "questionCount": len(questions), "language": "en", "audience": "Ages 6 to 12", "cover": cover}
    return entry, stars, questions


def make_credits(decks, media):
    lines = ["# Content credits", "",
             "The two movie-night decks are adapted from their original family trivia slides. "
             "Question text, film titles and quotations identify the films and performers discussed.", "",
             "## Mystery star photographs", "",
             "Each source link identifies the photographer, source file and applicable licence. "
             "The hosted original is resized and encoded as WebP. The cut-out and silhouette are cropped "
             "derivatives with the background removed. Each derivative is offered under the same licence "
             "as the photograph. Copyright licences cover the images. The people depicted may have "
             "separate personality or publicity rights.", ""]
    for entry, stars, questions in decks:
        lines.extend(["### " + entry["title"], ""])
        for q in questions:
            if q["type"] != "mystery_star":
                continue
            c = stars[q["name"]]
            lines += [f"- **{q['name']}** ({q['id']}). {c['author']}. [{c['source_file']}](<{c['source_url']}>). "
                      f"[{c['license']}](<{c['license_url']}>)."]
        lines.append("")
    lines += ["## Emoji and covers", "",
              "Twemoji artwork by Twitter, Inc. and other contributors is used under "
              "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The artwork was rendered as PNGs. "
              "The racing car and jack-o’-lantern also appear over coloured backgrounds on the two main pack "
              "covers. Those covers are offered under CC BY 4.0.", "",
              "The following source files supply the image clues, including repeated glyphs in the same row. "
              "[Twemoji artwork and notices](https://github.com/jdecked/twemoji/tree/v15.1.0).", ""]
    for code in sorted(media.emoji_urls.keys() | {"1f3ce", "26a1", "1f383"}):
        glyph = "".join(chr(int(cp, 16)) for cp in code.split("-"))
        lines.append(f"- {glyph} [{code}](https://github.com/jdecked/twemoji/blob/v15.1.0/assets/svg/{code}.svg)")
    lines += ["", "## Sample packs", "",
              "The two sample packs, their covers, pictograms, Orbit illustration, space decorations, starfield "
              "and sample chime were created for the Android sample and are offered under "
              "[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). "
              "[Original art and media credits](https://github.com/TinkerNorth/trivia-android/blob/main/api/README.md#sample-media).", ""]
    for name, source, photographer, modification in NASA.values():
        lines.append(f"- {name}. {photographer}. Public domain in the United States. {modification}. "
                     f"[Wikimedia Commons](<https://commons.wikimedia.org/wiki/File:{source}>).")
    lines += ["", "The Cars emoji clue uses Twemoji under the licence above.", "",
              "## Music, fonts and colours", "",
              "The default track is built into the Android app. “Sneaky Snitch” by Kevin MacLeod "
              "([incompetech.com](https://incompetech.com/music/royalty-free/)) is licensed under "
              "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The bundled track is trimmed, normalised and looped.", "",
              "The sample space display font is Roboto Mono Bold, a Latin subset by The Roboto Mono Project Authors "
              "(SIL Open Font License 1.1). The website uses Inter Regular and Bold by The Inter Project Authors "
              "(SIL Open Font License 1.1) and the Nord palette by Sven Greb (MIT). "
              "The served site includes the original notices in its licenses directory.", ""]
    return "\n".join(lines)


def build(android, builder, dist):
    media = Media(dist, builder)
    catalog = sample_packs(media, android, dist)
    decks = [build_deck(spec, builder, media, dist) for spec in PACKS]
    catalog["packs"] = [entry for entry, _, _ in decks] + catalog["packs"]
    write_json(dist / "v1/catalog.json", catalog)
    credits = make_credits(decks, media)
    (dist / "CREDITS.md").write_text(credits, encoding="utf-8")
    write_pages(android, dist)
    return catalog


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


def check_output(output):
    if output.is_symlink() or (output.exists() and not output.is_dir()):
        raise ValueError("The output must be a directory")
    if not output.exists() or not any(output.iterdir()):
        return
    marker = output / MANIFEST
    if not marker.is_file() or marker.is_symlink() or document(marker) != file_manifest(output):
        raise ValueError("Choose a new directory or an unmodified previous bundle for --out")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--android-root", type=Path, default=ROOT.parent / "trivia-android")
    default_packs = ROOT.parent / "packs" if (ROOT.parent / "packs").is_dir() else ROOT.parent / "trivia-builder"
    parser.add_argument("--builder-root", type=Path, default=default_packs)
    parser.add_argument("--out", type=Path, default=ROOT / "dist", help="output directory, normally dist")
    args = parser.parse_args()
    out = args.out.absolute()
    try:
        check_output(out)
    except (OSError, ValueError) as e:
        parser.error(str(e))
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".trivia-build-", dir=out.parent) as temp:
        stage = Path(temp) / "dist"
        catalog = build(args.android_root.resolve(), args.builder_root.resolve(), stage)
        write_json(stage / MANIFEST, file_manifest(stage))
        lock = out.parent / f".{out.name}.trivia-install"
        try:
            lock.mkdir()
        except FileExistsError:
            parser.error(f"Another installation holds {lock}")
        try:
            check_output(out)
            old = Path(temp) / "previous"
            if out.exists():
                out.rename(old)
            try:
                stage.rename(out)
            except OSError:
                if old.exists():
                    old.rename(out)
                raise
            if out.resolve() == ROOT / "dist":
                shutil.copyfile(out / "CREDITS.md", ROOT / "CREDITS.md")
        finally:
            lock.rmdir()
    for entry in catalog["packs"]:
        print(f'{entry["title"]}: {entry["questionCount"]} questions')
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
