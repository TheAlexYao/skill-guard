# Skill Guard

Run `python3 -I setup.py` with Python 3.9+ and put `~/.local/bin` first on PATH. Check with `which -a skills npx bunx npm bun`. Rerun setup after changing runtimes. The generated shims refer to this checkout and the original executables.

Use `skill-guard check vercel-labs/agent-skills --skill web-design-guidelines` for a dry run. Replace check with add or update for a project install under .agents/skills. Append -g for the shared user folder. Use the upstream folder name. Only explicitly requested, unchanged guard-managed skills can be updated. Existing unmanaged installs stay in place. Review the publisher, exact repository and contents before expanding TRUSTED in guard.py.

The shims route direct skills commands and common npx, npm exec, bunx and bun x skills calls here. Unrecognized skills options and bulk refreshes fail closed. The guard downloads a public GitHub snapshot, checks the selected directory and records its archive digest and file manifest. It never runs skill scripts. It does not set up agent-specific links.

This is a static check for known indicators and suspicious patterns, not a sandbox. Manual copies, IDE installers, other package runners, direct executable paths, shell aliases and processes using another PATH can bypass it. Never run a skill's own setup instructions before review. To uninstall remove only generated shims bearing the skill-guard v1 header. This leaves installed skills intact.

Run `python3 -m unittest` for the offline tests.
Use --digest with the SHA-256 printed by check to require the same download on add or update.

MIT licensed. Built by [Alex Yao](https://www.alexyao.me).
