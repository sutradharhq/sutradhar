# python/ - the backend guards

Copy-in, stdlib-only, Python 3.9+. Each module is both a CLI and an
importable library, and each carries the incident that earned it in its
docstring.

| Module | What it enforces | Mechanic |
|---|---|---|
| `swallow_lint.py` | No new silent exception swallows | AST detector + per-file count baseline that only shrinks |
| `interpolation_lint.py` | No interpolation into query strings without escaping at the site, in any of the three spellings | AST detector over f-strings, `%`-formatting and `str.format()`; keyword presets for SQL/SPARQL/Cypher |
| `ratchet.py` | Your own class invariants, whatever they walk | Shrink-only allowlist library with the guard-the-guard stale check |
| `envgate.py` | Env-gated test tiers actually run somewhere | Marker auto-skip + an audit that fails when no CI file sets the gate |
| `framework_shape.py` | A framework surface does not start speaking an adopter's business domain | Domain-unit and currency detector over the shipped surface, baselined with a written reason per entry; `--diff` gates added lines; `--against <corpus>` reports corpus-central terms |
| `ownership_lint.py` | No agent stages a path another agent declared it owns | A `<owner>: <glob> ...` manifest against the index (or named paths); a foreign path is refused, an unowned one is allowed and counted, and a missing manifest is an absent instrument that says so |
| `guide_lint.py` | An agent guide names only paths and commands that exist, and stays short | Reads `CLAUDE.md` / `AGENTS.md` as text against the tree; what it cannot settle is reported unchecked and counted, and `--strict` makes that exit 2 |
| `past_bugs.py` | Today's checks would notice the bugs you already fixed | Seeded sample of fix commits, the newest held out unread; each bug is put back on today's tree and every check run with and without it; the rate is printed with its denominator |
| `mutation_recheck.py` | A guard that was proven once can still fail | Each guard's mutation stored as data and replayed in a throwaway copy; needs `verify_guard.py` beside it |
| `two_owner_sweep.py` | No read returns another owner's data | Every operation called as every identity with a marker per owner; plus a shrink-only list of read routes that take no owner parameter, whatever they do take |
| `role_matrix.py` | Every declared role has a sign-in and a test that uses it | The policy's role list against names and marker comments in the tests; shrink-only gaps |
| `claims_register.py` | Every published claim names a test, or says it is unverified | A JSON register against the test files and the published copy |
| `deletion_sweep.py` | A delete left no copy, and none came back | Plant a marker, delete, search every store, run the next write, search again |

How the last five fit together, and which to adopt first:
[docs/green-suite.md](../docs/green-suite.md).

## Install

There is nothing to install. Copy `sutradhar_guards/` next to your tests
(or the two lint CLIs into `scripts/`), and copy any tests from `tests/`
you want as living documentation.

## The pattern they all share

1. **Detector**: a function that walks source/AST/config and returns
   violations.
2. **Ratchet**: today's violations frozen in a reviewed baseline file; new
   ones fail; fixed ones must be banked out of the baseline (the floor
   only drops).
3. **Selfcheck**: the detector is run against a planted known-bad case in
   CI. A guard that cannot be shown to fail is decoration, and a detector
   silently edited into vacuity is the failure mode nobody tests for.
4. **Refusal**: a lint whose scan read no file exits 2 and says nothing was
   scanned, naming the paths. "Could not measure" is never printed as OK
   (doctrine 2.9).

Run the toolkit's own tests:

```bash
cd python && python3 -m pytest tests/ -q
```
