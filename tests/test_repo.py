"""One version everywhere, and docs for every public piece."""
import re
import unittest

from support import ROOT

import sparkcore


class Repo(unittest.TestCase):
    def test_one_version(self):
        version = (ROOT / "VERSION").read_text().strip()
        header = (ROOT / "core" / "include" / "sparkcore" / "sparkcore.h").read_text()
        self.assertEqual(re.search(r'#define SPARKCORE_VERSION "([^"]+)"', header).group(1), version)
        self.assertEqual(sparkcore.__version__, version)
        self.assertIn(f"## {version}", (ROOT / "CHANGELOG.md").read_text())

    def test_docs_exist(self):
        for name in ("porting", "protocol", "modules", "benchmarks", "host-tools", "safety", "hardware-tests"):
            self.assertTrue((ROOT / "docs" / f"{name}.md").is_file(), name)
        for board in (ROOT / "boards").iterdir():
            self.assertTrue((board / "README.md").is_file(), board.name)
            self.assertTrue((board / "board.json").is_file(), board.name)

    def test_licence(self):
        self.assertIn("GNU GENERAL PUBLIC LICENSE", (ROOT / "LICENSE").read_text())
        self.assertIn("Version 2", (ROOT / "LICENSE").read_text())


if __name__ == "__main__":
    unittest.main()
