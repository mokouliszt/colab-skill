# colab-skill

English | [日本語](README.ja.md)

An Agent Skill for Claude (web / mobile) and ChatGPT Work to operate **Google Colab** via the official [Google Colab CLI](https://github.com/googlecolab/google-colab-cli). Run scripts and notebooks on GPU/TPU runtimes, transfer files, and fetch execution logs directly from your chats.

Since cloud AI sandboxes cannot open a browser for interactive OAuth consent, this skill supports three ways to authenticate:

1. **Remote OAuth flow**: Open a sign-in URL and paste back the one-time code. See Method 1.
2. **Bundled token (Recommended)**: Package `auth/token.json` inside the skill file. Upload it once, and every chat can use it. See Method 2.
3. **Attached to a chat**: Install the skill as in Method 1, then upload your `token.json` to a single chat for one-off use.

## Method 1: Install without credentials (Remote OAuth)

Download `colab-skill.skill` from the [latest release](https://github.com/mokouliszt/colab-skill/releases/latest) and upload it as a custom skill in Claude or ChatGPT. If your app only accepts `.zip`, rename the file; the format is the same.

Then ask the agent something like *"List my Colab sessions"*. On first use, it gives you a sign-in URL and asks for the one-time code.

## Method 2: Install with a bundled credential (Private package, Recommended)

1. **Generate a Colab CLI token** on your local machine (Linux, macOS, or WSL) with [uv](https://docs.astral.sh/uv/getting-started/installation/):

   ```sh
   uv tool install google-colab-cli
   colab --auth=oauth2 sessions   # Opens a browser to sign in once
   ```

   The credentials will be stored at `~/.config/colab-cli/token.json`.

   > **No local machine? (Mobile only):**
   > Use Method 1 once via the remote OAuth flow, then ask the agent: *"Export Colab credentials for bundling"*. It will provide the file as a chat download. You can also ask it to build the private package for you.

2. **Build your private package** from a clone of this repository (Python 3, standard library only):

   ```sh
   python3 .github/scripts/package_skill.py skills/colab-skill \
     --token ~/.config/colab-cli/token.json
   # -> dist/colab-skill-private.skill
   ```

   To include a Google Cloud project ID, add `--project` followed by your ID (see the next section).

3. **Upload it to your personal account** on Claude or ChatGPT.

   At the start of each task, the agent copies the token to `~/.config/colab-cli/` with `0600` permissions.

## Google Cloud project ID (optional)

`colab new` sometimes fails with HTTP 503 while the Colab website still hands out the same GPU ([google-colab-cli#282](https://github.com/googlecolab/google-colab-cli/issues/282)). With a project ID, the skill requests machines through the official Colab API instead. The API waits for a machine and says why when there is none. It does not make a scarce GPU available.

1. [Create a Google Cloud project](https://console.cloud.google.com/projectcreate) with the account you use for Colab.
2. Enable the [Colab API](https://console.cloud.google.com/apis/library/colaboratory.googleapis.com) in it. You do not need to create credentials.
3. Pass the project **ID**, not the project name, to `package_skill.py` with `--project`, or tell it to the agent in the chat.

Runtimes use your Colab compute units as usual. The project does not need a billing account, according to [a user report](https://github.com/googlecolab/google-colab-cli/issues/282). Leave billing unlinked to rule out charges on the Google Cloud side.

Without a project ID, the skill falls back to `colab new`.

## Repository layout

```
skills/colab-skill/
  SKILL.md                        # Agent instructions and command reference
  scripts/install_cli.sh          # Installs the Colab CLI and applies the fixes below
  scripts/new_session.py          # Creates a session through the Colab API or the CLI
  scripts/prepare_auth.py         # Validates and sets up credentials (never logs secrets)
  scripts/remote_login.py         # Two-step remote OAuth (URL -> code) for multi-turn chats
  patches/attach-and-recover.patch
  auth/*.example                  # Templates; real files are git-ignored
.github/scripts/package_skill.py  # Builds the .skill file
```

`attach-and-recover.patch` adds `colab attach` to CLI 0.8.1 and picks up a machine that Colab assigned after the request had already failed. It is a modified version of [google-colab-cli#399](https://github.com/googlecolab/google-colab-cli/pull/399) that ignores machines started in the browser or by another client. The installer skips it when the CLI already has `attach` or the code no longer matches.

## Releases

Pushing a change under `skills/` to `main` runs `.github/workflows/release.yml`. It raises the last version by one (`v0.1` to `v0.2`), builds `colab-skill.skill` without credentials, and publishes both with a change list. To choose the version yourself, run the workflow from the Actions tab with a tag such as `v1.0`. Add `[skip ci]` to a commit message to push without a release.

## Security notes

- **Refresh token**: The bundled file contains a long-lived refresh token. Anyone who gets it can run Colab jobs on your Google account until you revoke it, so do not share, publish, or commit a package that contains it.
- **Shared workspaces**: If you upload a private package to a Team or Enterprise workspace, other members may be able to read it. Check who can see the skill before uploading.
- **Chat history**: Exporting your token through chat leaves the file in that chat. Delete the chat after downloading if you do not want to keep it there.
- **Git**: `.gitignore` covers `.skill`, `.zip`, and everything in `skills/*/auth/` except the `.example` files. Check `git status` before committing anyway.
- **Leaked token**: Revoke the app under [Third-party apps & services](https://myaccount.google.com/connections) in your Google Account, then rebuild your private package.

## Requirements

- Python 3.9+ (pre-installed in standard sandbox environments)
- Google Colab CLI (automatically installed by the agent in the sandbox if missing)

## License

[MIT](LICENSE). The bundled patch contains code from google-colab-cli under Apache-2.0; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
