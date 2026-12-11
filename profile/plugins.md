# Plugins: what to add, and the exact commands

A **plugin** bundles skills, hooks, agents and sometimes MCP servers. Plugins come from
**marketplaces**: git repos with a manifest that lists plugins. You add a marketplace once, then
install plugins from it as `plugin@marketplace`.

## The commands (from `claude plugin --help`, Claude Code 2.1.345)

| What | Command |
|---|---|
| Add a marketplace (GitHub `owner/repo`, a URL or a path) | `claude plugin marketplace add <source>` |
| List marketplaces | `claude plugin marketplace list` |
| Refresh marketplaces | `claude plugin marketplace update` |
| Install | `claude plugin install <plugin>@<marketplace>` |
| See what is installed | `claude plugin list` |
| A plugin's parts and its token cost | `claude plugin details <name>` |
| Switch off / on without uninstalling | `claude plugin disable <plugin>` / `claude plugin enable <plugin>` |
| Update (restart the session after) | `claude plugin update <plugin>` |
| Remove | `claude plugin uninstall <plugin>` |
| Validate a plugin, a marketplace or a skills folder | `claude plugin validate <path>` |
| Inside a session | `/plugin` |

`install.py --plugins` runs the `default: true` lines of `plugins.json` for you, against the
same config dir it installs into. Without `--apply` it only prints them. They need the network
(GitHub). On a work PC, see the README's work-PC section first.

## The set

| Plugin | Why | Default |
|---|---|---|
| `superpowers@claude-plugins-official` | Process skills: brainstorm, then spec, plan, test-first, verify before claiming done. It's a gate before building: you're the architect, and a two-minute brainstorm question costs less than a rebuilt feature. The author changed one default: **work inline**, so the chat visibly moves; background agents only for truly parallel work, announced up front. | yes |
| `context7@claude-plugins-official` | Current library documentation through an MCP server, instead of the model's memory of an API. It may ask you to authenticate its server: `/mcp` in a session. | yes |
| `frontend-design@claude-plugins-official` | Better UI work. Pair it with the screenshot step in `verify-before-done`. | yes |
| `security-guidance@claude-plugins-official` | Security review guidance while editing. | yes |
| `claude-md-management@claude-plugins-official` | Audits and revises CLAUDE.md files. | optional |
| `typescript-lsp@claude-plugins-official` | Language server for TypeScript projects (also `csharp-lsp`, `rust-analyzer-lsp`). | optional |
| `code-simplifier`, `skill-creator` (`@claude-plugins-official`) | Clean-ups; writing and testing your own skills. | optional |
| `paysera-checkout@paysera-skills` | **An example of a company marketplace.** `paysera/skills` is public and MIT-licensed. Read it as a design lesson: the fence is written in the skill ("write code, don't run payments; never ask for or print the secret"), the person confirms money, and a weekly CI job checks the skill's names against the public API docs. | optional |

Company marketplace, the pattern:

```powershell
claude plugin marketplace add paysera/skills
claude plugin install paysera-checkout@paysera-skills
claude plugin list
```

## Where these names come from (honesty)

The kit's build PC had no network beyond PyPI, so no marketplace was fetched and no plugin was
installed during the build. The ids come from two real sources: the author's laptop settings
(`learning/extras/orchestrator-kit/settings/global-settings.sanitised.json`, `enabledPlugins`),
and the course (`learning/03-skills-and-plugins.md`), which checked them against the docs
in Dec 2026. Marked **(unverified on this build)** in STATUS.md. If `plugin install` says the
marketplace is unknown, run `claude plugin marketplace add anthropics/claude-plugins-official`
first.

## An installed plugin that never fires is a defect

If a plugin never shows up in your sessions, find out why before you remove it: a missing
binary, a failed auth, a disabled entry. `claude plugin list`, `claude plugin details <name>`,
then `claude --debug=hooks` for its hooks. One "remove the unused plugins" clean-up on the
author's setup found that every "unused" plugin was broken, not unwanted.
