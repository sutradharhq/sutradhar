# Sutradhar

[![guards](https://github.com/sutradharhq/sutradhar/actions/workflows/selftest.yml/badge.svg)](https://github.com/sutradharhq/sutradhar/actions/workflows/selftest.yml)
[![release](https://img.shields.io/github/v/release/sutradharhq/sutradhar)](https://github.com/sutradharhq/sutradhar/releases)
[![license](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![no dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)](SECURITY.md)


**An engineering harness for AI coding agents.**

Sutradhar (सूत्रधार) is the stage director in Sanskrit theatre, the one who
holds the threads. That is what this framework does: it holds the threads of
an agent-built codebase so the play stays coherent while many hands, human
and machine, work on it at once.

It is a complete harness: backend, frontend, operations, and the agent
workflow itself. Most rules in it carry the real defect, on a real
production-bound codebase, that paid for them; the few that do not are
labelled practice. None of it is aspiration.

## Without the harness, then with it

This repo ships a small app that stands in for what an AI agent hands you at
the end of a session. Without the harness, you do what everyone does - run
its tests:

```
$ python -m pytest tests/
5 passed, 1 skipped
```

Green. The agent says it's done. This is the moment you ship.

Now the same code, with the harness. One command:

```
$ bash examples/run-the-guards.sh
...
7 of 7 planted defects caught.
```

![Seven real defects surfacing from a green test suite](docs/media/demo.gif)

Ten seconds, no install beyond `pytest` (the demo's one requirement; it
tells you if it's missing). Here is what was sitting behind that green run,
in plain words:

1. An outage gets recorded as "this device reported nothing" - and billed
   that way.
2. A query that is instant in the demo and takes the database down after a
   year of real data.
3. A line of SQL that becomes an injection hole the moment anyone changes
   the caller.
4. A customer summary whose numbers the model made up. It reads perfectly.
5. The one test that checks the billing arithmetic has never actually run.
   Anywhere. The suite still counts it and reports green.
6. The design doc promises 200,000 devices inside 800ms. Nothing holds the
   code to it.
7. A test that keeps passing after you delete the feature it tests.

Same code both times. The tests weren't lying - they passed. They just
weren't saying what "green" is usually taken to mean. Reading the code
doesn't find these either; every one is a planted copy of a defect that
shipped on a real production codebase and was found the hard way.

```bash
git clone https://github.com/sutradharhq/sutradhar.git
cd sutradhar && bash examples/run-the-guards.sh
```

The defect-by-defect walkthrough, with what each one cost the first time,
is in [examples/README.md](examples/README.md).

## Put it in your agent's loop

Two commands, and the guards run whether or not the agent remembers they
exist. A `PreToolUse` hook gates `git commit` and denies it with the
guard's own output when one is red.

![A commit denied by the pre-commit hook, naming the file and the line](docs/media/blocked-commit.svg)

```
/plugin marketplace add sutradharhq/sutradhar
/plugin install sutradhar@sutradhar
```

Read [SECURITY.md](SECURITY.md) before you install it: it says plainly what
runs as you, where, and what the parser does and does not stop.

## Use it in CI

One step in any workflow, after your checkout. Nothing to install: the
guards are stdlib Python and run on the runner's own `python3` (Linux and
macOS runners).

```yaml
- uses: actions/checkout@v4
- uses: sutradharhq/sutradhar@v0.6.1
  with:
    paths: src          # where your Python lives; default is the whole repo
```

It fails the job on a silent exception swallow, a value pasted into a SQL
string, a failure that returns the same thing as "nothing there", or a CI
step that can't reach its script or pipes its exit code away. If a guard
can't run at all - say `paths` holds no Python - the job fails and says so;
set `on-cannot-run: skip` to turn that into a visible, named skip instead.
Existing findings? Commit the `swallow_baseline.json` that
`python3 swallow_lint.py src --update-baseline` writes, and the action holds
you to that floor rather than to zero. Every input is documented in
[action.yml](action.yml). Available from the v0.6.1 release.

The action reads your tree as data: every guard runs in Python's isolated
mode, so nothing in the checkout is imported. It does call `python3` by
name, so if an earlier step prepends a directory from the checked-out tree
to `$GITHUB_PATH` (an in-tree `bin/`, `node_modules/.bin`, a virtualenv),
that tree supplies the interpreter the action runs (R24-30).

## Use it with pre-commit

```yaml
repos:
  - repo: https://github.com/sutradharhq/sutradhar
    rev: v0.6.1
    hooks:
      - id: sutradhar-swallow
      - id: sutradhar-interpolation
      - id: sutradhar-conflated-degrade
      - id: sutradhar-ci-step
      - id: sutradhar-guide         # on the next release; needs CLAUDE.md or AGENTS.md
```

The action's four guards, before the commit instead of after the push, and
one more that keeps your agent guide true. A guard
that can't run blocks the commit and prints why, rather than letting it
through quietly. Needs `python3` 3.9 or newer on your PATH; nothing is
installed. Available from the v0.6.1 release. The hooks run with your own
environment: a `PYTHONPATH=.` exported in your shell is yours, not the
hook's, and puts your working tree on the guards' import path (R24-30).

## Framework, not a product

"Harness" is an overloaded word. Some harnesses are products - an agent
runtime you install and run. Sutradhar is the other kind: a **framework**. It
is a copy-in toolkit of stdlib-only guards, a doctrine, and the agent workflow
around them. There is no runtime, no service, no package to install; the only
application in the tree is `examples/broken-app/`, which exists to be broken
at. You bring the product; this holds its threads.

That promise is enforced, not just stated. `framework_only.py` fails the build
if any shipped guard imports outside the standard library, or if a dependency
manifest (`requirements.txt`, `pyproject.toml`, `package.json`, a lockfile)
appears anywhere but `examples/`. The framework distrusts its own good
intentions the same way it tells you to distrust yours: the first dependency
would be the moment it started becoming a product, so the gate makes that a
visible decision instead of a quiet drift.

There is a second way to stop being a framework, and it does not touch an
import list: **start speaking one adopter's business.** Round 18 found exactly
that - kilowatt-hours beside rupees inside a guard, a meter-billing worked
example - with `framework_only` green throughout, because every one of those
files was stdlib-only and declared nothing. `framework_shape.py` is the gate
for that axis: a numeric literal followed by a domain unit, or a currency
amount, anywhere in what ships or teaches, against a baseline in which every
banked entry carries a written reason. `docs/rounds/` and `CHANGELOG.md` are
exempt, because a record has to be able to name the term it removed. It is a
floor and says so: it cannot see an ordinary business noun, and the
`--against <corpus>` mode that can is a maintainer's report, not a gate.

For how this compares to an agent runtime like DeepSeek Harness, see
[docs/comparisons/deepseek-harness.md](docs/comparisons/deepseek-harness.md) -
short version: different layers, they compose.

## Why this exists

We built a data-heavy platform with AI agents over hundreds of sessions:
25+ adversarial robustness rounds, operational drills, scale passes to 200k
entities, and a parallel multi-session workflow. The record taught us three
things:

1. **Almost every serious defect was found by operating the system or
   asserting on its runtime state, not by reading code.** The backup that
   restored zero rows, the tenant fix that was half dead for a week while its
   tests passed, the query that walked an entire table when a tenant had no
   data. All invisible to review.
2. **Class invariants beat point tests by an order of magnitude.** ~37
   ratchet tests (2.5% of our suite) produced two thirds of all test-driven
   discoveries. ~1,400 per-defect point tests produced three.
3. **Most expensive defects could have been prevented by one design-time
   sentence.** "This must survive 200,000 rows" costs nothing to write and
   everything to skip.

The value of the inner loop is well established: let the agent assert on the
running app's state instead of eyeballing screenshots. Sutradhar takes that
idea and completes the picture. The inner loop is one of three loops, and a
harness that only has one of them leaks defects through the other two.

## The three loops

| Loop | Question | Sutradhar gives you |
|---|---|---|
| **Inner** (while building) | Is what I just wrote actually working, right now? | **The runtime probe** ([js/probe/](js/probe/)): a zero-dependency bridge that lets any agent with `curl` assert on the running app's console, network, and live state (MCP adapter included) - plus the discipline docs. [docs/frontend.md](docs/frontend.md), [docs/backend.md](docs/backend.md) |
| **Outer** (regression gate) | Does everything still work after every future change? | Behavioral UI guards (effect assertions, error-boundary and console sweeps, paint-defect detection), Python lint ratchets, class-invariant test helpers, CI templates. [js/](js/), [python/](python/), [ci/](ci/) |
| **Meta** (the process) | Is the way we work producing correct software? | The doctrine, plus the tool that enforces its hardest rule: `verify_guard.py` reverts your fix and requires the guard to go red. [DOCTRINE.md](DOCTRINE.md), [agent/](agent/) |

## What works on your stack today

The guards are written in Python, which is not the same thing as being *for*
Python. Most of them read artifacts your stack already produces - a git
history, a metrics endpoint, a markdown note - and never look at your source
at all. Three of them parse a Python AST and only those three are Python-bound.
Stated tool by tool, so you can tell before you clone:

| Tool | Runs against | Why |
|---|---|---|
| `verify_guard.py` | **Any language**, any git repo | The guard command is yours - `go test ./...`, `npm test`, `cargo test`. It reverts your fix in a throwaway worktree and reruns *your* command; Python runs the tool, not your code. |
| `past_bugs.py` | **Any language**, any git repo | It draws a sample of your fix commits by a stated rule, puts each bug back in a throwaway worktree and runs *your* checks. It costs one run of your suite per bug, so it is a quarterly job and not a CI step. |
| `obsgate.py` | **Any stack** | It consumes Prometheus text format from a file or an endpoint. It checks the metrics surface, never the source behind it: does the declared floor exist, is the exporter frozen, and can a before/after snapshot pair witness the change you made. |
| `rounds.py` | **Any language** | It reads markdown round records. |
| `budget.py` | **Any repo whose design notes are markdown** | It reads the declared numbers from a design note's frontmatter and requires a test file to reference them (`.py`, `.ts`, `.js`, `.tsx`, `.mjs`). |
| `js/probe/` | **Any browser app** | Plain ESM, zero dependencies, bundler-agnostic; the agent side is `curl`. |
| `js/cypress/uiGuards.ts` | **TypeScript + Cypress** | Shipped for Cypress. The guards are small and DOM-level, so the Playwright port is mostly mechanical. |
| `ratchet.py`, `claim_check.py`, `golden.py`, `envgate.py` | **Python test suites** | Libraries you import into your own tests. The patterns port; the code is Python. |
| `swallow_lint.py`, `interpolation_lint.py`, `detectors.py`, `conflated_degrade_lint.py` | **Python source only** | These four parse a Python AST. The ratchet *pattern* ports to any language in an afternoon; the shipped detectors do not. |
| `ci_step_lint.py` | **Any stack using GitHub Actions** | It reads workflow YAML with no parser and resolves the script paths a step names; the scripts can be in any language, and only the `.py` ones are checked today. |
| `guide_lint.py` | **Any repository with an agent guide**, any language | It reads `CLAUDE.md` / `AGENTS.md` as text and checks every path, script, `make` target and package script it names against the tree, plus a line cap. Commands it can't settle (an installed module, a path outside the repo) are reported unchecked, never passed. |
| `ownership_lint.py` | **Any git repository**, any language | It reads a manifest of owners and globs and the paths in your index, and never opens a source file. Only useful when more than one agent or session works one tree. |
| `mutation_recheck.py` | **Any language**, any git repo | Like `verify_guard.py`, the command is yours. It edits text in a throwaway copy, so the target can be any file. |
| `claims_register.py` | **Any repo that holds its published copy** | It reads a JSON register, the published files, and the test files the register names. Python tests are found by parsing, others by text. |
| `role_matrix.py` | **Any language** | Python tests are matched by function name; any other language by a marker comment. |
| `two_owner_sweep.py`, `deletion_sweep.py` | **Any product a Python test can call** | You supply the function that makes the call or searches the store. The route table half reads a text file from any stack. |
| `framework_shape.py` | **Any repo that ships a framework**, any language | It reads text, not source: a numeric literal followed by a domain unit, and currency, anywhere in the surface you declare. Only useful if what you ship is a framework - a product is *supposed* to speak its own domain. |
| DOCTRINE.md, `agent/`, `docs/`, `ci/` | **Any stack** | Rules, playbooks, agent packs, CI shape. |

So: the governance, provenance, and observability half of the harness works
today whatever you write in; the source-scanning half is Python. A TypeScript
kit - the AST-bound lints, ported - is the next planned expansion. No date; it
ships when it ships, and this table gets a row when it does.

## What is in the box

```
sutradhar/
├── DOCTRINE.md              The full rule set, each rule with the failure that earned it
├── CHANGELOG.md             Versioned releases (semver on the file contracts)
├── docs/
│   ├── adoption.md          Rolling this onto a new or existing project
│   ├── backend.md           Backend playbook: ratchets, honest degradation, scale discipline
│   ├── frontend.md          The two-loop frontend playbook
│   ├── ai-llm.md            Grounding, claim checking, evals, replay anchors
│   ├── operations.md        Drills, exit-code discipline, the observability floor (6.6)
│   ├── green-suite.md       When a green suite hides a broken product: five guards, in order
│   ├── roadmap-v0.3.md      What is shipping in v0.3, and what was deferred
│   ├── design/
│   │   └── lint-scan.md     This repo's own budget - a filled-in design note
│   ├── rounds/
│   │   └── round-001.md     This repo's own round record - real findings, not a sample
│   ├── multi-agent.md       Running many agents/sessions on one codebase without carnage
│   └── templates/
│       └── design-note.md   The prevention discipline as a fillable template
├── python/
│   ├── sutradhar_guards/
│   │   ├── budget.py              Design-time cardinalities that tests must enforce
│   │   ├── rounds.py              Flight recorder: stop rule, residual register, attribution, backflow + scar gates
│   │   ├── verify_guard.py        Proves a guard can fail: reverts the fix, demands red
│   │   ├── past_bugs.py           Puts old bugs back and counts which checks notice
│   │   ├── swallow_lint.py        AST-based silent-exception-swallow ratchet
│   │   ├── interpolation_lint.py  Query-string injection guard (SQL, SPARQL, any DSL)
│   │   ├── dead_route_lint.py     Tests that cannot fail: weak assertions, dead API routes
│   │   ├── conflated_degrade_lint.py  A failed read that reads as an empty one (the quiet half of 2.7)
│   │   ├── ci_step_lint.py        Every CI step can reach the script it names (6.7)
│   │   ├── guide_lint.py          The agent guide names only paths and commands that exist (7.2)
│   │   ├── ratchet.py             Library for writing shrink-only class-invariant tests
│   │   ├── envgate.py             Pytest env-gating that audits its own skip gates
│   │   ├── claim_check.py         Ground every number in LLM-generated text
│   │   ├── golden.py              Golden-dataset gate with reasoned re-baseline
│   │   ├── detectors.py           Ready-made ratchet detectors (imports, ORDER BY)
│   │   ├── obsgate.py             Observability floor as a provenance gate (6.6)
│   │   ├── framework_only.py      Keeps this repo a framework: stdlib-only, zero deps
│   │   ├── framework_shape.py     ...and keeps it speaking its own vocabulary, not an adopter's
│   │   ├── ownership_lint.py      Refuses a stage that touches a path another agent owns (7.3)
│   │   ├── mutation_recheck.py    Replays each guard's stored mutation and demands red again (2.2)
│   │   ├── two_owner_sweep.py     Every read as every identity, with two owners' markers planted (2.1)
│   │   ├── role_matrix.py         Every declared role has a sign-in and a test that uses it (3.2)
│   │   ├── claims_register.py     Every published claim names its test, or says it is unverified (7.2)
│   │   ├── deletion_sweep.py      A delete is verified by searching every store (2.4)
│   │   ├── mcp_server.py          Optional MCP stdio server: the guards as agent-callable tools
│   │   └── corpus.py              Scorer for the defect corpus: twin verdicts, coverage floor, cross-corpus sweep
│   └── tests/                     The guards' own tests, red cases and selfcheck wiring included
├── corpus/                    Defective/clean twin manifests, the coverage floor, and improvement-round.md: the Monday loop
├── js/
│   ├── cypress/
│   │   ├── uiGuards.ts            Behavioral UI invariants: effect assertions, overprint detection
│   │   └── routeSweep.example.cy.ts
│   └── probe/
│       ├── core.mjs               The probe logic (runs in browser AND in the selftest)
│       ├── browser.mjs            Dev-only installer: console + fetch capture, state getters
│       ├── server.mjs             Local bridge, zero deps, curl-able by any agent
│       ├── mcp.mjs                Optional MCP stdio adapter (also zero deps)
│       └── selftest.mjs           Real core vs real bridge, failure paths first-class
├── ci/
│   └── guards.yml           GitHub Actions template wiring all guards into CI
├── .github/workflows/
│   └── selftest.yml         This repo's own CI - the guards guard themselves
├── examples/
│   ├── run-the-guards.sh    Ten seconds: seven planted defects, one green test suite
│   └── broken-app/          The app they live in, tests and all
├── agent/
│   ├── AGENTS.md            Drop-in operating rules for any coding agent (CLAUDE.md compatible)
│   ├── packs/               The same rules condensed: a CLAUDE.md snippet and a Cursor rules file
│   └── skills/
│       ├── robustness-loop.md     A repeatable adversarial depth sweep
│       └── ops-drill.md           Operate the system, don't read it
├── plugin/                  Claude Code plugin: the guards as session hooks, not as advice
│   ├── hooks/hooks.json           PreToolUse gates `git commit`; Stop checks the guard on HEAD
│   ├── scripts/                   The two hooks, stdlib only - and they never block when THEY fail
│   ├── guards/                    The guard programs it runs, pinned byte-for-byte to python/ by a test
│   └── skills/                    The canonical skills above, each copied beside a Claude Code wrapper
└── bootstrap.sh             Copies the pieces into your repo
```

## Who is this for

Anyone building any application with (or without) coding agents. The
layers have different reach, stated honestly:

- **Stack-agnostic** (any language, any framework): the doctrine, the
  six playbooks, the agent operating rules, the two skills, the design
  templates, the CI shape. This is most of the value.
- **Any Python codebase**: the guard toolkit (stdlib only, Python 3.9+,
  framework-free). The ratchet PATTERN ports to any language in an
  afternoon; the shipped detectors are Python.
- **Any git repository, any language**: `verify_guard.py`. It needs Python
  to *run*, not to verify - the guard command is yours (`go test ./...`,
  `npm test`, `cargo test`), so it works on any stack with commits and a
  test command.
- **Any browser app**: the runtime probe (plain ESM, bundler-agnostic,
  zero deps; the agent side is just curl).
- **Cypress projects**: `uiGuards.ts` as shipped. The guards are small
  and DOM-level, so porting to Playwright is mostly mechanical; the
  route-sweep and effect-assertion patterns carry over unchanged.

Nothing assumes our domain, our stack, or any particular agent product.

## Quickstart

```bash
git clone https://github.com/sutradharhq/sutradhar.git
cd your-project
bash ../sutradhar/bootstrap.sh .
```

Then:

1. **Give your agent the rules.** Append `agent/AGENTS.md` to your project's
   `CLAUDE.md` / `AGENTS.md` / rules file, or keep it as its own file and
   reference it. If 15KB is more than your rules file will take,
   [`agent/packs/`](agent/packs/) has the one-page condensed form for
   `CLAUDE.md` and a Cursor rules file carrying the same rules. To let the
   agent *run* the guards mid-task instead of waiting for CI, register the
   optional MCP server - `claude mcp add sutradhar -- python3
   python/sutradhar_guards/mcp_server.py` - which exposes nine guards as
   tools ([docs/design/mcp-server.md](docs/design/mcp-server.md)).

   To go further and make them **non-optional inside the session** - the
   guards gate `git commit`, and a decorative guard on HEAD is caught before
   the turn ends - install the Claude Code plugin, in two commands and no
   settings file:

   ```
   /plugin marketplace add sutradharhq/sutradhar
   /plugin install sutradhar@sutradhar
   ```

   Or `claude --plugin-dir ./plugin` from a checkout, for one session. It
   never blocks when the hook itself fails, and it will not run a
   `Guard-cmd:` trailer written by anyone but you ([plugin/README.md](plugin/README.md),
   [docs/design/agent-loop-hooks.md](docs/design/agent-loop-hooks.md)).
2. **Turn on the Python guards** (any Python backend):
   ```bash
   python scripts/swallow_lint.py src/ --update-baseline   # record today's floor
   python scripts/swallow_lint.py src/                     # gate: only shrinks from here
   python scripts/interpolation_lint.py src/ --keywords sql
   ```
   Point them at the directory your Python is in. A path holding no `.py`
   file is refused with exit 2 and a line saying nothing was scanned; it is
   never reported as OK.
3. **Turn on the UI guards** (any Cypress project): import
   `cypress/support/uiGuards.ts`, add the route sweep, and give every new
   interactive control an `expectEffect` assertion.
4. **Wire CI** from `ci/guards.yml`.
5. **Schedule the loops.** The robustness loop and the ops drill in
   `agent/skills/` are designed to be handed to an agent verbatim as
   recurring work.

Everything is copy-in, dependency-free, and yours to edit. There is no
package to install and no version to chase. The guards are plain Python
stdlib and plain TypeScript. `bootstrap.sh` records what it copied, so when
you pull a newer Sutradhar, `bash ../sutradhar/bootstrap.sh --check .` says
which release your copies came from and which of them fell behind - and
tells a stale copy from one you edited.

## The ideas that carry the weight

**Ratchets, not accumulation.** A fix ships with a guard over the whole
*class* of defect, not a pin on the instance. The guard keeps a frozen
allowlist of current violations that may only shrink; fixing one without
removing its entry fails the build, so the floor drops monotonically and the
codebase cannot quietly regrow the class. `python/sutradhar_guards/ratchet.py`
makes this a five-line test.

**Guards must be shown to fail.** A guard that has never been red is
decoration. Revert the fix: the test must go red. Weaken the seam: the
behavioral cases must go red. Our worst week shipped a tested-and-half-dead
fix precisely because its tests set internal state by hand instead of
exercising the real seam. Every guard in this repo ships with a self-check
that plants a known-bad case and requires the detector to catch it, so the
guard cannot pass vacuously.

That rule used to live on the honour system, which is the same as not
having it. Now it is a command:

```bash
python scripts/verify_guard.py --guard-cmd "pytest tests/test_tenant_scope.py"
```

It reverts the production half of your fix commit in a throwaway worktree,
keeps the tests, and reruns them. Exit 0 `VERIFIED`, exit 1 `DECORATION`,
exit 2 `INCONCLUSIVE` - and inconclusive is never reported as a pass. Add
`--expect tests/test_tenant_scope.py::test_scope_is_bound` and a red is only
`VERIFIED` when that test is among the failures, not merely something. The
tool is held to its own rule: its selfcheck builds a real guard and a
deliberately decorative one and fails unless it tells them apart.

**Honest degradation.** A failure states itself. No silent fallbacks, no
fabricated values, no `"ok"` wrapping an error, no empty list that reads as
"there is genuinely nothing here" when the truth is "the read failed".
The swallow lint is the mechanical edge of this rule.

**Effects, not existence.** A UI control that renders is not a UI control
that works. `expectEffect` snapshots the observable world (URL, DOM text,
persisted state), runs the interaction, and fails if nothing moved. The
control-that-does-nothing class ships constantly under suites that only
assert rendering.

**Measure the loop, not just the code.** Two rules in the doctrine ask
questions nobody could answer: which rules can cite a save (8.1), and when
to stop hardening (8.3). *It took us 24 rounds to ask the second one.* The
flight recorder reads your round records and computes both:

```bash
python scripts/rounds.py docs/rounds/ --floors .
```

It answers CONTINUE / REST / INSUFFICIENT on the stop rule, derives the
residual register from what is still deferred, and names the rules that have
never caught anything - but **refuses** to name deletion candidates on fewer
than five rounds, because 8.1 asks for months of silence and not a quiet
week. Findings are labelled RECORDED (a logbook, with a logbook's biases)
and floors are labelled MEASURED (sampled from the baselines, no judgement
in the loop); the report never presents one as the other.

**Drills outrank review.** Cold-start from the docs alone, restore a backup
and reconcile the counts, soak unattended, upgrade in place. Every one of
these found defects that no amount of code reading did.

**State cardinalities before building.** Every feature names the N it must
survive and its latency/memory envelope as numbers, at design time. This is
the cheapest rule in the framework and the one whose absence cost us the
most, so it is not left to good intentions: the numbers go in the design
note's frontmatter, the test reads its N from there rather than picking a
comfortable one, and the gate fails on any declared number no test enforces.

```python
def test_fleet_sweep_at_design_scale():
    with budget("fleet-sweep") as b:      # n, p95, memory from the design note
        sweep(synth_meters(b.n))          # b.n IS the declared 200,000
```

Raising the design figure automatically makes the test harder. Lowering it
is a visible diff in the note, which is exactly where that argument belongs
- rather than a quietly weakened number in a test file nobody reads.

## Provenance of this repo's own claims

Practicing what we preach (doctrine 5.1): the specific ratios quoted here
("~37 ratchet tests produced two thirds of test-driven discoveries",
"~1,400 point tests produced three", "five UI defects found by a human,
zero by the suite") are **measured counts from one deep production build
record** - 25+ robustness rounds, ~1,500 tests, built largely by agents over
hundreds of sessions - not a controlled study. The doctrine's rules and scars,
though, were distilled from a **family of independent agent-built codebases**
across different stacks and domains, recorded and anonymised in
[docs/rounds/](docs/rounds/); do not read the numbers above as the framework's
whole evidence base. The *scar stories* in DOCTRINE.md are real incidents,
genericised only enough to remove domain detail. Treat the numbers as strong
evidence from real deployments, expect your ratios to differ, and hold the
framework to its own rule 8.1: keep only what your record confirms.

## Versioning

Semver on the file contracts (CLI flags, library APIs, baseline formats,
probe endpoints), tagged releases, history in [CHANGELOG.md](CHANGELOG.md).
Copy-in users upgrade by diffing against the tag they took.

## License and attribution

Apache-2.0, Copyright 2026 Varun Mundra. Use it, fork it, sell with it. If
it saves you from shipping a silent zero, we are even.

The framework is copy-in by design and the guards are meant to be edited
freely once they are yours. Using it privately asks nothing of you. The one
thing the licence asks (section 4) is that if you **pass it on**, you keep
the copyright headers on the files you copied, the `LICENSE`, and the
[`NOTICE`](NOTICE). `bootstrap.sh` copies the notice into your repo so this
takes no effort; it is a small ask for a framework given away whole.

Built and maintained by [Varun Mundra](https://github.com/varunmundra5-stack),
distilled from a family of production builds written largely by AI agents.
Citable via [`CITATION.cff`](CITATION.cff); questions and adoption reports in
[Discussions](https://github.com/sutradharhq/sutradhar/discussions) and
[Issues](https://github.com/sutradharhq/sutradhar/issues).
