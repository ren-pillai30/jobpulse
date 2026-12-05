import argparse
import unittest
from contextlib import redirect_stderr
from io import StringIO
from unittest.mock import patch

from jobpulse import main


class CliInterruptTests(unittest.TestCase):
    def test_interrupt_closes_database_and_exits_130(self):
        class FakeDatabase:
            def __init__(self, _database_url):
                self.closed = False

            def init_db(self):
                raise KeyboardInterrupt

            def close(self):
                self.closed = True

        database = FakeDatabase("sqlite:///unused.db")
        output = StringIO()
        with patch.object(main, "build_parser") as build_parser, \
             patch.object(main, "Database", return_value=database), \
             redirect_stderr(output):
            build_parser.return_value.parse_args.return_value = argparse.Namespace(command="init-db")
            with self.assertRaises(SystemExit) as raised:
                main.cli()

        self.assertEqual(raised.exception.code, 130)
        self.assertEqual(output.getvalue().strip(), "Interrupted by user.")
        self.assertTrue(database.closed)


if __name__ == "__main__":
    unittest.main()
