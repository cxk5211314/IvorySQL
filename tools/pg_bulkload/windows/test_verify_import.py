import unittest

from verify_import import verify_result


ROWS = '1,"first, valid"\r\n3,after error\r\n'
BAD = "invalid,rejected\r\n"
LOG = """  0 Rows skipped.
  2 Rows successfully loaded.
  1 Rows not loaded due to parse errors.
  0 Rows not loaded due to duplicate errors.
  0 Rows replaced with new rows.
"""


class ImportEvidenceTests(unittest.TestCase):
    def test_partial_success(self):
        verify_result(3, ROWS, BAD, LOG.replace("\n", "\r\n"))

    def test_unexpected_exit_status(self):
        for status in (0, 1, 2):
            with self.subTest(status=status), self.assertRaisesRegex(ValueError, "exit code"):
                verify_result(status, ROWS, BAD, LOG)

    def test_lost_trailing_record(self):
        with self.assertRaisesRegex(ValueError, "table"):
            verify_result(3, ROWS.splitlines()[0], BAD, LOG)

    def test_wrong_bad_record(self):
        with self.assertRaisesRegex(ValueError, "bad file"):
            verify_result(3, ROWS, "other,rejected\n", LOG)

    def test_wrong_missing_or_duplicated_count(self):
        for log in (LOG.replace("1 Rows", "0 Rows"), LOG.split("\n", 1)[1], LOG + LOG):
            with self.subTest(log=log), self.assertRaises(ValueError):
                verify_result(3, ROWS, BAD, log)
