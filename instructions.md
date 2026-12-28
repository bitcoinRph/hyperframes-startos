# HyperFrames

## Documentation

- [HyperFrames documentation](https://hyperframes.heygen.com/introduction) — the upstream guides, Studio manual and CLI reference.
- [HyperFrames repository](https://github.com/heygen-com/hyperframes) — source, skills and release notes.
- [Package README](https://github.com/bitcoinRph/hyperframes-startos/blob/main/README.md) — how this StartOS package differs from running HyperFrames yourself.

## What you get on StartOS

- **Studio**, the HyperFrames browser editor: preview a project, click elements to edit them, trim clips on the timeline, and export video. It shows one project at a time.
- **Agent API**, an authenticated REST API your AI agents use to create projects, write compositions, lint and check them, capture frames and render video on this server.
- **MCP Server**, the same capabilities as a Model Context Protocol endpoint for Claude Code, Codex, Hermes Agent, OpenClaw and other MCP clients.
- A **skills library** served from the service, including the matching HyperFrames skills, StartOS connection and production guides, eight community skills, and HeyGen's avatar, video and translation skills. The HeyGen skills use a separately authorized HeyGen account from the agent's machine; those hosted jobs do not run on your StartOS server.
- Your projects and finished renders live in the service's data and are included in backups.
- Two community skills make private work-session films (`day-in-my-life`, `session-story`). They run locally on the agent host from explicitly approved sources, not by automatically reading your chat history. Their instructions require owner review before preview or render; they are not for marketing or client history.

## Getting set up

1. Run **Set Studio Password**. Keep the username `studio` and the password it shows. Your browser asks for them when you open Studio.
2. Run **Set API Key** and copy the key. This is what your agents send as `Authorization: Bearer <key>` to the Agent API and the MCP Server.
3. Start the service. On the first start it creates a `welcome` project so Studio has something to show.
4. Open **Studio** from the Dashboard and sign in.
5. Connect an agent. Open the **Agent API** interface to see its address; the MCP address is the Agent API address plus `/mcp`. Give the agent that address and the API key. The skill at `/skills/hyperframes-startos-connect/SKILL.md` on the Agent API address has step-by-step settings for Claude Code, Codex, Hermes Agent and OpenClaw.

## Making a video

1. Ask your agent for a video. It creates a project, writes the composition, checks it on the server and queues a render.
2. Review in Studio. When the agent switches Studio to the project, reload the Studio tab, or run **Open Project in Studio** yourself and pick the project.
3. Download the render from the link the agent gives you, or open the project's `renders/` folder in Studio.

Your agent can also start from HeyGen's own launch videos. Ask for "a product sting like HeyGen's, for my brand": the agent imports one of the four re-brandable templates from the public `hyperframes-launches` repository, replaces the logos, copy and colors, and renders. HeyGen's media and fonts are not licensed for reuse, so the agent swaps them out.

Studio shows one project at a time. **Open Project in Studio** changes which one; only Studio restarts, and renders keep going.

### Studio on a phone

Studio was built for a desktop screen. On a phone held upright, this package shows the preview and the timeline full width and adds a bar at the bottom: **Preview** and **Timeline** make that panel fill the screen or put it back, and **Panels** opens Studio's Window menu to show the compositions, catalog, design or render panels and to reset the layout. Turn the phone sideways, or use a tablet, for the full desktop layout.

## Actions

- **Set Studio Password** — makes a new Studio password and shows it once. Running it again replaces the old one.
- **Set API Key** — makes a new API key and shows it once. Running it again replaces the old one, and every connected agent must be updated.
- **Open Project in Studio** — choose the project Studio serves.
- **Configure Provider Keys** — optional keys for hosted voices and music (HeyGen), text-to-speech (ElevenLabs), vision descriptions and Gemini voices (Gemini), capture descriptions (OpenRouter) and Figma import. Leave a field empty to skip that provider.
- **VoiceStudio Dubbing** — one switch, **Allow LLM translation**, off by default. When on, agents may translate dubs with the LLM you set up in VoiceStudio (better wording, regional dialects, style notes). Set up the LLM first in the VoiceStudio Web UI under Settings, LLM Providers. If that LLM is a cloud service, the dub transcript is sent to it; a local LLM (for example Ollama on this server) keeps the text private. Off means only the on-server NLLB model translates.
- **Configure Rendering** — how many Chrome workers a render uses, the low-memory profile for small servers, and how many render jobs run at the same time.

## Voices, captions and dubbing with VoiceStudio (optional)

Install the **VoiceStudio** service (version 0.5.7 or newer) on the same server and restart nothing else: HyperFrames notices it and your agents gain tools to narrate scripts, transcribe speech for captions, clone or design voices and dub videos into other languages. The audio is saved straight into the HyperFrames project and never passes through the agent's chat.

- Install and accept VoiceStudio's models and licences yourself, in VoiceStudio (Models). Agents never install models or accept licences for you; they report what is missing.
- Only clone a voice you have the right to clone (your own, or with the speaker's permission).
- **Narration on a CPU:** VoiceStudio 0.6.1:3 or later includes PocketTTS, a fast engine. On December 25, 2026, VoiceStudio 0.6.1:3 is not released yet, so check the installed VoiceStudio version first. PocketTTS speaks six languages (English, French, German, Portuguese, Italian, Spanish) and allows commercial use. Accept its licence once in the VoiceStudio Web UI (Model Catalogue, PocketTTS). Agents can then ask for it per narration call; the built-in voice needs no Hugging Face token. Cloning a voice with PocketTTS also needs you to accept the agreement at huggingface.co/kyutai/pocket-tts and save a Hugging Face token in VoiceStudio. The default OmniVoice engine is several times slower on a CPU and its weights are non-commercial. On a small server let narration finish before you start a render.
- Dubbing translates on your server with NLLB by default (install its weights and accept its non-commercial licence in VoiceStudio); nothing is sent to a cloud translator. Argos cannot work on StartOS, because its language packs can only be installed from the machine VoiceStudio runs on. LLM translation is available only if you turn on **VoiceStudio Dubbing → Allow LLM translation**. It can take a long time on a CPU.
- Without VoiceStudio everything else works as before.

## HeyGen media tools

The package bundles the official HeyGen CLI v0.10.0 for both server architectures. Generic `run_cli` and `POST /api/v1/cli` are held in this candidate, including the `media-use` doctor call. This is a safety hold, not proof that HeyGen is set up. Use the dedicated tools; the owner can review other HeyGen access after the package has a tested file boundary.

No account or credits are included. Server-side catalog search, HeyGen voices and avatar generation need an owner-authorized provider key from **Configure Provider Keys**; API-key operations use API credits. An OAuth sign-in on the agent's computer is separate and does not authorize this server. Missing credentials are a blocked provider setup, not a missing executable. Agents must get approval and an agreed credit budget before generating remote media. Do not send provider keys in chat or CLI arguments. Local rendering and uploaded narration do not need a HeyGen account.

Analytics and automatic update checks are disabled. The executable updates only with the package. Optional local Kokoro, whisper.cpp, Parakeet and Beat This! runtimes/models are not preinstalled; no large model download is performed automatically by package installation.

## Limitations

- Local speech-to-text (whisper) and the local Kokoro voice are not installed. Narration needs a HeyGen or ElevenLabs key from **Configure Provider Keys**, or an audio file your agent uploads.
- Compositions that load libraries from a CDN, such as the GSAP script the template uses, need the server to reach the internet during preview and render.
- HeyGen cloud rendering, publishing to hyperframes.dev and the HeyGen desktop app are not part of this package; rendering happens on your server.


## Upgrading to 0.10.42

Revision `0.10.42:3` installed but did not start on a server that lists a scoped IPv6 link-local Studio address. Revision `:4` skips that unusable address when building Studio's allowed-host list; normal LAN and `.local` addresses remain. A pre-install archive contains 37 projects, but live preservation must be checked after startup. A local projects archive exists, but there is no native StartOS backup target or tested restore. An older package cannot be installed as a rollback after `:3`; use a tested fix-forward package instead.

Revision `:5` improves the VoiceStudio tools: narration can use VoiceStudio's fast PocketTTS engine, dubs default to the NLLB translator, and regional language codes such as `pt-BR` and `en-US` work. The StartOS side is unchanged.

Revision `:6` updates one server library (hono) to fix a low-severity security advisory. Nothing else changes.

Revision `:7` builds the package with a newer StartOS SDK to fix security advisories. It needs StartOS 0.4.3 or later. Your Studio password and API key work as before.

The packaged HyperFrames CLI moves to 0.10.42. This candidate keeps the same project paths and action IDs, but the agent's generic command tool is held until we can test a file boundary inside StartOS. Use the dedicated tools for project work. Back up your projects and test a restore before updating. After the update, check your projects, keys and prior renders. Renders with large blurs and multi-worker WebM renders are faster, and a long-running render process no longer leaks memory between renders. The dedicated `snapshot` tool can capture a single HTML file, and `check` names compositions that `index.html` does not mount. Studio has a redesigned player scrubber. As always, hosted HeyGen work spends that account's credits.

## Upgrading to 0.10.29

HyperFrames moves from 0.8.185 to 0.10.29. Your projects, credentials, actions and backups are unchanged. Your agent gets new tools through `run_cli`: `measure` reads a reference video (cuts, events, frames, faces, hands, lip sync), `diff` scores a render against the original frame by frame, and `memory` keeps its preferences. `auto` (effects and captions over a talking-head clip), `reverse start` and `templates` run on HeyGen: they need the HeyGen API key from the Providers action and spend that account's credits, and `reverse` and `templates pull` need HyperFrames Pro. Two new skills are served, `reverse-any-video` and `style-sampling`. `check` can now warn when text leaves the safe areas of a 9:16 social video. Studio's preview runs sealed by default and has a Blur panel for motion blur. Studio keeps working under all of this server's addresses; if you ever see "forbidden: host ... is not allowed", restart the service and report it as a bug. The three HeyGen skills are refreshed to the current upstream: Avatar 6 renders, HeyGen Video 1 clips, voice cloning, and translations that return SRT and VTT caption files instead of burned-in captions.

## Upgrading to 0.8.185

Read the served `hyperframes` skill first: upstream consolidated its render contract and production workflows into seven complete skills (22 including the StartOS, community and HeyGen trees). Former standalone workflows now live under `hyperframes/references/`. Snapshot supports scoped `range`/`composition` and `review`; optional provider image descriptions are disabled on the dedicated REST/MCP snapshot operation; `run_cli` requires an explicit `--describe true` opt-in. Local rendering needs no hosted account. Existing project paths, credentials, actions and backup layout are unchanged.
