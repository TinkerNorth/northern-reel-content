#!/usr/bin/env python3
"""Build the static movie-night catalogue from the deck materials."""

import argparse
import hashlib
import json
import re
import tempfile
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from build_pages import write_pages
from localize_packs import apply as add_translated_packs


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ".trivia-bundle.json"
PACK_UPDATED = "2026-12-19"
PACK_MIN_APP_VERSION = "0.0.0"

# Source decks: (source_name, asset_folder, id_prefix, section_title)
SOURCE_DECKS = (
    ("questions60", "stars", "g", "Family movie classics"),
    ("halloween60", "stars_halloween", "h", "Halloween movie night"),
    ("christmas60", "stars_christmas", "c", "Christmas movie night"),
)

# Hosted themed packs in catalog order. Each showcases the full Trivia Content API v1 surface:
# curated open-source 16:9 photographic covers, full theme palette + glow + custom OFL display/body
# fonts + round-aware 16:9 photographic backgrounds + Lucide corner emblems, multi-song CC BY 4.0
# looping playlists, pack & per-question slide durations, circular photographic question medallions,
# authored anagrams, and portrait focus.
THEMED_PACKS = (
    {
        "id": "halloween-night",
        "title": "Halloween movie night",
        "source": "halloween60",
        "assets": "stars_halloween",
        "description": "Match the monsters, untangle movie titles, and name the stars in a family Halloween quiz.",
        "cover_artwork": "halloween-cover.webp",
        "theme": "halloween",
        "audio": "mischief-maker",
        "audio_playlist": ["mischief-maker", "hall-of-the-mountain-king", "ghost-dance"],
        "question_seconds": 30,
        "answer_seconds": 25,
        "showcase": True,
        "default_medallion": "med-pumpkin.webp",
    },
    {
        "id": "christmas-night",
        "title": "Christmas movie night",
        "source": "christmas60",
        "assets": "stars_christmas",
        "description": "Festive family movie trivia with winter classics, holiday quotes, and mystery stars.",
        "cover_artwork": "christmas-cover.webp",
        "theme": "christmas",
        "audio": "sugar-plum-fairy",
        "audio_playlist": ["sugar-plum-fairy", "deck-the-halls-b", "jingle-bells-calm"],
        "question_seconds": 30,
        "answer_seconds": 25,
        "showcase": True,
        "default_medallion": "med-christmas-tree.webp",
    },
)

FULL_PACK = {
    "id": "all-movie-trivia",
    "title": "All movie trivia",
    "description": "Every family movie question in one big mix: general classics, Halloween favourites, and holiday hits.",
    "cover_artwork": "all-movie-trivia-cover.webp",
    "offsets": (0, 2, 4),
}

ROUNDS = {"standard": "standard", "odd": "odd_one_out", "where": "where_in_the_world", "who": "who_said_it"}
TWEMOJI = "Twemoji by Twitter, Inc. and other contributors. CC BY 4.0. Rendered from SVG. https://creativecommons.org/licenses/by/4.0/"
LUCIDE_CREDIT = "Corner emblems: Lucide Icons (ISC licence). https://northern-reel.tinkernorth.com/licenses/Lucide-ISC.txt"

AUDIO_TRACK_SPECS = (
    {
        "id": "mischief-maker",
        "title": "Mischief Maker",
        "artist": "Kevin MacLeod",
        "filename": "mischief-maker-loop.ogg",
        "gainDb": -3.0,
    },
    {
        "id": "hall-of-the-mountain-king",
        "title": "Hall of the Mountain King",
        "artist": "Kevin MacLeod",
        "filename": "hall-of-the-mountain-king-loop.ogg",
        "gainDb": -3.0,
    },
    {
        "id": "ghost-dance",
        "title": "Ghost Dance",
        "artist": "Kevin MacLeod",
        "filename": "ghost-dance-loop.ogg",
        "gainDb": -3.0,
    },
    {
        "id": "sugar-plum-fairy",
        "title": "Dance of the Sugar Plum Fairy",
        "artist": "Kevin MacLeod",
        "filename": "sugar-plum-fairy-loop.ogg",
        "gainDb": -3.0,
    },
    {
        "id": "deck-the-halls-b",
        "title": "Deck the Halls B",
        "artist": "Kevin MacLeod",
        "filename": "deck-the-halls-b-loop.ogg",
        "gainDb": -3.0,
    },
    {
        "id": "jingle-bells-calm",
        "title": "Jingle Bells Calm",
        "artist": "Kevin MacLeod",
        "filename": "jingle-bells-calm-loop.ogg",
        "gainDb": -3.0,
    },
)

AUDIO_BY_ID = {spec["id"]: spec for spec in AUDIO_TRACK_SPECS}


def audio_attribution(spec):
    return (
        f'"{spec["title"]}" {spec["artist"]} (incompetech.com). '
        "Licensed under Creative Commons: By Attribution 4.0 License."
    )


# Validated authored scrambles for mixed_up_title questions (exact same letters & case per word).
AUTHORED_SCRAMBLES = {
    "SCOOBY DOO": "BOOCSY ODO",
    "MONSTER HOUSE": "TORNSEM SHEUO",
    "CORPSE BRIDE": "SPORCE DRIBE",
    "KLAUS": "SUALK",
    "ARTHUR CHRISTMAS": "RUTHAR SHAMTRICS",
    "NOELLE": "LENOLE",
}

# Keyword-to-photographic-medallion mapping for question slides (multiple_choice, true_false, finish_the_line).
KEYWORD_TO_MEDALLION = {
    "pumpkin": "med-pumpkin.webp",
    "ghost": "med-lantern.webp",
    "moon": "med-moon.webp",
    "cat": "med-black-cat.webp",
    "witch": "med-candle.webp",
    "broom": "med-forest-tree.webp",
    "cauldron": "med-candle.webp",
    "potion": "med-candle.webp",
    "wand": "med-candle.webp",
    "magic": "med-candle.webp",
    "castle": "med-castle.webp",
    "mansion": "med-lantern.webp",
    "house": "med-door.webp",
    "door": "med-door.webp",
    "button": "med-door.webp",
    "key": "med-door.webp",
    "dog": "med-dog.webp",
    "paw": "med-dog.webp",
    "lightning": "med-moon.webp",
    "tombstone": "med-moon.webp",
    "pig": "med-pig.webp",
    "dragon": "med-lantern.webp",
    "mouse": "med-mouse.webp",
    "frog": "med-frog.webp",
    "cheese": "med-dog.webp",
    "car": "med-vintage-car.webp",
    "van": "med-vintage-car.webp",
    "bus": "med-vintage-car.webp",
    "monster": "med-lantern.webp",
    "zombie": "med-moon.webp",
    "bat": "med-castle.webp",
    "hat": "med-candle.webp",
    "mask": "med-lantern.webp",
    "candle": "med-candle.webp",
    "lantern": "med-lantern.webp",
    "book": "med-books.webp",
    "ring": "med-forest-tree.webp",
    "bell": "med-bell.webp",
    "snowman": "med-snowman.webp",
    "snow": "med-snowflake.webp",
    "train": "med-train.webp",
    "tree": "med-christmas-tree.webp",
    "gift": "med-gift.webp",
    "mail": "med-gift.webp",
    "candy": "med-candy.webp",
    "music": "med-music.webp",
    "trophy": "med-holiday-ornament.webp",
    "hero": "med-holiday-ornament.webp",
    "island": "med-snowflake.webp",
    "heart": "med-holiday-ornament.webp",
    "cake": "med-candle.webp",
    "motel": "med-door.webp",
    "clock": "med-moon.webp",
}

# Movie-specific photographic medallion overrides for finish_the_line and signature themed questions.
MOVIE_TO_MEDALLION = {
    "The Addams Family": "med-lantern.webp",
    "Ghostbusters": "med-vintage-car.webp",
    "Casper": "med-lantern.webp",
    "Halloweentown": "med-pumpkin.webp",
    "The Wizard of Oz": "med-forest-tree.webp",
    "The Nightmare Before Christmas": "med-pumpkin.webp",
    "Elf": "med-christmas-tree.webp",
    "It's a Wonderful Life": "med-bell.webp",
    "A Christmas Story": "med-snowflake.webp",
    "How the Grinch Stole Christmas": "med-snowflake.webp",
    "A Christmas Carol": "med-candle.webp",
    "The Santa Clause": "med-reindeer.webp",
    "The Santa Clause 2": "med-holiday-ornament.webp",
    "The Polar Express": "med-train.webp",
    "Frosty the Snowman": "med-snowman.webp",
    "A Charlie Brown Christmas": "med-christmas-tree.webp",
    "The Christmas Chronicles": "med-music.webp",
    "Klaus": "med-gift.webp",
    "Miracle on 34th Street": "med-gift.webp",
    "Rise of the Guardians": "med-snowflake.webp",
    "Rudolph the Red-Nosed Reindeer": "med-reindeer.webp",
    "Arthur Christmas": "med-gift.webp",
    "Olaf's Frozen Adventure": "med-snowman.webp",
    "Jingle Jangle: A Christmas Journey": "med-bell.webp",
}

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
    "Will Ferrell": ("Elf", "He plays Buddy the Elf in Elf."),
    "Tim Allen": ("The Santa Clause", "He plays Scott Calvin in The Santa Clause and voices Buzz Lightyear."),
    "Zooey Deschanel": ("Elf", "She plays Jovie in Elf and voices Bridget in Trolls."),
    "Kurt Russell": ("The Christmas Chronicles", "He plays Santa Claus in The Christmas Chronicles."),
    "Benedict Cumberbatch": ("The Grinch", "He voices the Grinch in Illumination's 2018 film."),
    "Hugh Jackman": ("Rise of the Guardians", "He plays Wolverine and voices the Easter Bunny in Rise of the Guardians."),
    "Arnold Schwarzenegger": ("Jingle All the Way", "He plays Howard Langston hunting for a Turbo-Man doll."),
    "Michael Caine": ("The Muppet Christmas Carol", "He plays Ebenezer Scrooge alongside the Muppets."),
    "J.K. Simmons": ("Klaus", "He voices Klaus the woodsman in Klaus."),
    "Anna Kendrick": ("Noelle", "She plays Noelle Kringle and voices Queen Poppy in Trolls."),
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


def compute_portrait_focus(im):
    """Estimate the face center (x, y in 0..1) from the upper portion of a cutout's alpha mask."""
    alpha = im.getchannel("A")
    bbox = alpha.getbbox()
    if not bbox:
        return {"x": 0.5, "y": 0.38}
    left, top, right, bottom = bbox
    width, height = im.size
    upper_bottom = top + max(1, int((bottom - top) * 0.42))
    upper = alpha.crop((left, top, right, upper_bottom))
    upper_bbox = upper.getbbox()
    if upper_bbox:
        u_left, u_top, u_right, u_bottom = upper_bbox
        cx = (left + (u_left + u_right) / 2.0) / width
        cy = (top + u_top + (u_bottom - u_top) * 0.55) / height
    else:
        cx = ((left + right) / 2.0) / width
        cy = (top + (bottom - top) * 0.32) / height
    cx = round(min(0.72, max(0.28, cx)), 2)
    cy = round(min(0.45, max(0.22, cy)), 2)
    return {"x": cx, "y": cy}


def validate_scramble(title, scrambled):
    """Verify authored scramble follows docs/api.md mixed_up_title rules."""
    t_words = title.split(" ")
    s_words = scrambled.split(" ")
    if len(t_words) != len(s_words) or title == scrambled:
        raise ValueError(f"Invalid authored scramble {scrambled!r} for {title!r}")
    for tw, sw in zip(t_words, s_words):
        if len(tw) != len(sw):
            raise ValueError(f"Word length mismatch in scramble {scrambled!r} for {title!r}")
        for tc, sc in zip(tw, sw):
            if tc.isalpha() != sc.isalpha():
                raise ValueError(f"Non-letter moved in scramble {scrambled!r} for {title!r}")
            if not tc.isalpha() and tc != sc:
                raise ValueError(f"Punctuation changed in scramble {scrambled!r} for {title!r}")
        t_letters = sorted(c for c in tw if c.isalpha())
        s_letters = sorted(c for c in sw if c.isalpha())
        if t_letters != s_letters:
            raise ValueError(f"Letters differ in scramble {scrambled!r} for {title!r}")
    return scrambled


def read_artwork_attribution():
    verified = document(ROOT / "assets/artwork-attribution.json")
    for rel_key, entry in verified.items():
        lic = entry["license"]
        if not re.fullmatch(r"CC (BY|BY-SA) (1|2|2\.5|3|4)(\.0)?|CC0 1\.0|Public domain", lic):
            raise ValueError(f"Unrecognised artwork licence for {rel_key}: {lic}")
    return verified


class Media:
    def __init__(self, dist, builder):
        self.directory = dist / "v1" / "media"
        self.directory.mkdir(parents=True)
        self.builder = builder
        self.emoji_urls = {}
        self.portrait_cache = {}
        self.asset_cache = {}
        self.artwork_attribution = read_artwork_attribution()
        self.used_photos = {}
        self.emoji_files = {f.stem: f for f in (builder / "assets/emoji").glob("*.png")}
        self.emoji_files.update({f.stem: f for f in (ROOT / "assets/emoji").glob("*.png")})

    def store(self, name, data):
        p = Path(name)
        digest = hashlib.sha256(data).hexdigest()[:16]
        target = self.directory / f"{p.stem}-{digest}{p.suffix.lower()}"
        if not target.exists():
            target.write_bytes(data)
        return "media/" + target.name

    def static_asset(self, folder, filename, *, check_attribution=False):
        key = (folder, filename)
        if key not in self.asset_cache:
            path = ROOT / "assets" / folder / filename
            if not path.is_file():
                raise ValueError(f"Missing static asset: {path}")
            raw = path.read_bytes()
            if check_attribution:
                attr_key = f"{folder}/{filename}"
                entry = self.artwork_attribution.get(attr_key)
                if not entry:
                    raise ValueError(f"Missing attribution entry for {attr_key}")
                digest = hashlib.sha256(raw).hexdigest()
                if digest != entry.get("sha256"):
                    raise ValueError(f"Attribution hash mismatch for {attr_key}")
                self.used_photos[attr_key] = entry
            self.asset_cache[key] = self.store(filename, raw)
        return self.asset_cache[key]

    def artwork(self, filename):
        return self.static_asset("artwork", filename, check_attribution=True)

    def medallion(self, filename):
        return self.static_asset("medallions", filename, check_attribution=True)

    def decoration(self, filename):
        return self.static_asset("decorations", filename)

    def font(self, filename):
        return self.static_asset("fonts", filename)

    def audio_asset(self, filename):
        return self.static_asset("audio", filename)

    def photo_credit_line(self, folder, filename):
        entry = self.artwork_attribution[f"{folder}/{filename}"]
        return f"Photo: {entry['credit_name']}, {entry['license']}, via Wikimedia Commons"

    def emoji_asset(self, code):
        if code not in self.emoji_urls:
            self.emoji_urls[code] = self.store("twemoji-" + code + ".png", self.emoji_files[code].read_bytes())
        return self.emoji_urls[code]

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
        return ["../" + self.emoji_asset(code) for code in codes]

    def portrait(self, folder, credit, *, include_focus=True):
        cache_key = (folder, credit["name"], include_focus)
        if cache_key in self.portrait_cache:
            return dict(self.portrait_cache[cache_key])
        result = {}
        pair_size = None
        computed_focus = None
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
                    if role == "cutout" and include_focus:
                        computed_focus = compute_portrait_focus(im)
                im.thumbnail((1120, 1120), Image.Resampling.LANCZOS)
                result[role] = "../" + self.store(source.stem + ".webp", webp(im, lossless=role == "silhouette"))
        result["credit"] = credit["creditLine"]
        if computed_focus is not None:
            result["focus"] = computed_focus
        self.portrait_cache[cache_key] = result
        return dict(result)


def photo_lines(c):
    return [c["creditLine"], "Source: " + c["source_url"],
            c["license"] + ": " + c["license_url"],
            "Photo resized and converted to WebP. Cropped cut-out and silhouette share the source licence."]


def choose_medallion_file(src, default_medallion):
    """Select the best matching photographic medallion WebP for a question slide."""
    for kw in src.get("iconKeywords") or ():
        filename = KEYWORD_TO_MEDALLION.get(kw.lower())
        if filename:
            return filename
    movie = src.get("movie")
    if movie and movie in MOVIE_TO_MEDALLION:
        return MOVIE_TO_MEDALLION[movie]
    return default_medallion


def make_question(src, media, folder, stars, id_prefix="q", *, showcase=False, default_medallion=None):
    number = src["n"]
    q = {"id": f"{id_prefix}{number:02d}"}
    kind = src["type"]
    if kind == "mc":
        prompt = text(src["question"])
        if src["round"] == "who":
            prompt = prompt.removeprefix('"').removesuffix('"')
        q.update(type="multiple_choice", round=ROUNDS[src["round"]], prompt=prompt,
                 options=text(src["options"]), answer=src["answerIndex"])
    elif kind == "tf":
        q.update(type="true_false", statement=text(src["statement"]), answer=src["answer"])
        if showcase:
            q["questionSeconds"] = 20
            q["answerSeconds"] = 20
    elif kind == "line":
        q.update(type="finish_the_line", line=text(src["line"]), answer=text(src["answer"]),
                 fullLine=text(src["fullLine"]), speaker=text(src["character"]))
    elif kind == "anagram":
        title = src["movie"]
        q.update(type="mixed_up_title", title=title, hint=text(src["hint"]))
        if showcase:
            if title in AUTHORED_SCRAMBLES:
                q["scrambled"] = validate_scramble(title, AUTHORED_SCRAMBLES[title])
            q["questionSeconds"] = 35
            q["answerSeconds"] = 25
    elif kind == "emoji":
        q.update(type="emoji", emoji=src["emoji"], images=media.emoji(src["emoji"]),
                 answer=src["movie"], credits=[TWEMOJI])
    elif kind == "star":
        c = stars[src["name"]]
        movie, reveal = STAR_REVEALS.get(src["name"], (src.get("movie"), None))
        q.update(type="mystery_star", name=src["name"], clues=text(src["clues"]),
                 reveal=reveal or text(src["revealLine"]),
                 portrait=media.portrait(folder, c, include_focus=True),
                 credits=photo_lines(c))
        if movie:
            q["movie"] = movie
        if showcase:
            q["questionSeconds"] = 35
            q["answerSeconds"] = 25
    else:
        raise ValueError(f"Unknown deck question type {kind}")

    if showcase and kind in ("mc", "tf", "line") and default_medallion:
        filename = choose_medallion_file(src, default_medallion)
        q["image"] = "../" + media.medallion(filename)
        q.setdefault("credits", []).append(media.photo_credit_line("medallions", filename))

    if "movie" in src:
        q["movie"] = src["movie"]
    if "funFact" in src:
        fact = src["funFact"]
        if src.get("name") == "Tom Hanks" and "—" in fact:
            fact = "He first voiced Woody in Toy Story in 1995."
        q["funFact"] = text(fact)
    q.setdefault("credits", []).insert(0, "Question adapted from the family movie-night deck.")
    return q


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
        if not re.fullmatch(r"CC (BY|BY-SA) (1|2|2\.5|3|4)(\.0)?|CC0 1\.0|Public domain", c["license"]):
            raise ValueError(f"Unrecognised portrait licence for {c['name']}: {c['license']}")
        c["creditLine"] = f"Photo: {c['author']}, {c['license']}, via Wikimedia Commons"
        result[c["name"]] = c
    return result


def pack_credits(questions, stars_by_name, *, theme=None, audio_ids=()):
    credits = [
        TWEMOJI,
        "Covers, backgrounds and question photos: Wikimedia Commons contributors (CC0 / Public domain / CC BY / CC BY-SA). "
        "Full sources and licences: https://northern-reel.tinkernorth.com/CREDITS.md",
        "Portraits have been resized, cropped, cut out and converted to WebP. Each derivative keeps its source licence.",
    ]
    if theme == "halloween":
        credits.append(LUCIDE_CREDIT)
        credits.append("Slide fonts: Cinzel & Plus Jakarta Sans (SIL Open Font License 1.1).")
    elif theme == "christmas":
        credits.append(LUCIDE_CREDIT)
        credits.append("Slide fonts: Playfair Display & Nunito (SIL Open Font License 1.1).")
    for track_id in audio_ids:
        spec = AUDIO_BY_ID.get(track_id)
        if spec:
            credits.append(audio_attribution(spec))

    star_questions = [q for q in questions if q["type"] == "mystery_star"]
    if len(credits) + len(star_questions) * 3 <= 50:
        for q in star_questions:
            c = stars_by_name[q["name"]]
            credits.extend([q["name"] + ". " + c["creditLine"], c["source_url"], c["license_url"]])
    else:
        credits.append("Full source and licence URLs for all portraits: https://northern-reel.tinkernorth.com/CREDITS.md")
        for q in star_questions:
            c = stars_by_name[q["name"]]
            credits.append(q["name"] + ". " + c["creditLine"])
    return credits[:50]


def load_source_deck(source_name, asset_folder, builder, media, id_prefix="q", *, showcase=False, default_medallion=None):
    folder = builder / "assets" / asset_folder
    spec_dir = builder / "specs" if (builder / "specs").is_dir() else builder / "spec"
    deck = document(spec_dir / (source_name + ".json"))
    stars = read_stars(folder)
    questions = [
        make_question(q, media, folder, stars, id_prefix=id_prefix, showcase=showcase, default_medallion=default_medallion)
        for q in deck["questions"]
    ]
    if len({q["id"] for q in questions}) != len(questions) or len(questions) != deck["meta"]["count"]:
        raise ValueError(f"Question count or duplicate ID in {source_name}")
    return questions, stars


def write_pack(
    pack_id,
    title,
    description,
    questions,
    stars_by_name,
    cover,
    dist,
    *,
    theme=None,
    audio=None,
    audio_playlist=None,
    question_seconds=None,
    answer_seconds=None,
):
    pack = {
        "schemaVersion": 1,
        "id": pack_id,
        "title": title,
    }
    if question_seconds is not None:
        pack["questionSeconds"] = question_seconds
    if answer_seconds is not None:
        pack["answerSeconds"] = answer_seconds
    if theme:
        pack["theme"] = theme
    if audio:
        pack["audio"] = audio
    if audio_playlist:
        pack["audioPlaylist"] = list(audio_playlist)
    credit_audio_ids = list(audio_playlist) if audio_playlist else ([audio] if audio else [])
    pack["credits"] = pack_credits(questions, stars_by_name, theme=theme, audio_ids=credit_audio_ids)
    pack["questions"] = questions

    url = "packs/" + pack_id + ".json"
    write_json(dist / "v1" / url, pack)
    entry = {
        "id": pack_id,
        "title": title,
        "description": description,
        "url": url,
        "questionCount": len(questions),
        "language": "en",
        "audience": "Ages 6 to 12",
        "cover": cover,
        "updated": PACK_UPDATED,
        "minAppVersion": PACK_MIN_APP_VERSION,
    }
    if theme:
        entry["theme"] = theme
    if audio:
        entry["audio"] = audio
    if audio_playlist:
        entry["audioPlaylist"] = list(audio_playlist)
    return entry


def round_backgrounds(default_bg, stage_bg, spotlight_bg, answer_bg):
    return {
        "default": default_bg,
        "question": default_bg,
        "answer": answer_bg,
        "who_said_it": stage_bg,
        "finish_the_line": stage_bg,
        "mixed_up_title": spotlight_bg,
        "emoji": spotlight_bg,
        "mystery_star": spotlight_bg,
    }


def build_themes(media):
    halloween_decs = [
        media.decoration("dec-halloween-moon.png"),
        media.decoration("dec-halloween-flame.png"),
        media.decoration("dec-halloween-sparkles.png"),
    ]
    christmas_decs = [
        media.decoration("dec-christmas-snowflake.png"),
        media.decoration("dec-christmas-tree.png"),
        media.decoration("dec-christmas-sparkles.png"),
    ]

    h_default = media.artwork("halloween-bg-default.webp")
    h_stage = media.artwork("halloween-bg-stage.webp")
    h_spotlight = media.artwork("halloween-bg-spotlight.webp")
    h_answer = media.artwork("halloween-bg-answer.webp")

    c_default = media.artwork("christmas-bg-default.webp")
    c_stage = media.artwork("christmas-bg-stage.webp")
    c_spotlight = media.artwork("christmas-bg-spotlight.webp")
    c_answer = media.artwork("christmas-bg-answer.webp")

    return [
        {
            "id": "halloween",
            "name": "Halloween Night",
            "colors": {
                "background": "#1D1529",
                "backgroundGradientEnd": "#2B203D",
                "surface": "#261C36",
                "surfaceStroke": "#42325C",
                "onBackground": "#F2EEF7",
                "onSurface": "#F2EEF7",
                "muted": "#B5A6C9",
                "accent": "#DE9666",
                "onAccent": "#1D1529",
                "correct": "#82BA9B",
                "onCorrect": "#1D1529",
                "incorrect": "#D4747D",
                "onIncorrect": "#1D1529",
                "options": ["#DE9666", "#A785C9", "#82BA9B", "#DFC278"],
                "timerQuestion": "#DE9666",
                "timerAnswer": "#82BA9B",
                "timerTrack": "#322547",
                "silhouette": "#1D1529",
                "silhouetteBackdrop": "#DE9666",
                "rounds": {
                    "standard": "#DE9666",
                    "odd_one_out": "#B48FD4",
                    "where_in_the_world": "#82BA9B",
                    "who_said_it": "#7FAEC9",
                    "true_false": "#D6818F",
                    "finish_the_line": "#DDD1EB",
                    "mixed_up_title": "#A3BA78",
                    "emoji": "#DFC278",
                    "mystery_star": "#D4747D",
                },
            },
            "glowAlpha": 0.24,
            "fonts": {
                "display": media.font("Cinzel-Bold.ttf"),
                "body": media.font("PlusJakartaSans-SemiBold.ttf"),
            },
            "backgrounds": round_backgrounds(h_default, h_stage, h_spotlight, h_answer),
            "decorations": halloween_decs,
        },
        {
            "id": "christmas",
            "name": "Christmas Night",
            "colors": {
                "background": "#0E1F1B",
                "backgroundGradientEnd": "#17312B",
                "surface": "#152B26",
                "surfaceStroke": "#2A4E46",
                "onBackground": "#F1F6F3",
                "onSurface": "#F1F6F3",
                "muted": "#A7C2BA",
                "accent": "#E4B865",
                "onAccent": "#0E1F1B",
                "correct": "#7CD4A0",
                "onCorrect": "#0E1F1B",
                "incorrect": "#DF6E75",
                "onIncorrect": "#0E1F1B",
                "options": ["#DF6E75", "#6FAFE0", "#7CD4A0", "#E4B865"],
                "timerQuestion": "#E4B865",
                "timerAnswer": "#7CD4A0",
                "timerTrack": "#24443C",
                "silhouette": "#0E1F1B",
                "silhouetteBackdrop": "#E4B865",
                "rounds": {
                    "standard": "#E4B865",
                    "odd_one_out": "#6FAFE0",
                    "where_in_the_world": "#7CD4A0",
                    "who_said_it": "#92C5EB",
                    "true_false": "#DF6E75",
                    "finish_the_line": "#DDECE7",
                    "mixed_up_title": "#A8CF8E",
                    "emoji": "#E4B865",
                    "mystery_star": "#DF6E75",
                },
            },
            "glowAlpha": 0.22,
            "fonts": {
                "display": media.font("PlayfairDisplay-Bold.ttf"),
                "body": media.font("Nunito-SemiBold.ttf"),
            },
            "backgrounds": round_backgrounds(c_default, c_stage, c_spotlight, c_answer),
            "decorations": christmas_decs,
        },
    ]


def build_audio(media):
    return [
        {
            "id": spec["id"],
            "title": spec["title"],
            "artist": spec["artist"],
            "url": media.audio_asset(spec["filename"]),
            "license": "CC BY 4.0",
            "attribution": audio_attribution(spec),
            "gainDb": spec["gainDb"],
        }
        for spec in AUDIO_TRACK_SPECS
    ]


def make_credits(source_sections, media):
    lines = [
        "# Content credits",
        "",
        "The movie-night packs are adapted from family movie-night trivia decks. "
        "Question text, film titles and quotations identify the films and performers discussed.",
        "",
        "## Mystery star photographs",
        "",
        "Each source link identifies the photographer, source file and applicable licence. "
        "The hosted original is resized and encoded as WebP. The cut-out and silhouette are cropped "
        "derivatives with the background removed. Each derivative is offered under the same licence "
        "as the photograph. Copyright licences cover the images. The people depicted may have "
        "separate personality or publicity rights.",
        "",
    ]
    for section_title, stars, questions in source_sections:
        lines.extend(["### " + section_title, ""])
        for q in questions:
            if q["type"] != "mystery_star":
                continue
            c = stars[q["name"]]
            lines += [
                f"- **{q['name']}** ({q['id']}). {c['author']}. [{c['source_file']}](<{c['source_url']}>). "
                f"[{c['license']}](<{c['license_url']}>).",
            ]
        lines.append("")

    lines += [
        "## Pack covers, slide backgrounds and question medallions",
        "",
        "All pack covers, slide backgrounds and circular question medallions are open-source photographs "
        "from Wikimedia Commons, cropped, resized and encoded to WebP. Each derivative keeps its source licence.",
        "",
    ]
    for role_label, role_key in (
        ("### Pack covers", "cover"),
        ("### Slide backgrounds", "background"),
        ("### Question medallions", "medallion"),
    ):
        entries = [(k, v) for k, v in sorted(media.used_photos.items()) if v.get("role") == role_key]
        if not entries:
            continue
        lines.extend([role_label, ""])
        for rel_key, item in entries:
            name = Path(rel_key).stem
            lines.append(
                f"- **{name}**. {item['credit_name']}. [{item['source_title']}](<{item['source_url']}>). "
                f"[{item['license']}](<{item['license_url']}>)."
            )
        lines.append("")

    lines += [
        "## Corner theme emblems",
        "",
        "Corner slide decorations (`moon-star`, `flame`, `sparkles`, `snowflake`, `tree-pine`) are rendered "
        "from [Lucide Icons](https://lucide.dev/) under the [ISC licence](licenses/Lucide-ISC.txt).",
        "",
        "## Emoji clues",
        "",
        "Twemoji artwork by Twitter, Inc. and other contributors is used under "
        "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The artwork was rendered as PNGs "
        "for emoji movie-guessing clues under CC BY 4.0.",
        "",
        "The following source files supply the Twemoji artwork used in emoji rounds. "
        "[Twemoji artwork and notices](https://github.com/jdecked/twemoji/tree/v15.1.0).",
        "",
    ]
    for code in sorted(media.emoji_urls.keys()):
        glyph = "".join(chr(int(cp, 16)) for cp in code.split("-"))
        lines.append(f"- {glyph} [{code}](https://github.com/jdecked/twemoji/blob/v15.1.0/assets/svg/{code}.svg)")

    lines += [
        "",
        "## Music, fonts and colours",
        "",
        "The default track is built into the Android app. “Sneaky Snitch” by Kevin MacLeod "
        "([incompetech.com](https://incompetech.com/music/royalty-free/)) is licensed under "
        "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The bundled track is trimmed, normalised and looped.",
        "",
        "The themed pack playlists play Kevin MacLeod recordings "
        "([incompetech.com](https://incompetech.com/music/royalty-free/)) under "
        "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), loudness-normalised and encoded to Ogg Vorbis:",
        "",
        "- **Halloween movie night playlist**: “Mischief Maker”, “Hall of the Mountain King”, and “Ghost Dance”.",
        "- **Christmas movie night playlist**: “Dance of the Sugar Plum Fairy”, “Deck the Halls B”, and “Jingle Bells Calm”.",
        "",
        "Slide theme fonts use Cinzel, Plus Jakarta Sans, Playfair Display and Nunito "
        "(all SIL Open Font License 1.1). The website uses Inter Regular and Bold by The Inter Project Authors "
        "(SIL Open Font License 1.1) and the Nord palette by Sven Greb (MIT). "
        "The served site includes the original notices in its licenses directory.",
        "",
    ]
    return "\n".join(lines)


def interleave_full_pack(source_lists, offsets):
    lengths = {len(items) for items in source_lists}
    if len(lengths) != 1:
        raise ValueError("All source decks for the full pack must have equal length")
    size = next(iter(lengths))
    combined = []
    for index in range(size):
        for items, offset in zip(source_lists, offsets):
            combined.append(items[(index + offset) % size])
    return combined


def build(android, builder, dist):
    media = Media(dist, builder)

    # Load all three source decks for the combined full pack and credits.
    full_source_lists = []
    all_stars = {}
    credit_sections = []
    for source_name, asset_folder, prefix, section_title in SOURCE_DECKS:
        qs, stars = load_source_deck(source_name, asset_folder, builder, media, id_prefix=prefix)
        full_source_lists.append(qs)
        all_stars.update(stars)
        credit_sections.append((section_title, stars, qs))

    full_questions = interleave_full_pack(full_source_lists, FULL_PACK["offsets"])
    full_cover = media.artwork(FULL_PACK["cover_artwork"])
    full_entry = write_pack(
        FULL_PACK["id"],
        FULL_PACK["title"],
        FULL_PACK["description"],
        full_questions,
        all_stars,
        full_cover,
        dist,
    )

    pack_entries = [full_entry]
    for spec in THEMED_PACKS:
        qs, stars = load_source_deck(
            spec["source"],
            spec["assets"],
            builder,
            media,
            id_prefix="q",
            showcase=spec.get("showcase", False),
            default_medallion=spec.get("default_medallion"),
        )
        cover = media.artwork(spec["cover_artwork"])
        entry = write_pack(
            spec["id"],
            spec["title"],
            spec["description"],
            qs,
            stars,
            cover,
            dist,
            theme=spec.get("theme"),
            audio=spec.get("audio"),
            audio_playlist=spec.get("audio_playlist"),
            question_seconds=spec.get("question_seconds"),
            answer_seconds=spec.get("answer_seconds"),
        )
        pack_entries.append(entry)

    catalog = {
        "schemaVersion": 1,
        "defaults": {
            "theme": "tinkernorth",
            "audio": "sneaky-snitch",
        },
        "packs": pack_entries,
        "themes": build_themes(media),
        "audio": build_audio(media),
    }

    write_json(dist / "v1/catalog.json", catalog)
    (dist / "CREDITS.md").write_text(make_credits(credit_sections, media), encoding="utf-8")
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
        build(args.android_root.resolve(), args.builder_root.resolve(), stage)
        try:
            add_translated_packs(stage)
        except (OSError, ValueError, KeyError) as e:
            parser.error(str(e))
        catalog = document(stage / "v1/catalog.json")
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
        finally:
            lock.rmdir()
    if out == ROOT / "dist":
        (ROOT / "CREDITS.md").write_text((out / "CREDITS.md").read_text(encoding="utf-8"), encoding="utf-8")
    total = sum(pack["questionCount"] for pack in catalog["packs"])
    print(f"Wrote {len(catalog['packs'])} packs ({total} questions) to {out}")


if __name__ == "__main__":
    main()
