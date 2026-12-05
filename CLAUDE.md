# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

# Working rules

- Plan in the main session, together with me. Hand grunt work (board searches, repetitive edits, boilerplate, log digging) to subagents on lesser models: Sonnet for searches, triage, and trivial mechanical work, and Opus for writing code. Keep decisions, architecture, and final review in the main session.
- Always look for the simplest solution first, and prefer it. The smallest change that solves the actual problem beats a bigger design, Extend existing patters before inventing new ones. No new dependencies or moving parts without a real reason.
- Show me a checklist while you work (use the todo list tool), keep current, so I can see what you are working on, what is done, and what is next.
- When you spawn a subagent, tell me at that moment: which model it runs on and what it is doing. Report what it came back with when it finishes.
- Never use Haiku.
- Comments: never multi-line. Omit the comment entirely when the code is obvious; otherwise one short line. Explain a fix in the commit message and the review/roadmap docs, not in the source. Docstrings are exempt (long explanatory docstrings are house style) but keep new ones tight.
- No over-explaining: Deliver the exact output requested. Do not narrate internal steps or show reasoning chains. Do not use programming jargon.
- Strict scope control: Stop when the requested task is complete. Do not expand, refactor unrequested areas, or suggest extra features.
- Use one commit per session.

## What this repo is

`Atomize_stations` holds one folder per spectrometer station (`itc/`, `itc2/`, `itc_qband/`, `itc_qband2/`, see `README.md`). Each folder is installed on top of the core, plain [Atomize](https://github.com/Anatoly1010/Atomize) (sibling repo `../Atomize`), and holds only that station's own files. Each station folder has its own `CLAUDE.md`; read it before working there.

This pair, `Atomize` + `Atomize_stations`, replaces the old forks (`Atomize_ITC`, `Atomize_NIOCH`, `Atomize_NIOCH_Q`, `Atomize_Cryomech`). Work happens here and in the core, not in the forks.

## Where code goes

- **New device modules go to the core**: `../Atomize/atomize/device_modules/<Device>.py`, its config in `../Atomize/atomize/device_modules/config/`, and its documentation in `../Atomize/atomize/documentation/` and `../atomize_docs/`. A module belongs in a station folder only when it cannot work outside that station.
- Shared code (main window, Liveplot, device, general and math modules, `local_config.py`, `config_utils.py`) lives in the core and is changed there.
- A station folder holds the station's control centers, presets, protocols, `libs/`, `station.py` and its own config overrides.
