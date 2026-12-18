# Running the hardware tests on a board

1. Power the board as its README says (H7 Prototype: J13, 6 to 8.4 V, never
   above 10 V).
2. Build the test image with the tests and benchmarks you want
   (`tools/sparkcore.py build`, or CMake directly; see the board's README).
3. Write it with `tools/sparkcore.py flash` (or STM32_Programmer_CLI). The
   flash tool never touches option bytes.
4. Run `tools/sparkcore.py run --board ... --all [--all-bench]`. The report
   comes over SWD; every run is saved as text and JSON in `runs/`.
5. **Reflash the board normally afterwards.** The test image is temporary: it
   takes as many internal flash sectors as it needs (H7 Prototype: the first
   two, 256 KiB; Thermocouple U535: the first 64 KiB), and overwrites the
   bootloader and the start of the application area. Put the board's firmware
   back with its own full SWD flash, bootloader included (H7-Prototype:
   `./build.py flash`).

What the tests write themselves is kept apart from the image: on the H7 the
flash test and the HyperFlash exec benchmark use one HyperFlash test sector
past both firmware slots (0x93000000, 256 KiB), which they erase again. The
H7 linker script refuses to link an image that would overlap it.
