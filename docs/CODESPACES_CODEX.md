# Working on Tirs in GitHub Codespaces with Codex

This guide connects a coding agent to the live Codespaces checkout. It does not connect the agent to this ChatGPT conversation; Codex runs as a separate coding session using the same repository.

## Recommended: Codex VS Code extension

1. Open the Tirs repository in GitHub Codespaces.
2. Open the Extensions panel.
3. Search for **Codex** published by **OpenAI** and install it in the Codespace.
4. Open the Codex panel and sign in with the ChatGPT account.
5. Open the repository root `/workspaces/Tirs` and start a task. Codex reads the repository's root `AGENTS.md` instructions.
6. Ask Codex to inspect the current branch and working tree before editing. Do not discard local changes.

## Terminal alternative

In the Codespaces terminal, install the CLI:

```bash
npm install -g @openai/codex
```

Then start it from the repository:

```bash
cd /workspaces/Tirs
codex
```

Choose **Sign in with ChatGPT** when prompted. If browser sign-in cannot complete in the Codespaces environment, use the VS Code extension route.

## Current Tirs workflow

- The GitHub integration in ChatGPT can inspect and prepare repository changes and pull requests.
- Codex in Codespaces can inspect the actual working tree, run Docker Compose, query the local PostgreSQL container, and execute tests.
- These are separate sessions. Share the Codex task summary, relevant diffs, and command output in the Tirs ChatGPT conversation when coordination is needed.
- Never paste secrets, database passwords, API keys, or private manuscript files into chat.
- Work on `m1/data-foundation` until the owner explicitly approves another branch or a merge.
- Do not modify `README.md` or `LICENSE` without explicit approval.
- Do not merge PR #1 without explicit approval.

## Safe initial check

```bash
git status --short --branch
git branch --show-current
git log -1 --oneline
```

Review any local modifications before pulling or switching branches. Do not use destructive reset, clean, or restore commands to resolve conflicts.
