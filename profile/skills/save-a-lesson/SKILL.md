---
name: save-a-lesson
description: Use when something went wrong and was corrected, when the user says "remember this" or "save that as a rule", or when the same mistake happened twice - to save a memory file with the rule, a dated Why (what happened, what it cost) and a How to apply, and to decide whether the rule should become a tool instead.
---

# Save a lesson, with its Why

Claude has no memory between sessions; memory is files. A rule without its cause gets argued
away the first time it seems harmless. A rule with its cause can't be skipped without arguing
with the evidence.

Template: `templates/memory-feedback.md` in the setup kit.

## Where

Auto memory: `<config dir>/projects/<project>/memory/`, one file per lesson, plus `MEMORY.md`
as the index (one line per memory). The index is loaded at session start, up to its first 200
lines / 25 KB (from the docs, as the course recorded them in Dec 2026), so keep it short.

## The shape

```markdown
---
name: <short-kebab-or-snake-slug>
description: "<the rule as one instruction, so it can be matched when recalled>"
metadata:
  type: feedback        # or: user | project | reference
---

**<The rule, in one bold sentence.>**

**Why (<YYYY-MM-DD>):** <what happened, concretely: what was assumed, what was true, what it
cost. The exact file, command or number when there is one. Two to four sentences.>

**How to apply:** <the check, command or question to ask before acting, and the exception if
there is one, with how to recognise it.>

Related: [[other-memory-name]]
```

## Steps

1. **Search first.** Is there already a memory that covers this? Update it instead of adding
   a twin. If an old memory turned out wrong, fix or delete it; don't leave both.
2. Read the clock for the date. Never write a date from memory.
3. Write the file. The Why names a real event ("the pushed commit didn't compile; six files
   edited, three staged"), never a vague preference ("user prefers short answers").
4. Add one line to `MEMORY.md`: `- [Title](file.md) - one-line hook`. Edit the index with a
   read-modify-write that checks the old line exists exactly once, never with `sed` (a `#` in
   the text once turned every line of an index into the same line).
5. Show the person the file.
6. **Is this the second time?** A rule broken twice becomes a tool: a hook, a script, a deny
   rule, a test, a CI check. Say so, and propose the tool. Write in the memory which tool now
   enforces it, so the memory points at the fence.

## What does not belong in memory

- Events and history: those go in a dated journal or the notes file. Memory holds rules.
- What the code or git log already says.
- Secrets, tokens, other people's private details.
- Open-branch state: that's the restart-proof notes file.
