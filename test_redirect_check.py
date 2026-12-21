import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from redirect_check import audit


CLI = Path(__file__).resolve().parent / "redirect_check.py"
HEADER = "Redirect from,Redirect to\n"


class RedirectCheckTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.csv = self.directory / "redirects.csv"

    def write(self, body, encoding="utf-8"):
        self.csv.write_text(body, encoding=encoding)

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, str(CLI), str(self.csv), *args],
            capture_output=True, text=True, check=False,
        )

    def codes(self, active=None):
        return [(d["code"], d["line"]) for d in audit(self.csv, active)["diagnostics"]]

    def test_bom_and_reordered_headers(self):
        self.write("Redirect to,Redirect from\n/products/hat,/old-hat\n", "utf-8-sig")
        self.assertEqual([], self.codes())

    def test_bad_headers(self):
        self.write("Source,Destination\n/a,/b\n")
        self.assertEqual([("headers", 1)], self.codes())

    def test_invalid_rows_and_line_numbers(self):
        self.write(HEADER + "\n/a\n/x?foo=bar,/z\n/long,//example.com\n/x,https://name:secret@example.com\n")
        self.assertEqual([("columns", 3), ("source", 4), ("target", 5), ("target", 6)], self.codes())

    def test_duplicate_conflict_and_reserved_paths(self):
        self.write(HEADER + "/old,/new\n/old/,/new\n/old,/different\n/cart/1,/new\n/collections/all,/new\n/shopkeeper,/new\n")
        self.assertEqual([("duplicate", 3), ("conflict", 4), ("reserved-source", 5), ("reserved-source", 6)], self.codes())

    def test_active_inventory_and_external_target(self):
        active = self.directory / "active.txt"
        active.write_text("# example\n/current\n/products/new\n", encoding="utf-8")
        self.write(HEADER + "/current/,/products/new\n/old,/unknown\n/brand,https://example.com\n")
        self.assertEqual([("active-source", 2), ("target-unverified", 3)], self.codes(active))

    def test_chains_and_cycles(self):
        self.write(HEADER + "/old,/middle\n/middle,/new\n/one,/two\n/two,/one\n/self,/self\n")
        codes = self.codes()
        self.assertIn(("chain", 2), codes)
        self.assertEqual([("loop", 4), ("loop", 6)], [item for item in codes if item[0] == "loop"])

    def test_long_chain_does_not_recurse(self):
        self.write(HEADER + "".join(f"/p{i},/p{i+1}\n" for i in range(2500)))
        report = audit(self.csv)
        self.assertEqual(0, report["errors"])
        self.assertEqual(2499, report["warnings"])

    def test_cli_success_with_warnings_and_json_errors(self):
        self.write(HEADER + "/one,/products/hat?variant=5\n")
        result = self.cli()
        self.assertEqual(0, result.returncode)
        self.assertIn("1 warning(s)", result.stdout)
        self.write(HEADER + "/cart,/hat\n")
        result = self.cli("--json")
        self.assertEqual(1, result.returncode)
        self.assertEqual("reserved-source", json.loads(result.stdout)["diagnostics"][0]["code"])

    def test_cli_unreadable_or_malformed_input(self):
        missing = self.cli("--json")
        self.assertEqual(2, missing.returncode)
        self.assertIn("input_error", json.loads(missing.stdout))
        self.write(HEADER + '"/unclosed,/products/hat\n')
        malformed = self.cli()
        self.assertEqual(2, malformed.returncode)
        self.assertIn("Input error", malformed.stderr)


if __name__ == "__main__":
    unittest.main()
