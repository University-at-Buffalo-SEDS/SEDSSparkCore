"""The C code that has no hardware in it, compiled for the host: the pure logic
of the runner (core/src/pure.c) and the software reference code of the
benchmarks (SHA-256, AES-128, CRC-32, SparkMark, DSP)."""
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from support import CC, ROOT

FLAGS = ["-std=gnu11", "-Wall", "-Wextra", "-Werror", "-I", str(ROOT / "core" / "include"),
         "-I", str(ROOT / "bench" / "include"), "-DSPARKCORE_HOST_TEST"]
PURE = [ROOT / "tests" / "native" / "pure_harness.c", ROOT / "core" / "src" / "pure.c"]
BENCH = [ROOT / "tests" / "native" / "bench_harness.c", ROOT / "bench" / "src" / "crypto_sw.c",
         ROOT / "bench" / "src" / "sparkmark.c", ROOT / "bench" / "src" / "dsp.c", ROOT / "core" / "src" / "pure.c"]


def build_and_run(sources, extra=()):
    with tempfile.TemporaryDirectory() as directory:
        exe = Path(directory, "harness")
        cmd = [CC, *FLAGS, *extra, *map(str, sources), "-o", str(exe), "-lm"]
        built = subprocess.run(cmd, capture_output=True, text=True)
        if built.returncode:
            raise AssertionError(built.stderr)
        ran = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
        if ran.returncode:
            raise AssertionError(ran.stdout + ran.stderr)
        return ran.stdout


def sanitizers_work():
    try:
        build_and_run(PURE, ["-O1", "-fsanitize=undefined,address", "-fno-sanitize-recover=all"])
        return True
    except AssertionError:
        return False


@unittest.skipUnless(CC, "no host C compiler")
class Native(unittest.TestCase):
    def test_pure_logic(self):
        self.assertEqual(build_and_run(PURE, ["-O2"]).split(), "PASS INCOMPLETE FAIL FAIL INCOMPLETE INCOMPLETE".split())

    def test_bench_reference_code(self):
        out = build_and_run(BENCH, ["-O2"])
        header = (ROOT / "bench" / "include" / "sparkcore" / "bench.h").read_text()
        check = re.search(r"#define SPK_SPARKMARK_CHECK (0x[0-9A-Fa-f]+)u", header).group(1)
        self.assertIn(f"sparkmark 0x{int(check, 16):04X}", out, "SparkMark's check value changed")

    def test_with_sanitizers(self):
        if not sanitizers_work():
            self.skipTest("no sanitizer runtime")
        build_and_run(PURE, ["-O1", "-g", "-fsanitize=undefined,address", "-fno-sanitize-recover=all"])
        out = build_and_run(BENCH, ["-O0", "-g", "-fsanitize=undefined,address", "-fno-sanitize-recover=all"])
        self.assertIn("sparkmark 0x", out)


if __name__ == "__main__":
    unittest.main()
