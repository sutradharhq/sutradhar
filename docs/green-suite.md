# When a green suite hides a broken product

A product with a large guard suite, partly mutation-verified, was operated for
one day on an isolated copy with made-up data. Many defects were found.
The suite was green on the same code the whole time. This page is the failure
pattern behind that, five guards that answer it, and the order to adopt them.

## The pattern

A suite can go on passing after it has stopped saying anything. Six ways it did:

| What happened | Why it stayed green | The guard |
|---|---|---|
| Many deliberate breaks left their guard green | Each guard was proven once, on the day it shipped, and never again | `mutation_recheck.py` |
| The routes that leaked were the ones with no owner argument | The guard found its class by looking for the argument the fix had added | `two_owner_sweep.py` |
| Several of the worst defects had a test nearby | Its fixture held one owner's data, so no leak could show | `two_owner_sweep.py` |
| Some roles could not open their own landing screen | Those roles had no test sign-in | `role_matrix.py` |
| Published claims described controls no code performs | Nothing compared the documents with the product | `claims_register.py` |
| A delete was confirmed while other stores still held the record | The test believed the receipt | `deletion_sweep.py` |

The common thread: **each check was asked whether it passed, and never whether
it could have failed.**

## Before the guards: use the product

A short spell of ordinary use found more than the suite had. No
guard here replaces that. Run the [drills](operations.md) first, sign in as
every role, and let what you find decide which of these to adopt first.

## The order to adopt them

Cheapest and widest first. Each one stands on its own.

### 1. Role matrix

An hour of work, and it tells you which parts of the product no test has seen.

```bash
python tests/sutradhar/role_matrix.py --roles-file roles.txt --tests tests/
```

Print `roles.txt` from the policy the product enforces. For each role the guard
wants a sign-in named `sign_in_as_<role>` and a test that uses it. In other
languages, or in a test that loops over roles, use the comments
`role-signin: <role>` and `role-test: <role>`. A comment is a person's word;
the report says how many roles rest on one.

Known gaps go on an allowlist that only shrinks. Make each role's first test
assert that it lands on its own screen.

### 2. Two-owner sweep

Start with the list. It needs only a route table and reads no code:

```bash
python tests/sutradhar/two_owner_sweep.py --routes routes.txt --owner-param owner_id
```

```
GET  /records   owner_id limit
GET  /export
POST /search    owner_id query  [read]
```

`GET /export` is a finding: it reads, and takes no owner. Perhaps it takes the
owner from the session, which is fine and belongs on the allowlist. The sweep
is what proves it. Build one fixture with two owners and every role, plant a
marker in each owner's data, and call everything as everyone:

```python
from sutradhar.two_owner_sweep import Identity, sweep

def test_no_read_crosses_owners(app):
    sweep(operations=app.read_operations(),
          identities=[Identity("ann", "a", "viewer"), Identity("bob", "b", "viewer")],
          markers={"a": "mark-a-7f3k2q", "b": "mark-b-9x1m5t"},
          fetch=lambda op, who: app.call(op, who)).assert_isolated()
```

It refuses to pass when it could not have seen a leak: fewer than two owners,
an operation where an owner never saw their own marker, a skip with no reason.
`sweep_destructive` does the same for an undo or a delete.

### 3. Mutation recheck

`verify_guard.py` proves a guard on the commit that ships it. This keeps the
proof and runs it again:

```bash
python scripts/mutation_recheck.py --registry mutations.json --changed-since main
python scripts/mutation_recheck.py --registry mutations.json --sample 5
```

Run the first on every pull request and the whole registry on a schedule. Start
with the guards you would least like to be wrong about. Each entry is the file,
the exact text, its replacement, and the command that must go red. When the
text is gone the entry is `STALE`, which fails: the proof has to follow the
code. This repository's own registry is
[python/mutations.json](../python/mutations.json).

### 4. Deletion sweep

For any product that promises to erase something. It needs a search for every
store, so it takes the longest to write:

```bash
python tests/sutradhar/deletion_sweep.py --harness tests/deletion_harness.py
```

It plants a marker, checks that each store's search can see it, deletes,
searches every store, runs the next routine write, and searches again. Read the
list of declared stores from the code. A store the code knows and the map lacks
is a failure, and so is a receipt issued while a copy remained.

### 5. Claims register

Last, because an honest register needs the other four to point at:

```bash
python scripts/claims_register.py --register claims.json --scan site/
```

Every sentence that tells a customer what the product does gets a row: the
exact words, where they are published, and the test that would fail if they
were untrue. A claim with no test is `unverified`. That is an honest answer in
the register, and `--fail-unverified` keeps it off the page.

It is not [`claim_check.py`](ai-llm.md), which checks the numbers in text a
model has just generated. This one checks sentences people wrote, in CI.

## Reading the results

All five keep "could not tell" apart from pass and from fail, as exit code 2.
Treat it as a red. A sweep that could not see is how a suite got here.

| Exit | Meaning |
|---|---|
| 0 | checked, and nothing found |
| 1 | a finding, or an allowlist entry that is no longer true |
| 2 | could not tell |

One exception, stated in its output: `mutation_recheck.py --changed-since` that
selects no entry exits 0 and says nothing was checked.

## What these do not cover

Still sentences, with no guard here:

- **Constructed truth.** Expected values taken from the code's own output pass
  a figure that is 100 times too large. Build the input so the right answer is
  chosen first.
- **Missing data that looks like improvement.** A before-and-after measure has
  to show its coverage of both periods.
- **Security state in a cache.** Name what sign-out and lockout do when the
  cache is down, and test it.
- **Operations nobody calls.** Count them, and make the number go down.
- **Gates that cannot block.** Say, for each gate, what stops the merge.

The rows behind this page are B-109 to B-124 in [backflow.md](backflow.md).
