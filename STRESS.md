# Fresh-agent stress run: feature-picks-setup

Date: 10 Nov 2026. Task given to a fresh subagent that read only `skills/feature-picks-setup/SKILL.md`: dry-run setup for a pretend user (two newsletters, `eml_folder` intake, one project folder, no publish) inside a scratch home, config path via `FEATURE_PICKS_CONFIG`.

Result: it completed the dry run and produced a valid config and five data files. It guessed or nearly erred on:

| Vague spot (quoted from the first draft) | Fix made |
| --- | --- |
| `~` under a scratch home still resolves to the real home; literal `~` in config values unspecified | Rule: store absolute paths; derive defaults from the config's folder when `FEATURE_PICKS_CONFIG` is set |
| "Do not guess any answer" vs "default in brackets" | Defaults apply only when the user accepts them; silence means ask again |
| Newsletter short-name format unspecified | Lowercase slug rule, shown to the user |
| `eml_folder` existence not checked or created | Offer to create it; empty is fine |
| All comparison folders dropped, or reading `~/.claude` allowed? | Empty list warning; reading is fine, writing is not |
| "the four files" count wrong; `sources.md` missing from it | Done-means lists all five data files |
| `sources.example.md` path unresolved, "find under the plugin folder" undefined | No disk search; write a one-line placeholder and tell the user |
| `artifact_url` written twice, but "matches what the user approved" | Second write named as a single-field change |
| Step 5 "stop" ambiguous when Artifact tool is missing | Skip the artifact check, still give next steps |
| Eml count of 0, and artifact check when publish declined | 0 is "folder empty"; declined is "skipped" |
| Installer command when `${CLAUDE_PLUGIN_ROOT}` is unsubstituted | Fallback wording given |

Not re-run after the fixes (one stress run was requested).
