# m33-fixture

A host-only fixture port for SparkCore's own tests: a `board.json` that uses
every manifest feature and one stub per test in `src/tests.c`, compiled against
SparkCore's headers on the host. It is never built for a chip or flashed.

Real ports live in the board repositories (H7-Prototype/HwTest,
Thermocouple-prototype/HwTest); see docs/porting.md.
