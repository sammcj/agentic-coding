---
name: llm-prompting-guide
description: Prompt format rules for generative video and music models. Use when writing or reviewing a prompt for MiniMax H3 (text/image/reference-to-video with native audio), MiniMax Music 3 or ACE Music V1 Flash (song generation from caption plus lyrics), in ComfyUI or elsewhere. Do NOT use for chat-assistant prompts, or for generative models not named here.
---

# LLM Prompting Guide

Each model below expects its own prompt format, and guessing at it or reusing another model's degrades output. Read the full guide for the model in play before writing any prompt text; the bullet here is a router, not enough to draft from.

- MiniMax H3 (video + native stereo audio; T2VA, I2VA, FL2VA, L2VA, R2V) -> [references/minimax-h3.md](references/minimax-h3.md)
- MiniMax Music 3 (full songs from a structured caption + tagged lyrics) -> [references/minimax-music-3.md](references/minimax-music-3.md)
  - Music 3 only responds to styles its training corpus contains. Check every genre term and production phrase before writing: [references/minimax-music-3-corpus.md](references/minimax-music-3-corpus.md)
- ACE Music V1 Flash (full songs or instrumentals from a free-form description + annotated section tags; also plan editing, scores and covers) -> [references/ace-music-v1-flash.md](references/ace-music-v1-flash.md)

Adding a model: one bullet above, plus the skills `references/<model>.md` opening with a table of contents and a mode-selection table.

By default, unless instructed otherwise save your generated outputs to a file in the current working directory named something related to the request.
