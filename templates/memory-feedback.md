---
name: <short-kebab-or-snake-slug>
description: "<the rule as one instruction, so it can be matched when recalled>"
metadata:
  type: feedback
---

**<The rule, in one bold sentence.>**

**Why (<YYYY-MM-DD>):** <What happened, concretely. Two to four sentences: what was assumed, what
was true, what it cost. The exact file, command or number when there is one.>

**How to apply:** <The check, command or question to ask before acting. The exception, if there
is one, and how to recognise it. If a tool now enforces this rule, name the tool.>

Related: [[other-memory-name]]

<!--
Filled example:

**Never filter test output down to the summary line.**

**Why (2026-11-17):** A new test file failed to import. The output was filtered to the "passed"
line, which still said "13 passed": a file that fails to load reports no failing tests. Caught
only because a later run said "0 total".

**How to apply:** Read the full summary, including errors and "failed to run". Check the test count
went up by the number of tests added. Use the project's check command instead of a hand-made filter.
-->
