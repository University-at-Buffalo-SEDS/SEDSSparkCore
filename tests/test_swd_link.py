"""SWD link: the real firmware code (core/src/swd_link.c, built for the host)
and the real host reader (host/sparkcore/link.py) with a stand-in for OpenOCD's
memory access between them. Also a control block with two channels each way
(the layout Thermocouple-prototype uses), read by the same generic reader."""
import ctypes
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from support import CC, ROOT

from sparkcore import link
from sparkcore.manifest import load

BASE = 0x2001E000


class Memory:
    """Target RAM at BASE backed by a bytearray or a ctypes object."""

    def __init__(self, base, size, address=None):
        self.base, self.size = base, size
        self.buffer = (ctypes.c_uint8 * size).from_address(address) if address else (ctypes.c_uint8 * size)()
        self.resets = 0
        self.accesses = []

    def read(self, address, size):
        at = address - self.base
        assert 0 <= at and at + size <= self.size, hex(address)
        self.accesses.append(("r", address, size))
        return bytes(self.buffer[at:at + size])

    def write(self, address, data):
        if address == link.AIRCR:
            self.resets += 1
            return
        at = address - self.base
        assert 0 <= at and at + len(data) <= self.size, hex(address)
        self.accesses.append(("w", address, len(data)))
        self.buffer[at:at + len(data)] = data

    def running(self):
        return True

    def errors(self):
        return ""

    def close(self):
        pass


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def build_board(directory):
    library = Path(directory, "swd_link.so")
    cmd = [CC, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-O1", "-shared", "-fPIC", "-DSPARKCORE_HOST_TEST",
           f"-DSPARKCORE_SWD_LINK_BASE=0x{BASE:08X}u", "-I", str(ROOT / "core" / "include"),
           str(ROOT / "core" / "src" / "swd_link.c"), "-o", str(library)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode:
        raise AssertionError(result.stderr)
    return ctypes.CDLL(str(library))


@unittest.skipUnless(CC, "no host C compiler")
class FirmwareAndHost(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.board = build_board(self.directory.name)
        self.board.spk_swd_write.restype = ctypes.c_size_t
        self.board.spk_swd_write.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32]
        self.board.spk_swd_read.restype = ctypes.c_bool
        self.board.spk_swd_init.argtypes = [ctypes.c_bool]
        block = ctypes.c_uint8.in_dll(self.board, "g_spk_swd_test")
        self.memory = Memory(BASE, 80 + 4096 + 1024, ctypes.addressof(block))  # sizeof(spk_swd_link_t)
        self.clock = Clock()
        self.host = link.SwdLink(self.memory, BASE, timeout=0.05, clock=self.clock, sleep=self.clock.sleep)

    def tearDown(self):
        self.directory.cleanup()

    def board_says(self, text, now=0):
        data = text.encode()
        return self.board.spk_swd_write(data, len(data), now)

    def test_nothing_before_the_firmware_set_it_up(self):
        self.assertEqual(self.host.read(100), b"")
        self.assertFalse(any(kind == "w" for kind, _, _ in self.memory.accesses), "wrote to RAM that is not ours")

    def test_text_up_and_keys_down(self):
        self.board.spk_swd_init(False)
        self.host.read(1)  # first beat: the board sees a host
        self.board_says("HWTEST START: x\r\n", 10)
        got = b""
        for _ in range(20):
            got += self.host.read(4096)
        self.assertEqual(got, b"HWTEST START: x\r\n")
        layout = self.host.layout
        self.assertEqual((layout.up_count, layout.down_count, layout.host_beat - BASE, layout.header), (1, 1, 72, 76))
        self.host.write(b"r")
        byte = ctypes.c_uint8()
        self.assertTrue(self.board.spk_swd_read(ctypes.byref(byte)))
        self.assertEqual(byte.value, ord("r"))
        self.assertFalse(self.board.spk_swd_read(ctypes.byref(byte)))

    def test_wraps_around_the_ring(self):
        self.board.spk_swd_init(False)
        self.host.read(1)
        sent = got = b""
        for i in range(30):
            line = f"line {i:03d} " + "x" * 300 + "\r\n"
            self.assertEqual(self.board_says(line, i), len(line))
            sent += line.encode()
            for _ in range(3):
                got += self.host.read(8192)
        self.assertEqual(got, sent)

    def test_reset_closes_the_block_first(self):
        self.board.spk_swd_init(False)
        self.host.read(1)
        self.board_says("old run\r\n")
        self.host.reset()
        self.assertEqual(self.memory.resets, 1)
        self.assertEqual(self.host.read(100), b"", "text of the old run read as new")


class TwoChannelLayout(unittest.TestCase):
    """A block with 2 up and 2 down channels: host beat at 24 + 24 * 4 = 120."""

    def test_generic_reader(self):
        base, up, down = 0x20000400, 0x20000600, 0x20001600
        memory = Memory(base, 0x2000)
        block = bytearray(b"SEGGER RTT\0\0\0\0\0\0") + struct.pack("<2I", 2, 2)
        for buf, size in ((up, 4096), (up + 4096, 64), (down, 512), (down + 512, 64)):
            block += struct.pack("<6I", 0, buf, size, 0, 0, 0)
        memory.write(base, bytes(block))
        text = b"hello from a two-channel board\r\n"
        memory.write(up, text)
        memory.write(base + 24 + 12, struct.pack("<I", len(text)))  # up[0].wr
        clock = Clock()
        host = link.SwdLink(memory, base, clock=clock, sleep=clock.sleep)
        self.assertEqual(host.read(4096), text)
        self.assertEqual(host.layout.host_beat - base, 120)
        self.assertEqual(struct.unpack("<I", memory.read(base + 24 + 16, 4))[0], len(text), "up[0].rd moved on")
        host.write(b"k")
        self.assertEqual(memory.read(down, 1), b"k")
        self.assertEqual(struct.unpack("<I", memory.read(base + 24 + 2 * 24 + 12, 4))[0], 1, "down[0].wr")

    def test_rejects_a_damaged_block(self):
        self.assertIsNone(link.parse_layout(0, b"SEGGER RTT\0\0\0\0\0\0" + struct.pack("<2I", 0, 1) + bytes(48)))
        self.assertIsNone(link.parse_layout(0, b"SEGGER XXX\0\0\0\0\0\0" + struct.pack("<2I", 1, 1) + bytes(48)))

    def test_rings_must_lie_in_the_window(self):
        """up_buf/down_buf come from target RAM: the host only uses rings inside
        [base, base + swd_link_size) and never lets them overlap."""
        base = 0x20000000

        def block(up, up_size, down, down_size):
            desc = lambda buf, size: struct.pack("<6I", 0, buf, size, 0, 0, 0)
            return b"SEGGER RTT\0\0\0\0\0\0" + struct.pack("<2I", 1, 1) + desc(up, up_size) + desc(down, down_size)

        self.assertIsNotNone(link.parse_layout(base, block(base + 0x100, 1024, base + 0x500, 64)))
        for up, down in ((0x24000000, base + 0x500),        # far away
                         (base + 0x100, base + 0x1FF0),     # down ring runs past the window
                         (base + 0x10, base + 0x500),       # over the control block
                         (base - 0x400, base + 0x500),      # below the base
                         (base + 0x100, base + 0x200)):     # rings overlap
            self.assertIsNone(link.parse_layout(base, block(up, 1024, down, 64)), (hex(up), hex(down)))
        self.assertIsNotNone(link.parse_layout(base, block(base + 0x100, 1024, base + 0x1FF0, 64), window=0x4000))


class OpenOcdCommand(unittest.TestCase):
    def test_from_the_manifest(self):
        mf = load(ROOT / "boards" / "h7-prototype")
        cmd = link.openocd_command("openocd", 6666, mf.openocd_interface, mf.openocd_target, "port=SWD sn=ABC")
        self.assertEqual(cmd[:6], ["openocd", "-f", "interface/stlink.cfg", "-c", "adapter serial ABC", "-f"])
        self.assertIn("target/stm32h7x.cfg", cmd)
        self.assertEqual(mf.swd_link_base, BASE)


if __name__ == "__main__":
    unittest.main()
