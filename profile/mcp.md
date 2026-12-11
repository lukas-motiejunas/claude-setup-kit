# MCP servers (all optional)

An MCP server gives Claude extra tools: a browser it can drive, a documentation index, a
tracker. Every server is code that runs as you, with your network. Add one only when a real
task needs it, and on a work PC only with IT's yes (see the README).

## The commands (from `claude mcp --help` and `claude mcp add --help`, Claude Code 2.1.345)

| What | Command |
|---|---|
| Add a local (stdio) server | `claude mcp add <name> -- <command> [args...]` |
| Add a remote (HTTP) server | `claude mcp add --transport http <name> <url>` |
| Scope | `-s local` (default: you, this project) · `-s project` (a shared `.mcp.json`) · `-s user` (you, every project) |
| Environment for the server | `-e KEY=value` (never paste a secret into a command you'll share) |
| List / inspect / remove | `claude mcp list` · `claude mcp get <name>` · `claude mcp remove <name>` |
| Sign in to an HTTP server | `claude mcp login <name>` or `/mcp` in a session |
| One-off for a single run | `claude --mcp-config <file.json> --strict-mcp-config` |

`.mcp.json` servers in a repo are not started until you approve them (`claude mcp list` shows
"Pending approval"). That's a fence: a cloned repo can't start code on your machine by itself.

## Candidates

| Server | What for | How to add (check the project's own README for the current command) |
|---|---|---|
| **Chrome DevTools MCP** (a browser devtools server) | Drive a browser: console, network, performance, screenshots. Run it **headless**, or it opens windows on your screen. | `claude mcp add chrome-devtools -s user -- npx chrome-devtools-mcp@latest --headless` (unverified here: the package name and flag are from its README as recalled; needs Node) |
| **Playwright MCP** | Browser automation by accessibility tree; good for clicking every control for real. | `claude mcp add playwright -s user -- npx @playwright/mcp@latest --headless` (unverified here; needs Node) |
| **context7** | Current library docs. Easiest through the plugin (`plugins.md`), which brings its own server. | via the plugin |
| **Microsoft Learn docs** | Official Microsoft / .NET / Azure documentation search. | `claude mcp add --transport http microsoft-learn https://learn.microsoft.com/api/mcp` (unverified here) |

Nothing personal goes into this file or into a shared `.mcp.json`: no tokens, no private URLs.
A server that needs a token reads it from your environment (`-e` at add time, from your own
secret store), never from a committed file.

## Why "optional" is the default

- Every server's tools cost context in every session. `claude plugin details` / `/context`
  show the cost.
- A browser server is the easiest way to flash your screen. The rule is still: headless, or
  ask first.
- The kit's screenshot path (`verify-before-done`) needs no MCP at all: headless Edge or Chrome
  from the command line.
