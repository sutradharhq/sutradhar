#!/usr/bin/env python3
# Copyright 2026 Varun Mundra. Licensed under the Apache License, Version 2.0.
# Part of Sutradhar: https://github.com/sutradharhq/sutradhar
"""Guard: a deletion is verified by searching for what was deleted (2.4).

*Scar: a delete receipt was issued while other stores still held the
record. The erased record then came back with the next routine write.*

The delete step's own answer is not evidence. This plants a unique marker,
checks that every store's search can find it, deletes, searches every store,
runs the product's normal write path once more, and searches again.

    from sutradhar_guards.deletion_sweep import Store, sweep_deletion

    result = sweep_deletion(
        stores=[Store("primary", search=find_in_primary),
                Store("cache", search=find_in_cache),
                Store("audit log", search=find_in_log,
                      not_planted="holds ids only, never the record")],
        declared=stores_the_code_knows(),   # names, read from the code
        plant=plant, delete=delete, write=run_the_normal_write)
    result.assert_deleted()

  * `plant(marker)` puts a record carrying the marker in through the real path.
  * `search(marker)` returns something truthy when the store holds it, and
    raises when the store cannot be reached. Never return False for an error.
  * `delete(marker)` returns True when the product reports success. It waits
    for any background work the product counts as part of the delete.
  * `write()` runs the routine job that follows. It must not plant the marker.
  * `declared` is every store the code can write to. Read it from the code (a
    settings table, a client registry), or the map only checks itself.

One status per store:

    CLEAN                 found before the delete, gone after it, still gone
                          after the next write.
    HELD_AFTER_DELETE     the delete left it there.
    RETURNED_AFTER_WRITE  the delete removed it and the write brought it back.
    UNMAPPED              the code declares the store and the map lacks it.
    BLIND                 the search did not find the planted marker, or found
                          it before it was planted. It cannot show a deletion.
    COULD_NOT_SEARCH      the search raised. Not the same as gone.
    NOT_PLANTED           declared to hold no copy, with the reason, and no
                          copy was found at any point.

A delete step that reported success while a store still held the marker is a
FALSE RECEIPT, and is reported in those words on its own line.

As a command, give it a Python file that defines STORES, DECLARED_STORES,
`plant`, `delete` and `write`. The file is run as you, so it is your code:

    python deletion_sweep.py --harness tests/deletion_harness.py
    python deletion_sweep.py --selfcheck

Point it at a test system. It writes and deletes a record.

Exit 0 DELETED, 1 NOT_DELETED (held, returned, unmapped, or a false receipt),
2 COULD_NOT_TELL. 2 is never a pass.
"""
from __future__ import annotations

import argparse
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

DELETED = "DELETED"
NOT_DELETED = "NOT_DELETED"
COULD_NOT_TELL = "COULD_NOT_TELL"
EXIT = {DELETED: 0, NOT_DELETED: 1, COULD_NOT_TELL: 2}

CLEAN = "CLEAN"
HELD_AFTER_DELETE = "HELD_AFTER_DELETE"
RETURNED_AFTER_WRITE = "RETURNED_AFTER_WRITE"
UNMAPPED = "UNMAPPED"
BLIND = "BLIND"
COULD_NOT_SEARCH = "COULD_NOT_SEARCH"
NOT_PLANTED = "NOT_PLANTED"

_FAILING = frozenset({HELD_AFTER_DELETE, RETURNED_AFTER_WRITE, UNMAPPED})
_UNKNOWN = frozenset({BLIND, COULD_NOT_SEARCH})


@dataclass(frozen=True)
class Store:
    """One place a record can live. `not_planted` is the reason this store
    should never hold a copy; leave it empty for a store that should."""
    name: str
    search: Callable
    not_planted: str = ""


@dataclass
class DeletionResult:
    marker: str
    stores: dict = field(default_factory=dict)    # name -> (status, detail)
    problems: list = field(default_factory=list)  # why the run proves nothing
    false_receipt: str = ""

    @property
    def verdict(self) -> str:
        found = {status for status, _ in self.stores.values()}
        if found & _FAILING:
            return NOT_DELETED
        return COULD_NOT_TELL if self.problems or found & _UNKNOWN else DELETED

    @property
    def exit_code(self) -> int:
        return EXIT[self.verdict]

    def summary(self) -> str:
        lines = ["[deletion-sweep] {}: marker {}, {} store(s)".format(
            self.verdict, self.marker, len(self.stores))]
        lines += ["  {:<20} {}{}".format(status, name, ": " + detail if detail else "")
                  for name, (status, detail) in self.stores.items()]
        if self.false_receipt:
            lines.append("  FALSE RECEIPT: " + self.false_receipt)
        lines += ["  not shown: " + p for p in self.problems]
        return "\n".join(lines)

    def assert_deleted(self) -> None:
        if self.verdict != DELETED:
            raise AssertionError(self.summary())


def sweep_deletion(stores: Iterable, declared: Iterable, plant: Callable,
                   delete: Callable, write: Callable,
                   marker: str = "") -> DeletionResult:
    """Plant, search, delete, search, write, search. One status per store."""
    stores, declared = list(stores), list(declared)
    result = DeletionResult(marker or "sweep" + uuid.uuid4().hex)
    names = [s.name for s in stores]
    for name in declared:
        if name not in names:
            result.stores[name] = (UNMAPPED, "declared by the code, not in the map")
    if not declared:
        result.problems.append("the code declares no stores, so whether the map "
                               "is complete is unknown")
    if len(set(names)) != len(names):
        result.problems.append("two stores share a name")
    if all(s.not_planted for s in stores):
        result.problems.append("no store is expected to hold the record")
    if result.problems:
        return result

    def settle(store: Store, status: str, detail: str = "") -> None:
        result.stores.setdefault(store.name, (status, detail))

    def search_all() -> dict:
        """Every store not settled yet. One that raises is settled here."""
        held: dict = {}
        for s in stores:
            if s.name in result.stores:
                continue
            try:
                held[s.name] = bool(s.search(result.marker))
            except Exception as exc:  # the caller's code: any type can arrive
                settle(s, COULD_NOT_SEARCH, "{}: {}".format(type(exc).__name__, exc))
        return held

    def step(name: str, run: Callable):
        try:
            return run()
        except Exception as exc:  # the caller's code: any type can arrive
            result.problems.append("the {} step failed: {}: {}".format(
                name, type(exc).__name__, exc))
        return None  # no answer: the problem recorded above is the verdict

    held = search_all()
    for s in stores:
        if held.get(s.name):
            settle(s, BLIND, "found the marker before it was planted")
    step("plant", lambda: plant(result.marker))
    held = search_all()
    for s in stores:
        if s.name in held and not s.not_planted and not held[s.name]:
            settle(s, BLIND, "did not find the planted marker")
        elif held.get(s.name) and s.not_planted:
            # It does hold a copy, so from here it is held to the same test.
            result.problems.append("{} was declared to hold no copy ({}) and "
                                   "does".format(s.name, s.not_planted))
    if result.problems and not any(held.values()):
        return result  # nothing was planted, so there is nothing to delete

    receipt = step("delete", lambda: delete(result.marker))
    held = search_all()
    left = [name for name, there in held.items() if there]
    for s in stores:
        if held.get(s.name):
            settle(s, HELD_AFTER_DELETE)
    if receipt and left:
        result.false_receipt = ("the delete step reported success while {} "
                                "store(s) still held the marker: {}".format(
                                    len(left), ", ".join(left)))

    step("write", write)
    held = search_all()
    for s in stores:
        if held.get(s.name):
            settle(s, RETURNED_AFTER_WRITE)
        else:
            settle(s, NOT_PLANTED if s.not_planted else CLEAN, s.not_planted)
    return result


# ── selfcheck ───────────────────────────────────────────────────────────────

def _product(leaves: tuple = (), returns: tuple = (), blind: tuple = (),
             down: tuple = (), declared: tuple = ("primary", "cache")) -> dict:
    """A two-store product with the named defects, as `sweep_deletion` args."""
    data: dict = {"primary": set(), "cache": set()}
    planted: list = []

    def search_in(name):
        def search(marker):
            if name in down:
                raise ConnectionError("store is down")
            return name not in blind and marker in data[name]
        return search

    def plant(marker):
        planted.append(marker)
        for rows in data.values():
            rows.add(marker)

    def delete(marker):
        for name, rows in data.items():
            if name not in leaves:
                rows.discard(marker)
        return True

    def write():
        for name in returns:
            data[name].update(planted)

    return {"stores": [Store(n, search_in(n)) for n in data],
            "declared": declared, "plant": plant, "delete": delete,
            "write": write}


def selfcheck() -> bool:
    """A sound product and one of each defect. A blind search is not a pass."""
    problems: list = []
    for label, defects, verdict, status in (
            ("a sound delete", {}, DELETED, CLEAN),
            ("a copy left in the cache", {"leaves": ("cache",)},
             NOT_DELETED, HELD_AFTER_DELETE),
            ("a copy the next write brings back", {"returns": ("cache",)},
             NOT_DELETED, RETURNED_AFTER_WRITE),
            ("a blind search", {"blind": ("cache",)}, COULD_NOT_TELL, BLIND),
            ("a store that is down", {"down": ("cache",)},
             COULD_NOT_TELL, COULD_NOT_SEARCH)):
        got = sweep_deletion(**_product(**defects))
        if got.verdict != verdict or got.stores["cache"][0] != status:
            problems.append("{}: expected {} and {}, got {}".format(
                label, verdict, status, got.summary()))
        if bool(got.false_receipt) != (status == HELD_AFTER_DELETE):
            problems.append("{}: the false receipt line is wrong: {}".format(
                label, got.summary()))
    got = sweep_deletion(**_product(declared=("primary", "cache", "index")))
    if got.verdict != NOT_DELETED or got.stores["index"][0] != UNMAPPED:
        problems.append("a store missing from the map was not caught: "
                        + got.summary())
    for p in problems:
        print("[deletion-sweep] SELFCHECK FAILED: " + p)
    if not problems:
        print("[deletion-sweep] selfcheck ok: a copy left behind and its false "
              "receipt, a copy the next write brought back and an unmapped "
              "store were caught, a sound delete passed, and a blind search and "
              "an unreachable store were not counted as gone")
    return not problems


# ── CLI ─────────────────────────────────────────────────────────────────────

def _load(path: Path):
    import importlib.util

    spec = importlib.util.spec_from_file_location("deletion_harness", path)
    if spec is None or spec.loader is None or not path.is_file():
        raise ValueError("{} is not a Python file".format(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    missing = [n for n in ("STORES", "DECLARED_STORES", "plant", "delete", "write")
               if not hasattr(module, n)]
    if missing:
        raise ValueError("{} does not define {}".format(path, ", ".join(missing)))
    return module


def main(argv: list | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or "--selfcheck" in argv:
        return 0 if selfcheck() else 1
    ap = argparse.ArgumentParser(
        prog="deletion_sweep.py", allow_abbrev=False, description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--harness", required=True, type=Path)
    args = ap.parse_args(argv)
    # So `from deletion_sweep import Store` in the harness finds this module.
    sys.modules.setdefault("deletion_sweep", sys.modules[__name__])
    try:
        h = _load(args.harness)
        result = sweep_deletion(h.STORES, h.DECLARED_STORES, h.plant, h.delete,
                                h.write)
    except Exception as exc:  # the caller's file: any type can arrive
        print("[deletion-sweep] could not run: {}: {}".format(
            type(exc).__name__, exc), file=sys.stderr)
        return 2
    print(result.summary())
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
