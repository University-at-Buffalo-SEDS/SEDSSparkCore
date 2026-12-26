# Benchmarks

Benchmarks run after the hardware tests, before the summary, and only when
every test in the image passed. Otherwise they are skipped and the first
blocking test is named:

```
HWTEST BENCH SKIPPED: test 'sd' was skipped; benchmarks run only when every test passed
```

A benchmark never changes the verdict. Each board picks the benchmarks that
fit its hardware (`board.json` "benchmarks", then `BENCHMARKS` in CMake), and
fills in the hooks they need (`spk_bench_port_t`, `spk_mem_region_t`). A hook
that is NULL skips that measurement with the reason. Results are
`  bench <metric> = <number> <unit>` lines, saved with every run and compared
by `sparkcore.py compare`.

Timing uses the cycle counter; each measurement repeats until it took at least
a few hundred milliseconds, so short kernels are not lost in the overhead.

| name | measures | board hooks | H7 Prototype | Thermocouple Prototype (U535) |
|---|---|---|---|---|
| `cpu` | SparkMark iterations per second and per MHz; each iteration checked against its constant | none | yes | yes |
| `memory` | read, write and exec (MB/s, MIPS) per region, caches on and off | `regions`, `caches` | ITCM, DTCM, AXI SRAM, SRAM1/2, internal flash, HyperRAM, HyperFlash XIP | SRAM, SRAM4, flash |
| `crypto` | SHA-256, AES-128-ECB, CRC-32 in software and hardware (MB/s, results compared), signature check (verifies per second; a corrupted signature must be refused) | `sha256_hw`, `aes128_hw`, `crc32_hw`, `sig_verify` | HASH, CRYP, CRC, LaunchCore Ed25519 | HASH, CRC; AES and signature check in software only (no unit) |
| `math` | float FIR (32 taps), biquad, 256-point FFT, Q15 dot product | none | yes | yes |
| `irq` | interrupt latency: cycles from a software pend (NVIC STIR) to the handler, min/avg/max of 1000 | `irq_number` | SAI4 line | FMAC line |
| `dma` | memory-to-memory DMA against memcpy on the same buffers | `dma_copy` | DMA1 | GPDMA1 channel 0 |
| `adc` | ADC to buffer by DMA at the fastest rate (rate reached), then block statistics on the CPU | `adc_capture` (requires the adc test) | TIM6 + ADC1 + DMA, 320 kS/s | ADC1 continuous on VREFINT + GPDMA (VREF+ pin reference; VREFBUF stays off) |
| `storage` | SD block write and read (8 KiB transfers) in the 16 blocks below the sd test's last 4 KiB, saved and put back (a power cut during it can lose them), file writes | `block_*`, `file_write` (requires the sd test) | SD card | not applicable: no SD card |
| `frame` | frame codec encode/decode of a 64-byte payload | `frame_encode`, `frame_decode` | not linked in HwTest (skips) | the board's link framing (USB/SWD frames with CRC-32) |

## Memory

For every region in `spk_board_t.regions`:

- `read`: 32-bit loads over the region, `write`: 32-bit stores (writable
  regions only), `exec`: a straight-line kernel of 512 instructions
  (`bench/src/exec_kernel.S`) run from the region (MIPS).
- With `caches` given, everything once with caches on and once off.
- `prepare()`/`finish()` set the memory up and back: on the H7 HyperRAM is run
  at the firmware's start clock with an executable cached mapping; HyperFlash
  is mapped read-only for XIP and the kernel is programmed into the test
  sector the flash test uses (past both firmware slots), which is erased again
  afterwards.
- The free part of SRAM is found at run time (above the heap, below the
  stack), so the benchmark never writes over the running image.

## Crypto

Software reference code is SparkCore's own (`bench/src/crypto_sw.c`): SHA-256
(FIPS 180-4), AES-128 (FIPS 197; the S-box is computed, not tabled) and CRC-32
(IEEE, table and bit-wise). The host tests check them against the published
test vectors. Every hardware result is compared with the software result
before its speed counts. The signature check is the board's own bootloader
code (H7: LaunchCore's `launchcore_ed25519_check_one`, Monocypher backend),
measured with RFC 8032 test vector 2, plus a corrupted signature that must be
refused.

## SparkMark and why not CoreMark

CoreMark is the usual choice for this. Its licence (github.com/eembc/coremark,
LICENSE.md, as of 2026-12) is Apache-2.0 together
with the "CoreMark Acceptable Use Agreement": scores may only be published
from unmodified CoreMark built under its run rules, and the name is EEMBC's.
Apache-2.0 is not compatible with GPLv2, which SparkCore uses (as LaunchCore
and SEDSnet do), and a board-integrated, modified build could not carry the
name anyway. So SparkCore does not vendor CoreMark.

SparkMark (`bench/src/sparkmark.c`) is original code that exercises the same
kinds of work: pointer chasing through a linked list (find, reverse, sort by
key), small matrix arithmetic, a byte-driven state machine and a CRC-16 over
the results. One iteration from a fixed seed always produces the check value
`SPK_SPARKMARK_CHECK` (0xB6DD), so a faulty CPU or a broken build fails the
benchmark instead of reporting a number. Its score is comparable only with
other SparkMark scores (same SparkCore version and compiler flags), never with
CoreMark.

## Licences

All benchmark code is original and GPLv2. Nothing is vendored. The Ed25519
check on the H7 is linked from LaunchCore (GPLv2; its Monocypher backend is
BSD-2-Clause/CC0, compatible) through the board's hook; SparkCore itself does
not contain it.
