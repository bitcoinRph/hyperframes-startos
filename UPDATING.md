# Updating the upstream version

This package wraps [heygen-com/hyperframes](https://github.com/heygen-com/hyperframes). "Upstream" means that monorepo. The runtime comes from the `hyperframes` npm package it publishes; the `hyperframes/` git submodule holds the matching source, used for the skills library, the LICENSE symlink and the icon.

## Where the version lives

Four places must agree:

| Place                                  | What                                                        |
| -------------------------------------- | ----------------------------------------------------------- |
| `startos/versions/current.ts`          | `version: '<upstream>:<downstream>'`                        |
| `Dockerfile`                           | `ARG HYPERFRAMES_VERSION=<upstream>` (the npm tag installed) |
| `hyperframes/` submodule               | checked out at tag `v<upstream>`                            |
| `skills/README.md`                     | the upstream skill count, if it changed                     |

## Determining the upstream version

```sh
npm view hyperframes version                 # the published CLI
git -C hyperframes fetch --depth 1 origin tag v<version>
```

Releases are tagged `v<version>` and documented in `hyperframes/releases/v<version>.md`; the npm version and the git tag carry the same number.

## Applying the bump

1. Move the submodule: `git -C hyperframes fetch --depth 1 origin tag v<version> && git -C hyperframes checkout v<version>`.
2. Set `HYPERFRAMES_VERSION` in `Dockerfile`.
3. Edit `startos/versions/current.ts`: new upstream version, downstream `0`, release notes summarizing `hyperframes/releases/v<version>.md` in every locale. Then re-pin the bundle: `npm run build && python3 -I -S -B .github/scripts/isolated-signer.py pin-bundle`, and commit `.github/release/signer-pins.json` (every change under `startos/` needs this; the PR checks fail on a stale pin).
4. Re-read `hyperframes/packages/cli/src/docker/Dockerfile.render`: if upstream changed the Node base image, the Chrome install (`CHROME_HEADLESS_SHELL_VERSION`, `PLAYWRIGHT_VERSION`), the system packages or the static FFmpeg pin (`FFMPEG_RELEASE`, `FFMPEG_BUILD` and both sha256s), mirror it in `Dockerfile`. Check `engines.node` of the published package against the base image.
5. Compare `hyperframes/skills/` against `skills/README.md` (skill added, renamed or removed) and against the command map in `skills/hyperframes-server/SKILL.md`. Compare `hyperframes --help` output against `allowedCliCommands` in `server/src/util/cli.ts` and the `render` flags against `server/src/jobs.ts`.
6. Studio on a phone: `assets/studio-mobile.js` drives Studio's own controls (the tab strip, "Maximize panel", "Restore panel", "Close group", the "Window" menu) and hides the header's "Share" button (found by its text) so Export fits. `assets/patch-studio.mjs` fails the image build when those strings leave the bundle; when it does, read `hyperframes/packages/studio/src/components/dock/` and `StudioHeader.tsx` for the new names, and re-check the header selector (`#root > div > div:first-child`) and the 600 px floor (`MIN_PREVIEW_W`, `MIN_SIDE_W_FLOOR` in `dockLayout.ts`). Verify with a 390 px wide browser: side groups closed, Export visible, the bar's three buttons work. Also check the Host gate (`refuseUnknownHost` in `packages/cli/src/server/studioServer.ts`, `HYPERFRAMES_PREVIEW_ALLOWED_HOSTS` in `requestIdentity.ts`): `startos/main.ts` passes every hostname of the studio interface, and a request with a foreign `Host` header must answer 403 while a listed one answers 200.
7. Community skills: `git -C community-skills fetch --depth 1 origin && git -C community-skills checkout origin/master`; read the diff of every copied skill's `SKILL.md` and scripts before moving the pin (they run on agent machines, and upstream warns they are not curated). All eight are copied once from the complete tree. Review additions/removals, update the routing table and exact inventory assertion in `server/test/skills-library.test.ts`, and regenerate the two SKILL.md overlays per `community-adaptations/README.md`. Preserve the declared deployment section and do not change creative assets or scripts without separate review.
8. HeyGen skills (`heygen-skills/`, a vendored copy, not a submodule): follow "Refreshing the copy" in `heygen-skills/README.md` and re-apply the edits listed there.
9. Run `npm run check`, then in `server/`: `npm ci && npm run check && npm test`.
10. Run the application production build and a disposable local create/lint/check/snapshot/render smoke. Build both `.s9pk` architectures through reviewed PR CI. Live installation requires independent artifact QA and a verified complete backup; do not install or restart merely to finish source review.
11. After independent code and artifact QA, merge to `main`. The Tag and Release workflow builds, signs and QA-checks both `.s9pk` files, then tags `v<version>` and publishes them as a GitHub release (see `README.md`, Releases). The stable signer needs the approved publisher key in the `DEV_KEY` secret of the `stable-signing` environment; without it the release fails at the sign step and publishes nothing. The release QA (`.github/scripts/native-package-qa.py`) runs `hyperframes media-use resolve --doctor --json` inside the packed image and fails on any check that is not ok, not flagged `optional: true` and not credential-dependent (`DOCTOR_CREDENTIAL`). When an upstream bump adds a doctor check, run the doctor with the new CLI and extend those lists before merging. The draft release of a version that failed QA stays bound to its commit, so the retry needs the next downstream number.

## HeyGen CLI dependency

`assets/install-heygen.sh` pins official `heygen-com/heygen-cli` v0.10.0 static release archives for Linux amd64 and arm64. Refresh the version, both SHA-256 hashes and the Docker version assertion together. Compare the CDN stable pointer with the GitHub stable release, compare both downloaded archive digests with GitHub asset `digest` and official `checksums.txt`, inspect source/release changes and preserve LICENSE/README/NOTICE. Never use the upstream pipe-to-shell installer or run `heygen update` in a released image.

Run the Docker contract tests with `cd server && npm test`. For an isolated real-binary REST/MCP check, run `HF_TOOLING_CLI=<absolute reviewed hyperframes binary> HF_TOOLING_HEYGEN=<absolute reviewed heygen binary> node --test --import tsx test/tooling-contract.test.ts` from `server/`. This opt-in test uses an empty scratch HOME, removes provider settings, omits curl from child PATH (doctor's optional CDN probe cannot execute), and checks actual binary discovery/version plus the honest unauthenticated row. It performs no login, generation or model downloads. Both native architecture image builds must also pass their build-time `--version`/`--help` checks; a verified arm64 archive alone is not native execution evidence.

## Wrapper-only changes

Keep the upstream version and increment the downstream revision in `current.ts`. Bump `HF_SERVER_VERSION` in `Dockerfile` and `version` in `server/package.json` when the API or MCP surface changes.
