import unittest

from model import bath, cleaning

EARLY = 840
START = 900
DUE = 960
END = 1020
DAY = 1440


class Schedule(unittest.TestCase):
    def test_white_bath(self):
        white = [(EARLY, DUE)]
        self.assertEqual(bath(START, END, white), "bath_busy")
        self.assertEqual(bath(DUE, END, white), "ok")

    def test_second_bath(self):
        busy = [(0, EARLY), (DUE, END)]
        self.assertEqual(bath(EARLY, DUE, busy), "ok")
        self.assertEqual(bath(EARLY, DUE + 1, busy), "bath_busy")

    def test_worker(self):
        busy = [(0, EARLY, "a"), (EARLY, START, "a")]
        self.assertEqual(cleaning(START, DUE, DUE, "a", busy), "ok")
        self.assertEqual(cleaning(START - 1, DUE, DUE, "a", busy), "cleaner_busy")
        self.assertEqual(cleaning(START - 1, DUE, DUE, "b", busy), "ok")

    def test_late(self):
        busy = [(START, END, "a")]
        self.assertEqual(cleaning(START, DUE + 1, DUE, "a", busy), "late")

    def test_day(self):
        self.assertEqual(bath(0, DAY, []), "ok")
        self.assertEqual(cleaning(0, DAY, DAY, "a", []), "ok")

    def test_invalid(self):
        for a, b in [(START, START), (END, START), (-1, START), (END, DAY + 1)]:
            self.assertEqual(bath(a, b, []), "invalid")
            self.assertEqual(cleaning(a, b, DAY, "a", []), "invalid")
            self.assertEqual(bath(START, END, [(EARLY, DUE), (a, b)]), "invalid")
            busy = [(EARLY, DUE, "a"), (a, b, "b")]
            self.assertEqual(cleaning(START, END, DUE, "a", busy), "invalid")
