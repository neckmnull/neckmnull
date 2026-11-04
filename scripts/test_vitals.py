import re
import unittest
import xml.etree.ElementTree as ElementTree
from datetime import date, timedelta

from vitals import (QRS, TW, TX, BASE1, beats_lately, draw, has_rhythm, head_track, heart_flashes, longest_flatline,
                    sweep_times, timeline, trace)

START = date(2025, 11, 2)
YEAR = [START + timedelta(days=n) for n in range(368)]
REAL = {"2026-01-20": 1, "2026-09-04": 7, "2026-09-19": 3, "2026-10-05": 3, "2026-10-10": 3, "2026-10-11": 5, "2026-10-19": 7,
        "2026-10-20": 2, "2026-10-22": 11, "2026-10-24": 4, "2026-10-29": 2, "2026-10-30": 1, "2026-11-02": 3, "2026-11-03": 4}
RELEASES = [date(2026, 10, 10), date(2026, 11, 3)]


def calendar(counts):
    return [(day, counts.get(day.isoformat(), 0)) for day in YEAR]


def rising(numbers):
    return all(a < b for a, b in zip(numbers, numbers[1:]))


class VitalsTest(unittest.TestCase):
    def test_the_flatline_is_counted_from_the_account_on(self):
        self.assertEqual((227, date(2026, 1, 20), date(2026, 9, 4)), longest_flatline(calendar(REAL), date(2026, 1, 20)))
        self.assertEqual(0, longest_flatline(calendar({"2026-11-04": 1}), date(2026, 11, 4))[0])
        self.assertEqual(367, longest_flatline(calendar({}), date(2020, 1, 1))[0])

    def test_the_monitor_reads_the_last_week(self):
        days = calendar(REAL)
        self.assertEqual(10, beats_lately(days))  # Oct 29 to Nov 4
        self.assertTrue(has_rhythm(days))
        self.assertFalse(has_rhythm(calendar({"2026-01-20": 5})))

    def test_the_timeline_fills_the_screen_and_makes_room_for_beats(self):
        days = calendar(REAL)
        spans = timeline(days, {date(2026, 10, 22)})
        self.assertAlmostEqual(TX, spans[YEAR[0]][0])
        self.assertAlmostEqual(TX + TW, spans[YEAR[-1]][1])
        beat, quiet = spans[date(2026, 10, 22)], spans[date(2026, 10, 23)]
        self.assertGreater(beat[1] - beat[0], 5 * (quiet[1] - quiet[0]))

    def test_animation_keys_keep_rising_or_browsers_drop_them(self):
        for counts in (REAL, {day.isoformat(): 1 + day.day % 9 for day in YEAR}):
            days = calendar(counts)
            active = {d for d, c in days if c}
            spans = timeline(days, active)
            points = trace(days, spans, BASE1, {d: 40 for d in active}, QRS, YEAR[0])
            times = sweep_times([x for x, _ in head_track(points)])
            self.assertTrue(rising(times))
            self.assertTrue(0 <= times[0] and times[-1] < 1)
            keys, values = heart_flashes(sweep_times([spans[d][0] for d in sorted(active)]))
            self.assertTrue(rising([float(k) for k in keys.split(";")]))
            self.assertEqual(len(keys.split(";")), len(values.split(";")))

    def test_the_real_year_tells_its_story(self):
        svg = draw("neckmnull", calendar(REAL), date(2026, 1, 20), RELEASES)
        ElementTree.fromstring(svg)
        for words in ("ASYSTOLE · 227 DAYS", "CLEAR!", "SINUS RHYTHM", "LEADS OFF", "no patient", "admitted Jan 20", "11 on Oct 22", "NAME null"):
            self.assertIn(words, svg)

    def test_a_year_gone_quiet_sounds_the_alarm_even_without_animation(self):
        svg = draw("neckmnull", calendar({"2026-01-20": 3}), date(2026, 1, 20))
        self.assertRegex(svg, r'<g opacity="1"><rect[^>]*fill="#F85149"')
        self.assertRegex(svg, r'<g opacity="0">.*SINUS RHYTHM')

    def test_any_year_gives_a_valid_monitor(self):
        busy = {day.isoformat(): 3 + day.day % 9 for day in YEAR}
        for counts, created in (({}, date(2020, 1, 1)), ({"2026-05-05": 1}, date(2026, 5, 5)), (busy, date(2020, 1, 1))):
            svg = draw("a&b", calendar(counts), created, [date(2026, 5, 5)])
            ElementTree.fromstring(svg)
            self.assertFalse(re.search(r"nan|None", svg))


if __name__ == "__main__":
    unittest.main()
