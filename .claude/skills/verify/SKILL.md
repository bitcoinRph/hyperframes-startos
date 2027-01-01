---
name: verify
description: Check a change to the HyperFrames StartOS package (hyperframes-startos) before you open or merge a pull request. Not for a change to Markdown files alone.
---

# Verify a change to the HyperFrames package

Run this from the repository root. It needs no secrets and no StartOS server.

1. Run `npm ci && npm run check`. Then run `cd server && npm ci && npm run check && npm test`. If a command fails, fix the cause. Never edit a test to get green.
2. Make sure a test covers the changed behaviour. Add one if none does.
3. Try to break the change: a fresh install with empty volumes, an upgrade from the last released version, a stored value that is missing or malformed, the same action run twice. Write a test for each case that the code can reach.
4. For a change to `server/`, run the real server. Install `hyperframes@<version>` in a scratch directory. Start `server/dist/main.js` with `HF_CLI`, `HYPERFRAMES_PROJECTS_DIR`, `HF_API_KEY` and `PUPPETEER_EXECUTABLE_PATH` set. Then create a project, lint, check, snapshot and render through `/api/v1` and `/mcp`. For a change to `assets/studio-mobile.*`, look at Studio in a 390 px wide browser.
5. Push the branch. Read the result of the CI build job on the pull request. The change is not verified until CI builds the `.s9pk`.
6. List each result that only a running StartOS server can prove. Put the list in the pull request body under "Not verified: needs a server". Never install, update or restart a service on the owner's server.
7. Report the commands you ran, their result lines and the link to the CI run. A report that says only "tests pass" counts as unverified.
