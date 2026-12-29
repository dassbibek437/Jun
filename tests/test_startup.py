from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from jun import APP_NAME, NEPALI_NAME, TAGLINE, __version__
from jun.main import main


class StartupTests(unittest.TestCase):
    def test_identity_is_consistent(self) -> None:
        self.assertEqual(APP_NAME, "JUN")
        self.assertEqual(NEPALI_NAME, "जुन")
        self.assertEqual(TAGLINE, "Your Personal Intelligence, Always There.")
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+$")

    def test_command_line_startup_check(self) -> None:
        context = Mock()
        with patch("jun.main.bootstrap", return_value=context) as bootstrap_mock:
            self.assertEqual(main(["--check"]), 0)
        bootstrap_mock.assert_called_once_with(console=False, file_logging=False)
        context.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
