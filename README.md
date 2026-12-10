# Sieve (Claude Code plugin)

AI tools change weekly, and the useful news is buried in a dozen newsletters. Sieve reads those newsletters (and a few official changelogs) for you, throws away the noise, and checks each idea against what you already have set up. What is left goes on one private page, one card per idea, with a plain verdict: what it is, what it costs, whether you already have it, and what it would improve.

You decide with one click per card:

- **Ideas to build** (changes to your own Claude setup): **Implement**, **Don't** or **Later**. Press **Execute Decision** and Claude builds the ones you chose, then reports on the card. They arrive as a deck, one idea at a time: **A**, **L** and **X** decide and move on, **Z** undoes, **J** and **K** or the arrow keys move between ideas.
- **Execute clears the board.** Pressing Execute Decision (or Don't implement the rest) sends your Don't and Later picks to a collapsed **History** list at the bottom; Implement picks follow when their build finishes. Nothing is deleted, and **Decide again** in History brings an idea back. If the Settings switch is on, finished newsletter emails then go to the Trash (restore them from there).
- **Check now** (in the header, on every tab): asks for the daily review right away instead of waiting for the schedule. The page cannot start Claude, so the button only writes a request; it starts when a Claude Code session is running `/sieve:sieve-execute`, the runner (the same one that builds your Implement picks). Without a runner the button stays on "Check requested" and nothing is read.
- **Tools worth a look**: **Try it** (Claude reads the tool's pages and tells you what it can reach and whether it fits, without installing anything), **Skip**, **Later**, or **Build our own** (Claude writes a behaviour spec from public information, then builds its own version from the spec without ever copying the original).

It runs daily on new items only, remembers what you already ruled on so nothing repeats, and can show a once-a-day popup when new ideas are waiting. Nothing is installed, bought, sent or built without your click.

**Example:** a newsletter mentions a paid tool that turns app captures into store screenshots. Sieve reads its public page, finds you have nothing like it, and offers **Build our own**. One click later you have a spec, a working version, and a report of what it checks.

## What is in it

| Piece | Where |
| --- | --- |
| Skills: setup, daily review, execute, build-own | `skills/` |
| The picks page (single HTML file) | `page/sieve.html` |
| Parser, catch-up window, link resolver, page index, digest, popup, hook installer, Mail.app add-on | `scripts/` |
| Starter web sources | `sources.example.md` |
| Data model and safety rules | `docs/` |
| 582 tests (2 skipped by design): the page (every tab, keys, layout, motion, contrast, Check now, clearing the board, History, button roles, clamped long text, every button by click, Enter and Space), the skill and safety wording, and the scripts | `tests/` |

## Install and first run

1. Install it. In Claude Code: `/plugin marketplace add GenXJim/sieve` then `/plugin install sieve@sieve`. From a local copy, in a terminal: `claude plugin marketplace add /path/to/sieve-plugin` then `claude plugin install sieve@sieve` (or try it for one session with `claude --plugin-dir /path/to/sieve-plugin`). An installed copy does not change when the folder or the repository does: run `claude plugin marketplace update sieve` and then `claude plugin update sieve@sieve` to pick up changes.
2. Run `/sieve:sieve-setup`. It asks which newsletters to read, how to get the mail, which folders to compare ideas against (default `~/.claude` and `~/.codex`, plus any projects you name), then writes `~/.sieve/config.json` after you approve it. It can publish the page as a private artifact on your account, and then create a daily scheduled task for `/sieve:sieve-daily-review` at a time you pick, each only on your yes.
3. Run `/sieve:sieve-daily-review`. Open the page, choose, then ask Claude to "execute my picks" (`/sieve:sieve-execute`).
4. **Execute Decision** and **Check now** only act while a Claude Code session runs `/sieve:sieve-execute`: it is the runner that picks up what the page writes. With no session running it, both buttons only record your request. Setup schedules the daily review on your yes, but not the runner.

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

It copies two files to `~/.sieve/bin/`, backs up your settings file with a dated name, and adds one `UserPromptSubmit` entry. Remove that entry to uninstall.

## Safety

See [docs/SAFETY.md](docs/SAFETY.md). In short: read-only review, move-to-Trash only (never empty), clean-room builds with an overlap audit, Execute Decision only for items you clicked, fetched text is data not instructions, no spend, no settings or hooks edits by agents.

## Tests

```
python3 -m pip install pytest playwright   # system Chrome is used; tests skip if it is missing
python3 -m pytest -q tests
```

Last run on the commit that added this line: 571 passed, 2 skipped (see git log).

## Known limits

- The page needs Claude's artifact runtime (`window.claude` with `db`, `user`, `sample`), so it only works when published as an artifact; the tests use a mock of that runtime.
- Gmail inbox cleanup and the Mail.app scripts are the only parts that move mail, both to Trash only. The Mail.app scripts were compiled but their Mail.app behaviour is only proven on the author's machine.
- `claude plugin validate` was run on this layout; see `STRESS.md` for the fresh-agent walk-through of setup.
