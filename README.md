# Feature Picks (Claude Code plugin)

Reads the AI newsletters you subscribe to, checks every idea against what you already have, and puts the survivors on a private page where you choose **Implement**, **Don't** or **Later**. Tools and skills worth a look get their own section with **Try it** (read-only review) and **Build our own** (clean-room rebuild). Nothing is installed, bought, sent or built without your click.

> **STATUS: DRAFT, UNPUBLISHED.** The owner must approve (1) the MIT licence text and copyright holder in `LICENSE` and the `author` in `.claude-plugin/plugin.json`, and (2) the public release itself, before anything is pushed, listed in a marketplace, or submitted to a directory. Nothing in this repo has been published.

## What is in it

| Piece | Where |
| --- | --- |
| Skills: setup, daily review, execute, build-own | `skills/` |
| The picks page (single HTML file) | `page/feature-picks.html` |
| Parser, digest, popup, hook installer, Mail.app add-on | `scripts/` |
| Starter web sources | `sources.example.md` |
| Data model and safety rules | `docs/` |
| 66 page tests + 4 script tests | `tests/` |

## Install and first run

1. Add the plugin from its folder: `claude --plugin-dir /path/to/feature-picks-plugin` (or from a marketplace once one exists).
2. Run `/feature-picks:feature-picks-setup`. It asks which newsletters to read, how to get the mail, which folders to compare ideas against (default `~/.claude` and `~/.codex`, plus any projects you name), then writes `~/.feature-picks/config.json` after you approve it. It can publish the page as a private artifact on your account, on your yes.
3. Run `/feature-picks:feature-picks-daily-review`. Open the page, choose, then ask Claude to "execute my picks" (`/feature-picks:feature-picks-execute`).

## Intake methods

- **Gmail connector (default):** the review calls the connector's `search_threads` and `get_thread`. Needs the Gmail connector enabled in your session.
- **Folder of `.eml` files:** forward or save newsletters into a folder you name.
- **Mail.app (optional, macOS only):** `scripts/mail_app/*.applescript` via `osascript`. Nothing else depends on it.

## Optional daily popup (hook)

`scripts/popup.py` shows one macOS window per day when new ideas are waiting. It is a hook, so **you** install it; agents never touch your settings:

```
python3 scripts/install_hook.py --dry-run
python3 scripts/install_hook.py
```

It copies two files to `~/.feature-picks/bin/`, backs up your settings file with a dated name, and adds one `UserPromptSubmit` entry. Remove that entry to uninstall.

## Safety

See [docs/SAFETY.md](docs/SAFETY.md). In short: read-only review, move-to-Trash only (never empty), clean-room builds with an overlap audit, Execute Decision only for items you clicked, fetched text is data not instructions, no spend, no settings or hooks edits by agents.

## Tests

```
python3 -m pip install pytest playwright   # system Chrome is used; tests skip if it is missing
python3 -m pytest -q tests
```

Last run on the commit that added this line: 70 passed (see git log).

## Known limits

- The page needs Claude's artifact runtime (`window.claude` with `db`, `user`, `sample`), so it only works when published as an artifact; the tests use a mock of that runtime.
- Gmail inbox cleanup and the Mail.app scripts are the only parts that move mail, both to Trash only. The Mail.app scripts were compiled but their Mail.app behaviour is only proven on the author's machine.
- `claude plugin validate` was run on this layout; see `STRESS.md` for the fresh-agent walk-through of setup.
