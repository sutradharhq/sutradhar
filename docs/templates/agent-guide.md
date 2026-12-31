# <Project name>: guide for coding agents

<!-- Copy this to CLAUDE.md or AGENTS.md at the root of your repository and
     fill it in. Delete these comments as you go.

     A guide is a map, not a diary. It holds what is true of the tree right
     now: where things are, how to run them, what must not break, where
     decisions live. No status, no plans, no history. Those go stale in days,
     and a stale guide is read and trusted at the start of every session.

     `guide_lint.py` checks this file mechanically: every path in backticks
     or a link must exist, every command must find its script, make target
     or package script, and the file must stay under its line cap (200 by
     default). Name files in OTHER repositories by URL or full path, not as
     paths in this one. -->

If your change makes a line here wrong, fix that line in the same commit.

## Layout

<!-- One line per top-level directory that matters. Real paths, in
     backticks, so the guard can check them. -->

- `<dir>/`: <what lives here>
- `<dir>/`: <what lives here>

## Run and test

<!-- The exact commands, copied from a terminal that just ran them. One
     block, from the repository root unless a `cd` says otherwise. -->

```bash
<install command>
<test command>
<lint command>
```

## Rules that must not be broken

<!-- The few invariants a change must never violate, each one line, each
     enforced by something you can name (a test, a guard, a hook). A rule
     with no enforcement belongs in your decision record until it has one. -->

- <rule>, enforced by `<test or guard>`

## Where decisions are recorded

<!-- One pointer, not the decisions themselves. -->

- `<decision record>`
