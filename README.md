<p align="center">
  <img src="icon.svg" alt="HyperFrames logo" width="18%">
</p>

# HyperFrames on StartOS

> **Upstream docs:** <https://hyperframes.heygen.com/introduction>
>
> Everything not listed in this document behaves the same as upstream HyperFrames at the version pinned in `startos/versions/current.ts`. If a feature, setting or behaviour is not mentioned here, the upstream documentation is accurate and fully applicable.

[HyperFrames](https://github.com/heygen-com/hyperframes) is HeyGen's open-source framework for turning HTML, CSS, media and seekable animations into deterministic video. Upstream, it is a CLI (`hyperframes`) plus a browser editor (Studio) that a person or a coding agent runs on their own machine. This package turns it into a **server**: Studio runs behind the StartOS proxy, and a purpose-built **agent API and MCP server** let AI agents (Hermes Agent, OpenClaw, Claude Code, Codex, any MCP client) create, check and render video on the StartOS box. The upstream **skills library** is served from the service so remote agents read the skills that match the installed CLI.

- **Upstream repo:** <https://github.com/heygen-com/hyperframes>
- **Package repo:** <https://github.com/bitcoinRph/hyperframes-startos>

---

## Table of Contents

- [Image and Container Runtime](#image-and-container-runtime)
- [Volume and Data Layout](#volume-and-data-layout)
- [File Models](#file-models)
- [Network Access and Interfaces](#network-access-and-interfaces)
- [Installation and First-Run Flow](#installation-and-first-run-flow)
- [Actions](#actions)
- [Tasks](#tasks)
- [Agent API](#agent-api)
- [MCP Server](#mcp-server)
- [VoiceStudio Integration](#voicestudio-integration)
- [Skills Library](#skills-library)
- [Health Checks](#health-checks)
- [Backups and Restore](#backups-and-restore)
- [Limitations and Differences](#limitations-and-differences)
- [Development](#development)
- [Quick Reference for AI Consumers](#quick-reference-for-ai-consumers)

---

## Image and Container Runtime

One image, built from the `Dockerfile` in this repository (`dockerBuild: {}`), modelled on upstream's `packages/cli/src/docker/Dockerfile.render`.

| Property      | Value                                                                                                   |
| ------------- | ------------------------------------------------------------------------------------------------------- |
| Base          | `node:22-bookworm-slim`                                                                                 |
| Architectures | x86_64, aarch64                                                                                         |
| Runtime       | the published `hyperframes` npm package at `HYPERFRAMES_VERSION`, FFmpeg, Chromium shared libraries, Noto/Liberation/DejaVu fonts |
| Studio patch  | `assets/patch-studio.mjs` links `studio-mobile.css`/`.js` from the installed Studio bundle (see Studio on a Phone)                 |
| Browser       | pinned `chrome-headless-shell` (chrome-for-testing on amd64, Playwright's build on arm64) at `/opt/chrome/chrome-headless-shell`, exported as `PRODUCER_HEADLESS_SHELL_PATH` for BeginFrame capture; Debian `chromium` as the fallback |
| Extra         | `/opt/hyperframes-startos/server` (the agent API and MCP server), `/opt/hyperframes/skills` and `/opt/hyperframes-startos/skills` (the skills library) |

| Subcontainer | Daemon   | Command     | Purpose                                                         |
| ------------ | -------- | ----------- | --------------------------------------------------------------- |
| `studio`     | `studio` | `hf-studio` | `hyperframes preview <project> --port 3002 --foreground --no-open` with `HYPERFRAMES_PREVIEW_HOST=0.0.0.0` and `HYPERFRAMES_PREVIEW_ALLOWED_HOSTS=<every hostname of the studio interface>` (the preview server answers 403 to other Host headers since 0.9.30) |
| `server`     | `server` | `hf-server` | `node /opt/hyperframes-startos/server/dist/main.js` on port 3100 |

Both daemons are built through `sdk.Daemons.dynamic`, so a change that only affects Studio (the selected project) restarts only Studio. Provider keys and rendering settings are passed as environment variables and restart both.

`hf-studio` (from `assets/`) serves the project named in `startos/studio.json`. When that project is missing it falls back to the first project with an `index.html`; when there is none it scaffolds `welcome` with `hyperframes init --non-interactive`.

Environment set for both daemons: `HOME=/data/home`, `HYPERFRAMES_NO_TELEMETRY=1`, `HYPERFRAMES_NO_UPDATE_CHECK=1`, `HYPERFRAMES_SKIP_SKILLS=1`, `HYPERFRAMES_PROJECTS_DIR=/data/projects`, `CONTAINER=true`, plus the provider keys below when set and `PRODUCER_LOW_MEMORY_MODE` when forced.

### HeyGen executable and optional provider dependencies

The image includes the official **HeyGen CLI v0.10.0** at `/usr/local/bin/heygen`, not a similarly named npm/Python package. `assets/install-heygen.sh` installs the static Linux amd64/arm64 release archives with separately pinned SHA-256 hashes before extraction. Provenance: [official docs](https://developers.heygen.com/cli), [source/release](https://github.com/heygen-com/heygen-cli/releases/tag/v0.10.0), and the matching `checksums.txt` on the official CDN. Apache-2.0 LICENSE, README and NOTICE are retained under `/usr/local/share/licenses/heygen/`. Analytics and update checks are disabled; update only through a reviewed image rebuild.

The official HeyGen CLI remains installed, but generic MCP `run_cli` and `POST /api/v1/cli` media-use calls fail closed before child execution until a filesystem boundary is verified in the packaged StartOS container. Dedicated operations are separately reviewed.

**Executable available does not mean account authorized.** No credential is bundled or created. The owner may use **Configure Provider Keys** for server-side HeyGen API access (uses API credits); OAuth login is a separate attended flow on the agent host, not an API tool here. A remote agent's local OAuth session is not forwarded to this container. Do not invoke generation without explicit owner approval and a credit/budget decision; subscription free allowance is metered, not guaranteed free. Missing credentials block catalog/voice/avatar provider workflows, not local HTML rendering. Standalone HeyGen skills still execute on the agent host.

Optional local dependencies are **not** silently installed/downloaded: Kokoro requires Python 3.10+, `kokoro-onnx`, `soundfile` and model/voice files; whisper.cpp needs git, CMake, a C/C++ compiler and weights; Parakeet uses an opt-in runtime/model download (~640 MB upstream); Beat This! needs a configured Python with `beat_this` plus a checkpoint (`HYPERFRAMES_BEAT_THIS_PYTHON` / `HYPERFRAMES_BEAT_THIS_CHECKPOINT`). Cutout models and semantic catalog search also download on demand. Apple-Silicon `mflux`/`parakeet-mlx` and local LTX are creator-host alternatives, not Linux image dependencies. See the shipped `media-use/references/setup-providers.md`, upstream `whisper/manager.ts`, `audio/providers.ts` and `audio/analysis/providers/localProviders.ts`. None of these optional model workflows is certified by shipping its skill files.

The bearer-token API is for trusted agents. Project selection and file APIs reject traversal/symlink escapes, and subprocesses use no shell; generic CLI arguments are not a filesystem or network sandbox. Keep media/output paths project-relative, never pass secrets as arguments, and do not expose the API to untrusted agents. No direct HeyGen auth/update/delete/feedback endpoint is added.

## Volume and Data Layout

| Volume | Mount Point | Purpose                       |
| ------ | ----------- | ----------------------------- |
| `main` | `/data`     | Everything the service keeps  |

| Path                           | Contents                                                                                   |
| ------------------------------ | ------------------------------------------------------------------------------------------ |
| `/data/projects/<name>/`       | One HyperFrames project per directory: `index.html`, `hyperframes.json`, `compositions/`, `assets/`, `renders/`, `snapshots/` |
| `/data/home/`                  | The CLI's home: `.hyperframes/` (config), `.cache/hyperframes/` (fonts, browsers, models), `.heygen/` |
| `/data/startos/studio.json`    | `{ "project": "<name>" }`, the project Studio serves                                        |
| `/data/startos/jobs/`          | Render job records (`<id>.json`) and logs (`<id>.log`)                                      |
| `/data/startos/voicestudio-jobs/` | Dub job records (`<id>.json`)                                                            |
| `/data/store.json`             | Package state (credentials, provider keys, rendering settings)                              |

## File Models

| File                         | Shape                                                                                                                                              |
| ---------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| `store.json`                 | `apiKey?`, `studioPassword?`, `providers { heygenApiKey, elevenlabsApiKey, geminiApiKey, openrouterApiKey, figmaToken }`, `rendering { workers, lowMemoryMode, maxConcurrentRenders }`, `voicestudio { allowLlmTranslation }` (default `false`) |
| `startos/studio.json`        | `project` (string). Written by the **Open Project in Studio** action and by the API server; `main.ts` reads it with `.const()`                    |

## Network Access and Interfaces

| Interface      | Id       | Port | Type | Auth enforced by StartOS proxy (`proxy.auth`)                           |
| -------------- | -------- | ---- | ---- | ------------------------------------------------------------------------- |
| **Studio**     | `studio` | 3002 | ui   | HTTP basic, username `studio`, password from **Set Studio Password**       |
| **Agent API**  | `api`    | 3100 | api  | Bearer token from **Set API Key**                                          |
| **MCP Server** | `mcp`    | 3100 | api  | Same bearer token; path `/mcp`                                             |

Studio has no authentication of its own, so the proxy gate is what protects it. The API server validates the bearer token a second time and answers `503` until a key exists. StartOS decides where each interface is reachable (LAN, Tor, a domain); the package only declares what it serves.

## Installation and First-Run Flow

1. Install creates `store.json` and `startos/studio.json` with defaults (`init/seedStore.ts`). No credential is seeded.
2. `init/watchCredentials.ts` raises a **critical** task for **Set Studio Password** and an **important** task for **Set API Key** while they are unset.
3. On the first start `hf-studio` scaffolds `/data/projects/welcome` and serves it.
4. The user runs both actions, opens Studio, and hands the Agent API address and the key to their agents.

## Actions

| Action                       | Id                     | Input | Effect                                                                                                                                  |
| ---------------------------- | ---------------------- | ----- | --------------------------------------------------------------------------------------------------------------------------------------- |
| Set Studio Password          | `set-studio-password`  | none  | Generates a 24-character password, stores it, returns username + password. `setupInterfaces` re-runs and the proxy gate picks it up.    |
| Set API Key                  | `set-api-key`          | none  | Generates a 48-character key, stores it, returns it with the MCP path. Restarts the server daemon (the key is passed as `HF_API_KEY`).   |
| Open Project in Studio       | `open-studio-project`  | select | Lists directories under `projects/` with an `index.html`; writes `studio.json`; only Studio restarts.                                 |
| Configure Provider Keys      | `configure-providers`  | form  | Optional masked fields → `HEYGEN_API_KEY`, `ELEVENLABS_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `FIGMA_TOKEN`.               |
| VoiceStudio Dubbing          | `configure-voicestudio` | form  | `allowLlmTranslation` toggle (default off) → `VOICESTUDIO_ALLOW_LLM_TRANSLATION=1` on the server daemon, only while VoiceStudio is connected. |
| Configure Rendering          | `configure-rendering`  | form  | `workers` (auto/1/2/4/8 → `--workers`), `lowMemoryMode` (auto/on/off → `PRODUCER_LOW_MEMORY_MODE`), `maxConcurrentRenders` (1-4).     |

## Tasks

| Task                 | Severity  | Raised when                      |
| -------------------- | --------- | -------------------------------- |
| Set Studio Password  | critical  | `studioPassword` is unset        |
| Set API Key          | important | `apiKey` is unset                |

## Agent API

Source: `server/`. Hono on `@hono/node-server`, Node 22. OpenAPI 3.1 at `GET /openapi.json`. Every route except `GET /health` requires `Authorization: Bearer <api key>`. Paths are project-relative and validated against lexical and symlink escapes (`server/src/util/paths.ts`). The CLI is spawned without a shell.

| Route                                               | Purpose                                                                  |
| --------------------------------------------------- | ------------------------------------------------------------------------ |
| `GET /health`                                       | liveness, `apiKeyConfigured`                                             |
| `GET /api/v1/server`, `GET /api/v1/doctor`          | versions, URLs, limits; `hyperframes doctor --json` (cached 5 min)       |
| `GET/POST /api/v1/projects`, `GET/DELETE /api/v1/projects/:p` | list, create (`hyperframes init --non-interactive`), summary + tree, delete |
| `GET /api/v1/projects/:p/files[?path=]`             | recursive listing                                                        |
| `GET/PUT/DELETE /api/v1/projects/:p/files/<path>`   | download (`?json=1` for a JSON envelope), write (raw bytes or JSON `{content, encoding}`), delete |
| `POST /api/v1/projects/:p/upload`, `.../fetch`      | multipart upload; download a URL into the project                        |
| `POST /api/v1/projects/:p/lint`, `.../check`, `.../snapshot` | `lint --json`, `check --json`, `snapshot` into `snapshots/<run>/` |
| `GET /api/v1/projects/:p/timeline`, `.../info`      | `timeline --json`, `info --json`                                         |
| `GET /api/v1/catalog`, `GET /api/v1/catalog/:name`, `POST /api/v1/projects/:p/catalog/add` | `catalog --json`; one item's `registry-item.json` from the registry (variables, files); `add <name> --no-clipboard --json [--vars json] [--force]` |
| `POST /api/v1/projects/import`                      | Copy a directory of a public GitHub repository into a new project, Git LFS media included (`server/src/importer.ts`); built for `heygen-com/hyperframes-launches` |
| `POST /api/v1/projects/:p/renders`                  | queue `hyperframes render` → job (202)                                   |
| `GET /api/v1/renders[/:id][?log=1]`, `DELETE /api/v1/renders/:id`, `GET /api/v1/renders/:id/download` | jobs, status, cancel, download |
| `GET/POST /api/v1/studio`                           | which project Studio serves; switch it                                   |
| `POST /api/v1/cli`                                  | held: HTTP 400 until packaged filesystem isolation is verified         |
| `GET /api/v1/skills`, `GET /skills/<skill>/<path>`  | skills catalog; raw skill files                                          |

Render jobs run through a queue sized by `maxConcurrentRenders`. Records persist under `/data/startos/jobs/`; jobs active during a restart are marked `interrupted`. Output lands in the project's `renders/`; `png-sequence` and `hls` produce directories.

`run_cli` / `POST /api/v1/cli` are held in this source revision. Their previous lexical and symlink checks only ran before spawn; an attacker can swap a path before the child opens it. No allowed subcommand can be assumed write-free (including commands that create caches). Both transports now reject before child execution, with no environment override. Dedicated project operations remain available but are **not** certified by this generic-CLI gate. Re-enabling generic execution requires an OS-enforced boundary with real child tests under the packed StartOS runtime, including concurrent symlink swaps, inherited descriptors and access to state, home and neighboring projects. A successful test on a different host is not package proof.

`fetch_asset` / `POST /api/v1/projects/:p/fetch` downloads only from public hosts. The server resolves the name, refuses loopback, RFC 1918, link-local (including `169.254.169.254`), multicast, unique-local and `.local`/`.internal`/`.lan`/`.home.arpa` targets, connects to the address it vetted, applies the same rule to every redirect (5 at most), and streams the body to a `.part` file next to the destination with a 512 MiB limit on the bytes that actually arrive (`server/src/util/net.ts`).

## MCP Server

`POST <api>/mcp`, Streamable HTTP, stateless (`sessionIdGenerator: undefined`, JSON responses enabled), built with `@modelcontextprotocol/sdk`. Tools: `server_info doctor list_projects create_project import_project get_project delete_project list_files read_file write_file delete_file fetch_asset lint check snapshot timeline project_info catalog_search catalog_item catalog_add render_video get_render_status list_renders cancel_render studio_status studio_open run_cli list_skills read_skill list_skill_files`. `snapshot` returns PNGs as image content. Resources: `hyperframes://skills/{skill}/{path}` and `hyperframes://server/info`. Tool names shared with HeyGen's hosted connector (`list_projects`, `get_project`, `render_video`, `get_render_status`) keep the same meaning.

## VoiceStudio Integration

VoiceStudio (`voicestudio`, the self-hosted ElevenLabs alternative) is an **optional** dependency (`dependencies.ts`: kind `running`, `versionRange >=0.5.7:0`, no health checks; the manifest marks it `optional: true`). HyperFrames works without it.

When installed, `startos/main.ts` resolves `sdk.host.getBridgeAddress(effects, { packageId: 'voicestudio', hostId: 'main', internalPort: 3900, ssl: false }).const()` and, only for the `server` daemon, mounts VoiceStudio's `public` volume read-only at `/mnt/voicestudio` and sets:

| Env | Value |
| --- | --- |
| `VOICESTUDIO_URL` | `http://<bridge address>` (plain HTTP inside the box) |
| `VOICESTUDIO_KEY_FILE` | `/mnt/voicestudio/credentials.json` (`{ "apiKey": "..." }`) |
| `VOICESTUDIO_ALLOW_LLM_TRANSLATION` | `1` only when VoiceStudio is connected and the owner turned on **VoiceStudio Dubbing → Allow LLM translation** (`store.json` `voicestudio.allowLlmTranslation`); unset otherwise |

When VoiceStudio is absent both are unset (no mount, no placeholder). The `.const()` read restarts the server daemon once when VoiceStudio is installed or removed. Constants are in `startos/utils.ts` and mirror `voicestudio-startos` (`deploy/startos/startos/utils.ts`). The key is re-read on every request (it can be rotated), sent as `Authorization: Bearer`, and never logged or returned. The URL comes from the operator, so `server/src/voicestudio.ts` talks to it with `node:http`, not `util/net.ts`; agents pass only project-relative paths and documented parameters (absolute paths and traversal are refused). No `Origin`/`Sec-Fetch-*` headers are sent (VoiceStudio's cross-site guard rejects them).

| MCP tool | REST | VoiceStudio calls |
| --- | --- | --- |
| `voicestudio_status` | `GET /api/v1/voicestudio/status` | `/health`, `/engines/{tts,asr,translation}`, `/models`; answers `configured: false` when absent |
| `voicestudio_list_voices` | `GET /api/v1/voicestudio/voices` | `/profiles` |
| `voicestudio_speak` | `POST /api/v1/projects/:p/voicestudio/speak` | `/profiles/{id}` check (only when `voice` is given; no voice = the engine's built-in voice), `POST /generate` (no 4096-character limit); optional `engine` form field (`^[a-z0-9][a-z0-9_-]{0,63}$`) selects the TTS engine for that request only, nothing is sent when absent; the WAV body is streamed to the project; the result carries `engine`, `duration` and `generationSeconds` (`X-Audio-Duration`, `X-Gen-Time`) |
| `voicestudio_transcribe` | `POST .../voicestudio/transcribe` | `POST /v1/audio/transcriptions` verbose_json (+ word granularity); writes `*.transcript.json`, `*.transcript.words.json` (`[{id,text,start,end}]`), optional `.srt`/`.vtt` |
| `voicestudio_clone_voice` | `POST .../voicestudio/clone` | `POST /profiles` (`kind=clone`), optional `/profiles/{id}/attestation` |
| `voicestudio_design_voice` | `POST /api/v1/voicestudio/design` | `/design/describe`, `POST /profiles` (`kind=design`); refuses unmatched descriptions |
| `voicestudio_dub` | `POST .../voicestudio/dub` (202) | `/dub/upload`, `/jobs/<task>`, `/dub/transcribe-stream/<job>` (SSE `final`), `/dub/translate`, `/dub/generate/<job>`, `/dub/download`, `/dub/download-audio`, `/dub/srt` |
| `voicestudio_dub_status`, `voicestudio_dub_cancel` | `GET /api/v1/voicestudio/dubs[/:id]`, `DELETE .../dubs/:id` | `/tasks/cancel/<task>` |

Dub jobs are a separate minimal job type with the same polling shape as renders (`queued`, `running`, `succeeded`, `failed`, `cancelled`, `interrupted`), persisted in `/data/startos/voicestudio-jobs/` and run one at a time (VoiceStudio has a single serial worker). `translation_provider` is `nllb` (default), `argos` or `llm` (VoiceStudio provider `openai`, the LLM the owner configured inside VoiceStudio). Argos is accepted but cannot work on StartOS: its pack install route is loopback-only (`require_desktop`), and `argos_pack_missing` says so. NLLB works after the owner installs its weights and accepts its non-commercial licence; VoiceStudio's own default is Google, which is never used and cloud MT names are refused. `translation_quality` is `fast` (default), `cinematic` or `autofit` (`agent` is not exposed). `dialect` (BCP-47), `translation_instructions` (max 5000), `reflect` and `auto_glossary` are forwarded to `/dub/translate` only when given. `llm` and any non-`fast` quality are refused with 403 before any upload unless `VOICESTUDIO_ALLOW_LLM_TRANSLATION=1`, because the configured LLM may be a cloud service (a local one keeps the text on the server; HyperFrames cannot tell). `voicestudio_status` reports `llm_translation_allowed`. VoiceStudio's 400 "LLM translation engine has no provider configured" becomes a 409 telling the owner to configure one; a `cinematic_skipped` field in the translate reply becomes a job `warnings` entry. `reflect` adds 2 LLM calls per segment. `source_language` is lower-cased and reduced to the primary subtag (`en-US` to `en`; `cmn-hans`, `cmn-hant`, `yue` kept; `auto` omitted) because `/dub/upload` accepts only the `dub_language.py` allow-list. The dub track code is the lower-case target (`pt-BR` to `pt-br`) in `/dub/generate`, `/dub/download`, `/dub/download-audio` and `/dub/srt`, because VoiceStudio matches tracks case-sensitively. `keep_background: false` sends `separate_background=false` on upload and `preserve_bg=false` on the downloads. Errors from VoiceStudio are mapped to actionable messages (409 `asr_model_missing`, `model_licence_required` (only that code; other 403 bodies pass the server's text through), `argos_pack_missing`, PocketTTS licence not accepted and PocketTTS gated cloning weights on `speak`; FastAPI 422 bodies are formatted as `field: message`; 503/429 are retried with `Retry-After`, then reported). The server never installs models or accepts licences. Requests use explicit long timeouts (up to 30 minutes for synthesis, 15 minutes for `/dub/generate` because VoiceStudio loads the TTS model inside that request, 60 s for the first `/engines/translation` probe of `voicestudio_status`, hours for dubs). `voicestudio_clone_voice` refuses references over 128 MB (VoiceStudio answers 413). `voicestudio_status` reports `tts.active`, `tts.envOverride`, `tts.engines.{pockettts,omnivoice}` and an `advice` list (PocketTTS needs VoiceStudio package 0.6.1:3 or later). PocketTTS: six languages (en, fr, de, pt, it, es), MIT code and CC-BY-4.0 weights; the owner accepts its licence in the VoiceStudio Web UI; cloning also needs the gated weights (agreement at huggingface.co/kyutai/pocket-tts plus a Hugging Face token saved in VoiceStudio); no voice design. Tests: `server/test/voicestudio.test.ts` against a fake HTTP server.

## Skills Library

`skills/` holds the StartOS-specific skills; the upstream skills come from the `hyperframes/` submodule; all eight community skills come from the `community-skills/` submodule (`heygen-com/hyperframes-community-skills`, pinned); the three HeyGen agent skills (`heygen-avatar`, `heygen-video`, `heygen-translate`) are a vendored copy of `heygen-com/skills` in `heygen-skills/`, with the upstream commit and the deployment edits listed in `heygen-skills/README.md`. All four trees are copied into the image and served at `/skills/` and as MCP resources, in that precedence order (`HF_SKILLS_DIRS`). The two history-film skills receive documented instruction overlays from `community-adaptations/`; they require explicit source consent and owner approval and are for private/internal demonstrations, not marketing. Community and HeyGen skills run on the agent's own machine, not on this server; `skills/README.md` has the routing tables.

## Studio on a Phone

Upstream Studio lays its panels out with a fixed floor: a 360 px preview plus two 120 px side columns. On any viewport under 600 px wide the dock overflows and clips by design, and the header's Export button sits off-screen. This package adds a phone overlay at image build time (`assets/studio-mobile.css`, `assets/studio-mobile.js`, installed by `assets/patch-studio.mjs` into the CLI's `dist/studio`): under 600 px the header wraps, the desktop-app button is hidden, the side groups are closed once so the preview and timeline take the full width, and a bottom bar offers **Preview**, **Timeline** (maximize or restore that group) and **Panels** (Studio's own Window menu, where every panel and Reset layout live). The overlay drives Studio only through controls Studio renders itself, so it needs no change to the upstream bundle; the patch fails the image build if those controls disappear in a newer Studio, and the files are served under content-hashed names because the studio server marks `/assets/*` immutable. Nothing changes at 600 px and above. Landscape phones and tablets fit without it.

## Health Checks

| Daemon   | Display            | Check                      | Grace |
| -------- | ------------------ | -------------------------- | ----- |
| `studio` | Studio             | port 3002 listening        | 60 s  |
| `server` | Agent API and MCP  | port 3100 listening        | 10 s  |

## Backups and Restore

`sdk.Backups.ofVolumes('main')` with `home/.cache`, `home/.npm` and `tmp` excluded. Projects, renders, job records, credentials and settings are all in the backup. Restore needs nothing extra; caches rebuild on first use (fonts are fetched again, the on-device catalog index re-downloads if it was enabled).

## Limitations and Differences

1. **Studio shows one project at a time.** Upstream runs one `preview` per project directory; here the project is selected by an action or by the API. Switching restarts Studio (a few seconds).
2. **Studio is gated by the StartOS proxy, not by HyperFrames.** Upstream Studio binds to loopback with no auth. Here it listens on all interfaces inside the container and StartOS enforces basic auth.
3. **Optional local models are not bundled.** whisper.cpp, Kokoro, Parakeet, Beat This! and local music generation need their own runtimes/weights (see above); no large models are silently downloaded at build time. Hosted voices additionally require working provider authorization, not merely a configured field.
4. **No hosted rendering/publishing or interactive account management.** `publish`, `cloud`, `lambda`, `cloudrun`, `auth login`, the desktop-app hand-off and telemetry are disabled or refused. Optional media-use provider calls are distinct and require owner authorization.
5. **`render --docker` is unavailable**; the service already is the container, with the pinned headless shell that `--docker` would provide.
6. **Outbound network** is needed for CDN scripts in compositions (the template loads GSAP from jsDelivr), Google Fonts, the registry (`catalog`, `add`, `catalog_item`, `init --example`: `raw.githubusercontent.com`), `import_project` (`api.github.com`, `raw.githubusercontent.com`, `media.githubusercontent.com`) and provider APIs. `HF_REGISTRY_URL` points `catalog_item` at another registry; the CLI reads its own from the project's `hyperframes.json`.
7. **Low-memory detection reads host RAM**, as upstream documents for containers; force it in **Configure Rendering** on small servers.
8. **The upstream project `AGENTS.md`/`CLAUDE.md`** written by `init` tell a local agent to run `npx hyperframes`; on this server those commands map to the API (`skills/hyperframes-server`).

## Development

```sh
npm install && npm run check                       # StartOS SDK code
node node_modules/@start9labs/start-sdk/lint.mjs && npx prettier --check startos
cd server && npm ci && npm run check && npm test   # agent API and MCP server
cd server && npm audit --audit-level=high          # runtime dependency audit (must be clean)
make x86                                           # .s9pk, inside a packaging workspace with Docker
```

The `checks` job in every workflow runs the first four lines before any image is built, so a pull request, a push to `main` and a hand-pushed tag all stop at a type error, a lint or formatting finding, a failing server test or a high-severity finding in the server's dependencies.

**Root `npm audit` exception.** `npm audit --audit-level=high` at the repository root reports findings in `brace-expansion` and `js-yaml`. Both are pulled in only by the eslint tooling under `node_modules/@start9labs/start-sdk/node_modules/`, which runs the SDK lint step at build time. The bundle the package ships (`javascript/index.js`) contains neither, and nothing from the root `node_modules` enters the Docker image. The root audit therefore runs in CI as an informational step (`continue-on-error`), and the server audit is the blocking runtime gate. The exception ends with the move to `@start9labs/start-sdk` 3.x, which carries clean tooling; that upgrade changes the dependencies and manifest API and is its own, box-tested change.

Local end-to-end test of the server without StartOS: install `hyperframes` in a scratch directory, then run `server/dist/main.js` with `HF_CLI=<path to hyperframes>`, `HYPERFRAMES_PROJECTS_DIR`, `HF_STATE_DIR`, `HF_API_KEY`, `HF_SKILLS_DIRS` and `PUPPETEER_EXECUTABLE_PATH=<a Chromium>`. The sequence create project → write `index.html` → lint → check → snapshot → render → download reproduces what an agent does.

## Releases

Every push to `main` runs `.github/workflows/tagAndRelease.yml`, which calls `.github/workflows/directRelease.yml` in `stable` mode. It reads the version from `startos/versions/current.ts`; when no `v<upstream>_<downstream>` tag exists yet it creates a draft release bound to that commit, builds and signs one `.s9pk` per architecture (x86_64 on `ubuntu-latest`, aarch64 on `ubuntu-24.04-arm`), runs the native QA inside each packed image, uploads `.s9pk`, `qa.json` and `SHA256SUMS` straight from the build runner, reads every asset back, and only then pushes the tag and publishes. A merge that does not change the version releases nothing. The draft of a version that failed stays bound to its commit, so a retry needs the next downstream number. Pushing a `v*` tag by hand runs `.github/workflows/release.yml` for the same result.

The v0.10.42 candidate packages exceed 800 MB each, so nothing goes through Actions artifacts. A pull request runs `.github/workflows/build.yml`: the `checks` job, then (once the PR is not a draft) a read-only native build per architecture. A private release candidate for a reviewed head comes from dispatching `build.yml` with `deliver_assets` and the exact `expected_sha`: that runs the same `directRelease.yml` in `rc` mode and leaves a draft prerelease `rc-<sha>` with the same assets, signed by a throwaway key.

**Signing.** The signer job (`.github/scripts/isolated-signer.py`) runs no package manager, Makefile or mutable action. It downloads `start-cli`, Node and the BuildKit image pinned by digest in `.github/release/signer-pins.json`, restores the JavaScript bundle the no-key `checks` job built (its SHA-256 is pinned in the same file), and runs one direct `start-cli s9pk pack` with the key written for that step only. In `stable` mode the key is the **`DEV_KEY`** secret of the `stable-signing` environment: one unencrypted PKCS#8 Ed25519 private key in PEM with LF line endings, as `start-cli init-key` writes to `~/.startos/id.key.pem`. Its public key must hash to `APPROVED_STABLE_SIGNER_SHA256` (the same constant in `isolated-signer.py` and `direct-release.py`); any other key is refused before it is written, and the finalize step refuses to publish assets signed by any other identity. Check a key before storing it:

```sh
openssl pkey -in id.key.pem -pubout -outform DER | tail -c 32 | sha256sum
```

Without a matching `DEV_KEY` the stable release fails at the sign step and publishes nothing. RC runs never receive the key. A fresh job and pinned tools are not a sandbox: `pack` evaluates package JavaScript while its signing key exists. Do not place the publisher key in CI until this code is isolated from it. Restrict the `stable-signing` environment to the intended release branch and remove any repository-wide `DEV_KEY` before using an environment secret; a matching name alone does not prevent other workflows from seeing a repository-wide secret.

**Re-pinning the bundle.** The bundle digest changes with every change under `startos/` (release notes included). After reviewing such a change, run `npm run build && python3 -I -S -B .github/scripts/isolated-signer.py pin-bundle` and commit `.github/release/signer-pins.json`. The PR `checks` job runs `check-bundle` and fails on a stale pin, so the mistake surfaces on the PR, not on `main`. The `checks` job passes the bundle to the signer jobs as xz and base64 job outputs, which GitHub caps near 1 MB. So `npm run build` minifies the bundle (`ncc --minify`), and the PR `checks` job also runs `export-bundle`, which fails when the bundle is too large. start-sdk 5.0.1 made the unminified bundle too large (1,158,416 of 1,000,000 bytes). Tool pins (`start-cli`, Node, BuildKit) are updated by hand with the digests of the official downloads.

## Quick Reference for AI Consumers

```yaml
service: hyperframes
upstream: https://github.com/heygen-com/hyperframes
image: built from Dockerfile (node:22-bookworm-slim + ffmpeg + chrome-headless-shell + hyperframes npm)
arch: [x86_64, aarch64]
volume: main -> /data
daemons:
  studio: { cmd: hf-studio, port: 3002, health: port-listening }
  server: { cmd: hf-server, port: 3100, health: port-listening }
interfaces:
  studio: { port: 3002, type: ui, auth: basic (user studio) }
  api: { port: 3100, type: api, auth: bearer }
  mcp: { port: 3100, type: api, path: /mcp, auth: bearer, transport: streamable-http }
actions: [set-studio-password, set-api-key, open-studio-project, configure-providers, configure-rendering, configure-voicestudio]
tasks: { set-studio-password: critical, set-api-key: important }
state: { store: /data/store.json, studio: /data/startos/studio.json, jobs: /data/startos/jobs/ }
projects: /data/projects/<name>  (index.html, hyperframes.json, renders/, snapshots/)
skills: served at /skills/ and hyperframes://skills/{skill}/{path}
backup: volume main minus home/.cache, home/.npm, tmp
not_available: [publish, share, cloud, lambda, cloudrun, auth, billing, update, telemetry, render --docker, whisper, kokoro]
```


## Upgrading to 0.10.42

Revision `0.10.42:3` installed on December 14, 2026, but failed during daemon reconciliation on hosts whose Studio interface includes a scoped IPv6 link-local URL (`ERR_INVALID_URL` before either service starts). Revision `:4` skips only those unusable scoped-link-local entries when computing the Studio allowed-hosts list, keeping normal LAN, `.local`, loopback and public hostnames. A pre-install checkpoint listed 37 projects and the same 37 names are in the local archive; post-failure in-volume project preservation still needs direct verification. This repair is a fix-forward because the old `0.8.135:4` package cannot migrate down from `:3`. A local archive of the projects exists, but there is no native backup target or tested restore. Do not label the repair live-verified until the `:4` sideload, StartOS health, authenticated API/Studio, project inventory and a real render pass.

Revision `0.10.42:5` changes only the VoiceStudio client in `server/src/voicestudio.ts` (dub track codes and source language, NLLB default translator, PocketTTS narration with an optional `engine`, error mapping, `keep_background`); the StartOS wiring is unchanged. It has not been installed or verified on a live StartOS box.

Revision `0.10.42:6` changes only `server/package-lock.json`: hono 4.13.23 → 4.13.28, which fixes GHSA-fchq-xxfc-3c5m (low, AWS Lambda adapters only; this server uses `@hono/node-server`). It has not been installed or verified on a live StartOS box.

Revision `0.10.42:7` builds the package with `@start9labs/start-sdk` 5.0.1 (from 2.0.9), which clears the SDK's advisories (cross-spawn, zod, brace-expansion, js-yaml and others). It needs StartOS 0.4.3 or later. The credential gates move from `addSsl.auth` to `proxy.auth` (SDK 4.0.0), with the same basic and bearer rules. VoiceStudio is declared with `sdk.Dependency.optional`, always enabled, as before. It has not been installed or verified on a live StartOS box.

The earlier 0.10.42:2 source allowed generic `run_cli` after a pre-spawn path check. Revision :3 holds that tool instead, and :4 retains the hold.

HyperFrames 0.10.29 → 0.10.42 (13 upstream releases). Upstream's `Dockerfile.render` is identical between the two tags, so the Node, chrome-headless-shell, Playwright and FFmpeg pins stay; the top-level command list is unchanged, but generic `run_cli` is held fail-closed because the prior pre-spawn path check is not a filesystem sandbox. `media-use` doctor is held by the same gate; the nine upstream skills, the community pin and the vendored HeyGen skills are unchanged; normal Studio Host gate behavior remains (listed hosts 200, a foreign host 403), while unusable scoped IPv6 link-local URLs are not parsed for the allowlist. What agents get through dedicated operations: `snapshot` can capture frames; the upstream CLI also supports a single HTML file and `--elements` when generic CLI access can safely be restored; `check` names compositions `index.html` does not mount and `lint` reports them as `unmountedCompositions`; `lint` warns on GSAP tweens that run past their composition or clip and on Arabic, Persian or Urdu text split letter by letter; renders with large blurs, multi-worker WebM and video-layer passthrough are faster, and long-running render processes no longer leak memory between renders; `doctor --json` reports `renderReady`. Since 0.10.41 a Linux host without fonts fails a render clearly instead of drawing blank text; this image ships the same font packages as upstream's. Studio's player scrubber is redesigned; the phone overlay is verified against the 0.10.42 bundle (Export visible at 390 px, no horizontal overflow, Panels menu intact).

## Upgrading to 0.10.29

HyperFrames 0.8.185 → 0.10.29 (179 upstream releases). What changes for this package: `run_cli` gains `measure`, `diff`, `memory` (local) and `auto`, `reverse`, `templates` (HeyGen-hosted, see above); `share`, `billing` and `update` are refused. Two new upstream skills are served (`reverse-any-video`, `style-sampling`, both HyperFrames Pro), nine in all. The preview server refuses Host headers it does not serve since 0.9.30, so `main.ts` passes every hostname of the studio interface in `HYPERFRAMES_PREVIEW_ALLOWED_HOSTS`. A render that loads GSAP from the CDN now uses the copy the CLI ships, so compositions built from the default template render without outbound network. The image moves to Node 22.23.5 (upstream's CLI needs ≥ 22.19) and chrome-headless-shell 158.0.8127.107; the static FFmpeg pin is unchanged. Studio's preview runs sealed by default, a Blur panel joins the right dock and a Share button (HeyGen-hosted review) joins the header; the phone overlay now hides that Share button so Export stays on a 390 px screen, and is verified against the 0.10.29 bundle. The vendored HeyGen skills move to upstream `cbb4f89` (Avatar 6, HeyGen Video 1, voice cloning, the current translation API with SRT/VTT caption files) with the same six deployment edits re-applied (`heygen-skills/README.md`). Existing project paths, credentials, actions and backup layout are unchanged.

## Upgrading to 0.8.185

Read the served `hyperframes` skill first: upstream consolidated its render contract and production workflows into seven complete skills (22 including the StartOS, community and HeyGen trees). Former standalone workflows now live under `hyperframes/references/`. Snapshot supports scoped `range`/`composition` and `review`; optional provider image descriptions are disabled on the dedicated REST/MCP snapshot operation; `run_cli` requires an explicit `--describe true` opt-in. Local rendering needs no hosted account. Existing project paths, credentials, actions and backup layout are unchanged.
