import json
import tempfile
import unittest
from pathlib import Path

from localize_packs import MANIFEST, SOURCE_CREDIT, apply, file_manifest, read_json, write_json

ENGLISH_PACK = {
    "schemaVersion": 1,
    "id": "movies",
    "title": "Movies",
    "questions": [
        {
            "id": "q1",
            "type": "multiple_choice",
            "round": "standard",
            "prompt": "Which toy cowboy is Woody?",
            "options": ["A", "B", "C", "D"],
            "answer": 2,
            "movie": "Toy Story",
            "funFact": "Fact.",
            "credits": [SOURCE_CREDIT, "Photo: someone, CC0"],
        },
        {
            "id": "q2",
            "type": "finish_the_line",
            "line": "To infinity and ____",
            "answer": "beyond",
            "fullLine": "To infinity and beyond",
            "speaker": "Buzz",
            "movie": "Toy Story",
            "funFact": "Fact.",
            "credits": [SOURCE_CREDIT],
        },
        {
            "id": "q3",
            "type": "mixed_up_title",
            "title": "UP",
            "scrambled": "PU",
            "hint": "Balloons",
            "movie": "UP",
            "funFact": "Fact.",
            "credits": [SOURCE_CREDIT],
        },
    ],
}
CATALOG = {
    "schemaVersion": 1,
    "packs": [
        {
            "id": "movies",
            "title": "Movies",
            "description": "All of them.",
            "url": "packs/movies.json",
            "questionCount": 3,
            "language": "en",
            "audience": "Ages 6 to 12",
            "cover": "media/cover-0123456789abcdef.webp",
            "updated": "2026-12-19",
            "minAppVersion": "0.0.0",
        }
    ],
}
MOVIES = {"toy story": "토이 스토리", "up": "업"}
QUESTIONS = [
    {
        "type": "multiple_choice",
        "movie": "Toy Story",
        "en": "Which toy cowboy is Woody?",
        "fields": {"prompt": "카우보이 장난감은?", "options": ["가", "나", "다", "라"], "funFact": "사실."},
    },
    {
        "type": "finish_the_line",
        "movie": "Toy Story",
        "en": "To infinity and ____",
        "fields": {
            "line": "무한한 공간을 넘어 ____",
            "answer": "저 너머로",
            "fullLine": "무한한 공간을 넘어 저 너머로",
            "speaker": "버즈",
            "funFact": "사실.",
        },
    },
    {
        "type": "mixed_up_title",
        "movie": "UP",
        "en": "UP",
        "fields": {"title": "업다운", "hint": "풍선", "funFact": "사실."},
    },
]


def make_bundle(root, questions=QUESTIONS):
    dist = root / "dist"
    (dist / "v1/media").mkdir(parents=True)
    (dist / "v1/media/cover-0123456789abcdef.webp").write_bytes(b"cover bytes")
    write_json(dist / "v1/catalog.json", CATALOG)
    write_json(dist / "v1/packs/movies.json", ENGLISH_PACK)
    localizations = root / "localizations"
    write_json(localizations / "ko/movies.json", MOVIES)
    write_json(localizations / "ko/questions.json", {"questions": questions})
    write_json(
        localizations / "ko/catalog.json",
        {
            "updated": "2026-12-22",
            "questionCredit": "한국어 크레딧.",
            "packs": {"movies": {"title": "영화", "description": "전부.", "audience": "만 6~12세"}},
        },
    )
    write_json(dist / MANIFEST, file_manifest(dist))
    return dist, localizations


class LocalizePacksTest(unittest.TestCase):
    def test_adds_a_translated_pack_beside_the_english_one(self):
        with tempfile.TemporaryDirectory() as temp:
            dist, localizations = make_bundle(Path(temp))
            apply(dist, localizations)
            catalog = read_json(dist / "v1/catalog.json")
            self.assertEqual(["movies", "movies-ko"], [entry["id"] for entry in catalog["packs"]])
            sibling = catalog["packs"][1]
            self.assertEqual(("ko", "packs/movies-ko.json", 3), (sibling["language"], sibling["url"], sibling["questionCount"]))
            self.assertEqual("2026-12-22", sibling["updated"])
            self.assertEqual("media/cover-ko-0123456789abcdef.webp", sibling["cover"])
            self.assertNotEqual(catalog["packs"][0]["cover"], sibling["cover"])
            self.assertEqual(b"cover bytes", (dist / "v1" / sibling["cover"]).read_bytes())
            pack = read_json(dist / "v1/packs/movies-ko.json")
            self.assertEqual(("movies-ko", "영화"), (pack["id"], pack["title"]))
            first, _, third = pack["questions"]
            self.assertEqual(2, first["answer"])
            self.assertEqual("토이 스토리", first["movie"])
            self.assertEqual(["한국어 크레딧.", "Photo: someone, CC0"], first["credits"])
            self.assertNotIn("scrambled", third)
            self.assertEqual("PU", ENGLISH_PACK["questions"][2]["scrambled"])
            self.assertEqual(read_json(dist / MANIFEST), file_manifest(dist))

    def test_applying_twice_changes_nothing(self):
        with tempfile.TemporaryDirectory() as temp:
            dist, localizations = make_bundle(Path(temp))
            apply(dist, localizations)
            first = file_manifest(dist)
            apply(dist, localizations)
            self.assertEqual(first, file_manifest(dist))

    def test_a_question_without_a_current_translation_fails_the_build(self):
        with tempfile.TemporaryDirectory() as temp:
            stale = [dict(QUESTIONS[0], en="Which toy cowboy was Woody?")] + QUESTIONS[1:]
            dist, localizations = make_bundle(Path(temp), stale)
            with self.assertRaisesRegex(ValueError, "no translation for"):
                apply(dist, localizations)
            self.assertFalse((dist / "v1/packs/movies-ko.json").exists())

    def test_a_blank_that_does_not_fit_its_answer_fails_the_build(self):
        with tempfile.TemporaryDirectory() as temp:
            broken = json.loads(json.dumps(QUESTIONS))
            broken[1]["fields"]["fullLine"] = "무한한 공간을 넘어 다른 곳으로"
            dist, localizations = make_bundle(Path(temp), broken)
            with self.assertRaisesRegex(ValueError, "fullLine is not line with the blank filled"):
                apply(dist, localizations)


if __name__ == "__main__":
    unittest.main()
