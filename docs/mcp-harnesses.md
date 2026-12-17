# Using Skyclick from any MCP harness

`skyclick mcp` is a stdio **Model Context Protocol** server (newline-delimited
JSON-RPC 2.0, standard library only). Point Claude Code, Codex, pi, Cursor or
any other MCP client at it and the harness gets the same hands and eyes that
`skyclick say` uses: the Freefall planner, local Chinese/English voice path,
Orca accessibility clicks (`orca computer click --element-index N`), and the
click-through highlight ring + HUD overlay.

Tools exposed (4):

| Tool | What it does |
|---|---|
| `skyclick_say` | Run one instruction (`text`, optional `app`, `seconds`, `wait`, `dry_run`, `no_overlay`). Default `wait=true` returns the run log tail and task state. |
| `skyclick_observe` | Inspect current state: last task/log tail, target app window + accessibility elements, optional JPEG screenshot (`include_screenshot=true`). |
| `skyclick_status` | Version, brain port state, current/last task, provider model/base URL (never the key), overlay status. |
| `skyclick_stop` | Stop the running Skyclick task and the Freefall brain started by Skyclick. |

Prerequisites: install Skyclick once (`./install.sh`, creates the
`~/.local/bin/skyclick` symlink) and make sure `skyclick doctor` is happy.
`~/.local/bin` must be on the harness's `PATH`, or use the absolute launcher
path in the config (replace `/home/you` with your home directory).

Verify the server by hand before wiring a harness:

```bash
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"1"}}}' \
  '{"jsonrpc":"2.0","method":"notifications/initialized"}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | skyclick mcp
```

You should see `skyclick_say`, `skyclick_observe`, `skyclick_status`,
`skyclick_stop` in the `tools/list` reply.

---

## Claude Code

CLI (user scope, available in every project):

```bash
claude mcp add skyclick -- ~/.local/bin/skyclick mcp
# if your shell does not expand ~ inside the stored command, use $HOME:
claude mcp add skyclick -- "$HOME/.local/bin/skyclick" mcp
```

Or a project `.mcp.json` committed next to the project:

```json
{
  "mcpServers": {
    "skyclick": {
      "command": "skyclick",
      "args": ["mcp"]
    }
  }
}
```

Or edit `~/.claude.json` (`mcpServers` key at the top level):

```json
{
  "mcpServers": {
    "skyclick": {
      "command": "/home/you/.local/bin/skyclick",
      "args": ["mcp"],
      "env": {
        "SKYCLICK_API_KEY": "your-api-key-here"
      }
    }
  }
}
```

`SKYCLICK_API_KEY` is optional here if it is already exported in the
environment or if `~/.pi/agent/models.json` has a matching provider key.

## Codex

Add to `~/.codex/config.toml`:

```toml
[mcp_servers.skyclick]
command = "skyclick"
args = ["mcp"]
# Optional: use the absolute launcher if ~/.local/bin is not on Codex's PATH
# command = "/home/you/.local/bin/skyclick"
# env = { SKYCLICK_API_KEY = "your-api-key-here" }   # or inherit from your shell
```

Check it with `codex mcp list` (or `codex mcp get skyclick`).

## pi

CLI:

```bash
pi mcp add skyclick --description "Skyclick: Linux desktop voice/agent with Orca accessibility + overlay" \
  -- ~/.local/bin/skyclick mcp
pi mcp list
```

Or edit `~/.pi/agent/mcp.json` directly:

```json
{
  "mcpServers": {
    "skyclick": {
      "command": "/home/you/.local/bin/skyclick",
      "args": ["mcp"],
      "description": "Skyclick: observe screen, say an instruction (Freefall planner + Orca accessibility executor + highlight overlay)"
    }
  }
}
```

`pi mcp list` should report `skyclick: connected, 4 tools`.

## Cursor

Project `.cursor/mcp.json` (or global `~/.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "skyclick": {
      "command": "skyclick",
      "args": ["mcp"],
      "env": {}
    }
  }
}
```

## Generic JSON (any MCP client)

```json
{
  "mcpServers": {
    "skyclick": {
      "command": "/home/you/.local/bin/skyclick",
      "args": ["mcp"],
      "env": {
        "SKYCLICK_API_KEY": "your-api-key-here",
        "DISPLAY": ":1"
      }
    }
  }
}
```

Tip: keep `DISPLAY` in `env` if the MCP client is launched from a service
manager that does not inherit your X11 session; the overlay and Orca both need
it. `SKYCLICK_API_KEY` can be omitted when it is inherited from the shell.

---

## Example prompts once connected

- `Use skyclick_status to check the brain, then skyclick_say "用计算器算 12 乘 34" and tell me the result.`
- `Call skyclick_observe with include_screenshot=true and describe what window is focused.`
- `Run skyclick_say with a Chinese instruction; if it is still running, poll skyclick_status; use skyclick_stop to cancel.`

## What a verified MCP call looks like

```text
→ initialize  (protocolVersion 2025-06-18)
← serverInfo {name: "skyclick", version: "0.2.0"}
→ tools/list
← skyclick_say, skyclick_observe, skyclick_status, skyclick_stop
→ tools/call skyclick_say {"text": "用计算器算 12 乘 34"}
← state=done, exit_code=0; log_tail ends with "task ... [done]"; Orca tree shows "12×34 = 408"
```

The same run is captured in `proof/mcp-calculator-run.log` and
`proof/mcp-tools-list.log`.
