""" Run synthetic model tests in a subprocess without any review credentials. """
import sys
import unittest


def passed(result):
    return result.testsRun > 0 and result.wasSuccessful() and not result.skipped and not result.expectedFailures


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.discover(sys.argv[1],pattern="test_model.py")
    raise SystemExit(0 if passed(unittest.TextTestRunner().run(suite)) else 1)
