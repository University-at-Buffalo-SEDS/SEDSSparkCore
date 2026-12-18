"""The host side of core/include/sparkcore/swd_link.h: text and bytes through
the SWD pins, for a probe without a serial port (ST-Link V2). OpenOCD keeps the
probe open and reads and writes the board's RAM while the CPU runs.

The control block has the SEGGER RTT layout; its channel counts are read from
it, so the reader works for any board (base address and OpenOCD target from the
board manifest). SparkCore adds a host heartbeat word right after the channel
descriptors: offset 24 + 24 * (up channels + down channels).

`SwdLink` has the part of pyserial's Serial that the monitor and the live view
use. No other program can use the probe while it is open, so `reset()` also
goes through it. Nothing here programs flash or option bytes."""

from __future__ import annotations

import os
import random
import re
import shlex
import shutil
import socket
import struct
import subprocess
import tempfile
import time
from typing import Callable, Optional

ID = b"SEGGER RTT\0\0"
CHANNEL = 24  # bytes per channel descriptor
AIRCR, SYSRESETREQ = 0xE000ED0C, 0x05FA0004
BEAT_S = 0.3
LOST_AFTER_S = 20.0  # a stalled bus blocks SWD until the watchdog resets the board
MAX_CHANNELS = 8
MAX_RING = 1 << 16
WINDOW = 0x2000  # the board reserves this much at swd_link_base (SPK_SWD_RESERVED)


class SwdError(OSError):
    pass


def find_openocd(which: Callable[[str], Optional[str]] = shutil.which) -> Optional[str]:
    return os.environ.get("OPENOCD") or which("openocd")


def openocd_command(executable: str, tcl_port: int, interface: str, target: str, connect: str = "") -> list[str]:
    """connect: an STM32_Programmer_CLI style string; only its sn= is used."""
    serial = next((part[3:] for part in shlex.split(connect) if part.lower().startswith("sn=")), None)
    select = ["-c", f"adapter serial {serial}"] if serial else []
    return [executable, "-f", interface, *select, "-f", target,
            "-c", f"gdb_port disabled; telnet_port disabled; tcl_port {tcl_port}", "-c", "init"]


class Tcl:
    """OpenOCD's Tcl port: one command, one answer, each ended by 0x1A."""

    def __init__(self, port: int, timeout: float = 5.0):
        self.socket = socket.create_connection(("127.0.0.1", port), timeout)
        self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def run(self, command: str) -> str:
        self.socket.sendall(f"list [catch {{{command}}} answer] $answer\x1a".encode())
        data = b""
        while not data.endswith(b"\x1a"):
            chunk = self.socket.recv(65536)
            if not chunk:
                raise ConnectionError("OpenOCD closed the connection")
            data += chunk
        code, _, answer = data[:-1].decode("ascii", "replace").strip().partition(" ")
        if code != "0":
            raise SwdError(answer.strip("{}") or "SWD access failed")
        return answer.strip("{}")

    def close(self) -> None:
        self.socket.close()


class OpenOcd:
    """Memory access through an OpenOCD process."""

    def __init__(self, executable: str, interface: str, target: str, cpu: str, connect: str = ""):
        self.cpu = cpu
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        self.log = tempfile.TemporaryFile()
        self.process = subprocess.Popen(openocd_command(executable, port, interface, target, connect),
                                        stdin=subprocess.DEVNULL, stdout=self.log, stderr=self.log,
                                        start_new_session=True)
        self.tcl: Optional[Tcl] = None
        try:
            deadline = time.monotonic() + 15.0
            while self.tcl is None:
                if self.process.poll() is not None or time.monotonic() > deadline:
                    problem = self.errors()
                    raise SwdError("no ST-Link found; connect its USB" if "open failed" in problem else
                                   "OpenOCD found no board on SWD: " + problem)
                try:
                    self.tcl = Tcl(port)
                except OSError:
                    time.sleep(0.05)
        except BaseException:
            self.close()
            raise

    def errors(self) -> str:
        self.log.seek(0)
        lines = self.log.read().decode("utf-8", "replace").splitlines()
        found = [line for line in lines if re.match(r"Error|.*(not found|failed)", line)]
        return "; ".join(found[-3:]) or (lines[-1] if lines else "no output")

    def read(self, address: int, size: int) -> bytes:
        first = address & ~3
        count = (address + size - first + 3) // 4
        words = [int(word, 0) for word in self.tcl.run(f"{self.cpu} read_memory 0x{first:08X} 32 {count}").split()]
        if len(words) != count:
            raise SwdError(f"short read at 0x{address:08X}")
        return struct.pack(f"<{count}I", *words)[address - first:][:size]

    def write(self, address: int, data: bytes) -> None:
        if address % 4 or len(data) % 4:
            width, values = 8, data
        else:
            width, values = 32, struct.unpack(f"<{len(data) // 4}I", data)
        self.tcl.run(f"{self.cpu} write_memory 0x{address:08X} {width} {{{' '.join(map(hex, values))}}}")

    def running(self) -> bool:
        return self.process.poll() is None

    def close(self) -> None:
        if self.tcl is not None:
            self.tcl.close()
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.log.close()


class Layout:
    """Where things are in one board's control block (read from the block)."""

    def __init__(self, base: int, up_count: int, down_count: int, up: tuple[int, int], down: tuple[int, int]):
        self.base = base
        self.up_count, self.down_count = up_count, down_count
        self.up_buf, self.up_size = up
        self.down_buf, self.down_size = down
        self.up_desc = base + 24                        # up channel 0
        self.down_desc = base + 24 + CHANNEL * up_count  # down channel 0
        self.host_beat = base + 24 + CHANNEL * (up_count + down_count)
        self.header = 24 + CHANNEL * (up_count + down_count) + 4


def parse_layout(base: int, data: bytes, window: int = WINDOW) -> Optional[Layout]:
    """data: at least the first 24 bytes, then as much of the descriptors as
    read. None when there is no valid block (yet), or when a ring would lie
    outside [base, base + window): the host never reads or writes RAM that is
    not part of the link, whatever the target's RAM says."""
    if len(data) < 24 or data[:len(ID)] != ID:
        return None
    up_count, down_count = struct.unpack_from("<2I", data, 16)
    if not (1 <= up_count <= MAX_CHANNELS and 1 <= down_count <= MAX_CHANNELS):
        return None
    need = 24 + CHANNEL * (up_count + down_count)
    if len(data) < need:
        return None
    _, up_buf, up_size, _, _, _ = struct.unpack_from("<6I", data, 24)
    _, down_buf, down_size, _, _, _ = struct.unpack_from("<6I", data, 24 + CHANNEL * up_count)
    if not (0 < up_size <= MAX_RING and 0 < down_size <= MAX_RING):
        return None
    header = need + 4
    for buf, size in ((up_buf, up_size), (down_buf, down_size)):
        if buf < base + header or buf + size > base + window:
            return None
    if not (up_buf + up_size <= down_buf or down_buf + down_size <= up_buf):
        return None
    return Layout(base, up_count, down_count, (up_buf, up_size), (down_buf, down_size))


class SwdLink:
    port = "SWD"

    def __init__(self, memory, base: int, timeout: float = 0.01, write_timeout: float = 3.0, window: int = WINDOW,
                 silence_help: str = "Nothing from the board: check its power and the SWD wires.",
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep):
        self.memory, self.base, self.timeout, self.write_timeout = memory, base, timeout, write_timeout
        self.window = window
        self.silence_help = silence_help
        self.clock, self.sleep = clock, sleep
        self.buffer = b""
        self.layout: Optional[Layout] = None
        self.beat = random.getrandbits(32)  # not the last host's, so the board notices at once
        self.beat_at = -1e9
        self.answered_at = clock()
        self.in_waiting = 4096  # read() returns what there is, up to the size asked for

    def __enter__(self) -> "SwdLink":
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def close(self) -> None:
        self.memory.close()

    def _try(self, action: Callable, *args):
        """None when the probe got no answer: normal while the board resets."""
        try:
            result = action(*args)
        except (SwdError, ConnectionError, TimeoutError) as error:
            if not self.memory.running():
                raise SwdError(f"OpenOCD stopped: {self.memory.errors()}") from error
            if self.clock() - self.answered_at > LOST_AFTER_S:
                raise SwdError(f"the SWD connection to the board was lost ({error}); check power and wires") from error
            self.sleep(0.02)
            return None
        self.answered_at = self.clock()
        return b"" if result is None else result

    def _rings(self) -> Optional[tuple[int, int, int, int]]:
        """(up wr, up rd, down wr, down rd), or None while the firmware has not
        set the rings up. Nothing is ever written to RAM that is not ours."""
        head = self._try(self.memory.read, self.base, 24 + CHANNEL * 2 * MAX_CHANNELS
                         if self.layout is None else self.layout.header)
        layout = parse_layout(self.base, head or b"", self.window)
        if layout is None:
            self.layout = None
            return None
        self.layout = layout
        up_wr, up_rd = struct.unpack_from("<2I", head, 24 + 12)
        down_wr, down_rd = struct.unpack_from("<2I", head, 24 + CHANNEL * layout.up_count + 12)
        if max(up_wr, up_rd) >= layout.up_size or max(down_wr, down_rd) >= layout.down_size:
            return None
        if self.clock() - self.beat_at > BEAT_S:
            self.beat = (self.beat + 1) & 0xFFFFFFFF
            if self._try(self.memory.write, layout.host_beat, struct.pack("<I", self.beat)) is not None:
                self.beat_at = self.clock()
        return up_wr, up_rd, down_wr, down_rd

    def _poll(self) -> None:
        rings = self._rings()
        if rings is None:
            return
        lay = self.layout
        wr, rd, _, _ = rings
        new = b""
        for start, end in ((rd, wr),) if wr >= rd else ((rd, lay.up_size), (0, wr)):
            if end > start:
                part = self._try(self.memory.read, lay.up_buf + start, end - start)
                if not part:
                    return
                new += part
        if new and self._try(self.memory.write, lay.up_desc + 16, struct.pack("<I", wr)) is not None:
            self.buffer += new

    def read(self, size: int = 1) -> bytes:
        deadline = self.clock() + self.timeout
        while not self.buffer:
            self._poll()
            if self.buffer or self.clock() >= deadline:
                break
            self.sleep(0.002)
        data, self.buffer = self.buffer[:size], self.buffer[size:]
        return data

    def write(self, data: bytes) -> int:
        """Like a serial port, bytes are lost when no firmware listens."""
        left, deadline = bytes(data), self.clock() + self.write_timeout
        while left:
            rings = self._rings()
            if rings is None:
                return len(data)
            lay = self.layout
            _, _, wr, rd = rings
            count = min((rd + lay.down_size - 1 - wr) % lay.down_size, lay.down_size - wr, len(left))
            if count:
                if self._try(self.memory.write, lay.down_buf + wr, left[:count]) is None or \
                        self._try(self.memory.write, lay.down_desc + 12,
                                  struct.pack("<I", (wr + count) % lay.down_size)) is None:
                    continue
                left = left[count:]
            elif self.clock() > deadline:
                raise TimeoutError("the board does not read the SWD link")
            else:
                self.sleep(0.002)
        return len(data)

    def reset_input_buffer(self) -> None:
        self._poll()
        self.buffer = b""

    def reset(self) -> None:
        """System reset. The block is closed first, so nothing of the old run is read as new."""
        if self._rings() is not None:
            self._try(self.memory.write, self.base, bytes(4))
        self.buffer = b""
        try:
            self.memory.write(AIRCR, struct.pack("<I", SYSRESETREQ))
        except (SwdError, ConnectionError, TimeoutError):
            pass  # the reset may cut off its own answer; a dead link shows in the next reads


def open_swd(manifest, connect: str = "", timeout: float = 0.01) -> SwdLink:
    if manifest.swd_link_base is None:
        raise SwdError(f"{manifest.name}: board.json has no swd_link_base")
    if not (manifest.openocd_target and manifest.openocd_cpu):
        raise SwdError(f"{manifest.name}: board.json needs openocd.target and openocd.cpu")
    executable = find_openocd()
    if executable is None:
        raise SwdError("OpenOCD not found: install openocd, or set $OPENOCD")
    memory = OpenOcd(executable, manifest.openocd_interface, manifest.openocd_target, manifest.openocd_cpu, connect)
    return SwdLink(memory, manifest.swd_link_base, timeout, window=manifest.swd_link_size,
                   silence_help=manifest.silence_help)


def open_uart(device: str, baud: int, timeout: float = 0.01):
    """Optional: a serial port (pyserial), for boards and probes that have one."""
    import serial  # type: ignore

    return serial.Serial(device, baud, timeout=timeout)
