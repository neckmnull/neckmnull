import re
import unittest
import xml.etree.ElementTree as ElementTree

from null_page import MAX_CHARS, blocks, draw, literal, load_icons

USER = {"login": "neckmnull", "name": None, "company": None, "location": None, "bio": None, "public_repos": 4,
        "followers": 0, "created_at": "2026-01-20T12:43:04Z", "hireable": None}


def user(**changes):
    return {**USER, **changes}


def page(**changes):
    return draw(user(**changes), load_icons())


class ProfileTest(unittest.TestCase):
    def test_the_page_shows_the_real_values(self):
        svg = page()
        ElementTree.fromstring(svg)
        for words in ('"neckmnull"', "2026-01-20T12:43:04Z", "it's in the name.".replace("'", "'"), "on purpose.", "open one: Lecturial 2.",
                      "be the first. no pressure.", "this one you can change.", 'class="cursor"'):
            self.assertIn(words, svg)

    def test_comments_follow_the_numbers(self):
        self.assertIn("be the first.", page(followers=0))
        self.assertNotIn("be the first.", page(followers=3))
        self.assertIn("thank you.", page(followers=3))
        self.assertIn("yes. write to me.", page(hireable=True))
        self.assertNotIn("this one you can change.", page(hireable=True))

    def test_every_line_fits_the_page(self):
        long = "x" * 200
        for changed in (user(), user(bio=long, company=long, location=long, name=long)):
            for notes, lines in blocks(changed):
                for note in notes:
                    self.assertLessEqual(len(f"  // {note}"), MAX_CHARS)
                for key, value in lines:
                    self.assertLessEqual(sum(map(len, literal(key, value))), MAX_CHARS, key)

    def test_a_bio_cannot_break_out_of_the_page(self):
        svg = page(bio='</text><script>alert(1)</script>&')
        ElementTree.fromstring(svg)
        self.assertNotIn("<script", svg)

    def test_a_cut_value_stays_a_quoted_string(self):
        _, shown, _ = literal("bio", "Software Engineer · Systems Thinker · Polyglot Explorer")
        self.assertTrue(shown.startswith('"') and shown.endswith('…"'))

    def test_the_sixteen_icons_are_plain_paths(self):
        icons = load_icons()
        self.assertEqual(16, len(icons))
        for path in icons:
            self.assertRegex(path, r"^[MmLlHhVvCcSsQqTtAaZz0-9 ,.\-]+$")


if __name__ == "__main__":
    unittest.main()
