# Prompts & AI Conversation Exports

This directory preserves complete, unmodified AI conversation exports for assessment transparency.

## Included Exports

- `antigravity-session-9961ab05.jsonl` — Complete, original Google Antigravity session transcript copied verbatim from `.system_generated/logs/transcript_full.jsonl` (covers Modules 1–12 up to Module 12 export time).

> To refresh `antigravity-session-9961ab05.jsonl` after the final response of this session before committing, run:
> ```powershell
> Copy-Item "$env:USERPROFILE\.gemini\antigravity\brain\9961ab05-341f-4086-8b8f-cd7cc60bbb4e\.system_generated\logs\transcript_full.jsonl" "prompts\antigravity-session-9961ab05.jsonl"
> ```

## Saving External ChatGPT Exports (Unavailable to Local Tools)

External ChatGPT web/app conversations are stored in your OpenAI account and are not accessible from this workspace. Do **not** summarize or reconstruct them. Instead, save the original export here:

1. In ChatGPT, open **Settings → Data controls → Export data** and download the exported archive (contains `conversations.json`), **or** use the official **Share / Copy** export for each EventHub planning session.
2. Place the unmodified file(s) inside `prompts/` (for example, `prompts/chatgpt-conversations.json` or `prompts/chatgpt-session-01.md`).
3. Stage and commit `prompts/` together with your repository submission.
