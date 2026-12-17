import unittest

import model


class DayTest(unittest.TestCase):
    def setUp(self):
        self.hour = 60
        self.early = 14 * self.hour
        self.middle = 15 * self.hour
        self.edge = 16 * self.hour
        self.later = 17 * self.hour
        self.limit = 18 * self.hour
        self.day_end = 1440
        self.first = "moss"
        self.second = "fern"

    def test_bath_white_blocks_red(self):
        white = [(self.early, self.edge)]
        result = model.bath(self.middle, self.later, white)
        self.assertEqual(result, "bath_busy")

    def test_bath_touching(self):
        white = [(self.early, self.edge)]
        self.assertEqual(model.bath(self.edge, self.later, white), "ok")
        self.assertEqual(model.bath(self.hour, self.early, white), "ok")

    def test_bath_minute_overlap(self):
        white = [(self.early, self.edge)]
        before = self.edge - 1
        after = self.early + 1
        self.assertEqual(model.bath(before, self.later, white), "bath_busy")
        self.assertEqual(model.bath(self.hour, after, white), "bath_busy")

    def test_bath_second_slot(self):
        busy = [(0, self.hour), (self.early, self.edge)]
        self.assertEqual(model.bath(self.middle, self.later, busy), "bath_busy")

    def test_bath_free_gap(self):
        busy = [(0, self.early), (self.edge, self.day_end)]
        self.assertEqual(model.bath(self.early, self.edge, busy), "ok")

    def test_bath_bad_request(self):
        outside = self.day_end + 1
        pairs = [
            (self.early, self.early),
            (self.edge, self.early),
            (-1, self.hour),
            (self.edge, outside),
        ]
        for start, end in pairs:
            with self.subTest(start=start, end=end):
                self.assertEqual(model.bath(start, end, []), "invalid")

    def test_bath_bad_busy(self):
        outside = self.day_end + 1
        pairs = [
            (self.later, self.later),
            (self.later, self.edge),
            (-1, self.hour),
            (self.edge, outside),
        ]
        for bad in pairs:
            with self.subTest(bad=bad):
                busy = [(self.early, self.edge), bad]
                result = model.bath(self.middle, self.later, busy)
                self.assertEqual(result, "invalid")

    def test_bath_day_edges(self):
        self.assertEqual(model.bath(0, self.day_end, []), "ok")
        last = self.day_end - 1
        self.assertEqual(model.bath(last, self.day_end, []), "ok")
        busy = [(0, self.day_end)]
        self.assertEqual(model.bath(self.early, self.edge, busy), "bath_busy")

    def test_cleaner_shared(self):
        white = [(self.early, self.edge, self.first)]
        result = model.cleaning(
            self.middle, self.later, self.limit, self.first, white
        )
        self.assertEqual(result, "cleaner_busy")

    def test_cleaner_alternative(self):
        white = [(self.early, self.edge, self.first)]
        same = model.cleaning(
            self.middle, self.later, self.limit, self.first, white
        )
        other = model.cleaning(
            self.middle, self.later, self.limit, self.second, white
        )
        self.assertEqual(same, "cleaner_busy")
        self.assertEqual(other, "ok")

    def test_cleaner_touching(self):
        white = [(self.early, self.edge, self.first)]
        after = model.cleaning(
            self.edge, self.later, self.limit, self.first, white
        )
        before = model.cleaning(
            self.hour, self.early, self.limit, self.first, white
        )
        self.assertEqual(after, "ok")
        self.assertEqual(before, "ok")

    def test_cleaner_minute_overlap(self):
        white = [(self.early, self.edge, self.first)]
        before = self.edge - 1
        after = self.early + 1
        result = model.cleaning(
            before, self.later, self.limit, self.first, white
        )
        self.assertEqual(result, "cleaner_busy")
        result = model.cleaning(
            self.hour, after, self.limit, self.first, white
        )
        self.assertEqual(result, "cleaner_busy")

    def test_cleaner_second_slot(self):
        busy = [
            (0, self.hour, self.second),
            (self.early, self.edge, self.first),
        ]
        result = model.cleaning(
            self.middle, self.later, self.limit, self.first, busy
        )
        self.assertEqual(result, "cleaner_busy")

    def test_cleaning_at_check_in(self):
        result = model.cleaning(
            self.early, self.edge, self.edge, self.first, []
        )
        self.assertEqual(result, "ok")

    def test_cleaning_late_minute(self):
        after = self.edge + 1
        result = model.cleaning(
            self.early, after, self.edge, self.first, []
        )
        self.assertEqual(result, "late")

    def test_late_before_busy(self):
        white = [(self.early, self.edge, self.first)]
        result = model.cleaning(
            self.middle, self.later, self.edge, self.first, white
        )
        self.assertEqual(result, "late")

    def test_cleaning_bad_request(self):
        outside = self.day_end + 1
        pairs = [
            (self.early, self.early),
            (self.edge, self.early),
            (-1, self.hour),
            (self.edge, outside),
        ]
        for start, end in pairs:
            with self.subTest(start=start, end=end):
                result = model.cleaning(
                    start, end, 0, self.first, []
                )
                self.assertEqual(result, "invalid")

    def test_cleaning_bad_busy(self):
        outside = self.day_end + 1
        pairs = [
            (self.later, self.later),
            (self.later, self.edge),
            (-1, self.hour),
            (self.edge, outside),
        ]
        for bad in pairs:
            with self.subTest(bad=bad):
                left, right = bad
                busy = [
                    (self.early, self.edge, self.first),
                    (left, right, self.second),
                ]
                result = model.cleaning(
                    self.middle, self.later, self.edge, self.first, busy
                )
                self.assertEqual(result, "invalid")

    def test_cleaning_day_edges(self):
        result = model.cleaning(
            0, self.day_end, self.day_end, self.first, []
        )
        self.assertEqual(result, "ok")
        last = self.day_end - 1
        result = model.cleaning(
            last, self.day_end, self.day_end, self.first, []
        )
        self.assertEqual(result, "ok")

    def test_integer_minutes(self):
        fraction = self.early + 0.5
        self.assertEqual(model.bath(fraction, self.edge, []), "invalid")
        self.assertEqual(model.bath(False, self.edge, []), "invalid")
        busy = [(self.early, float(self.edge))]
        self.assertEqual(model.bath(self.middle, self.later, busy), "invalid")
        result = model.cleaning(
            self.early, self.edge, float(self.limit), self.first, []
        )
        self.assertEqual(result, "invalid")
        busy = [(fraction, self.edge, self.second)]
        result = model.cleaning(
            self.middle, self.later, self.limit, self.first, busy
        )
        self.assertEqual(result, "invalid")
