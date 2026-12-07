# Investment tracker

Personal, local-only portfolio tracker. See `docs/PLAN.md` for the design and
`docs/STATUS.md` for progress.

## First-time setup (macOS)
1. Create the private data folder, outside this repo and outside iCloud Drive:
   `mkdir -p ~/InvestmentData`
2. Open this folder in VS Code (File > Open Folder).
3. Install [uv](https://docs.astral.sh/uv/) if needed (`brew install uv`).
4. Open the terminal in VS Code (View > Terminal) and run:
   ```
   uv sync
   uv run python -m unittest discover -s tests -t .
   ```
   `uv sync` creates `.venv` and installs the versions in `uv.lock`. There is no
   need to activate it.
5. Select the `.venv` interpreter when VS Code asks.
6. Install the Claude Code extension from the Extensions view, then open it and
   sign in.

## Create the database (once)
1. Optional: to use a folder other than `~/InvestmentData`, create `.env` in this
   folder with a line such as
   `INVESTMENT_DB_PATH=/Users/you/InvestmentData/ledger.db`.
2. Create the folder, then run:
   ```
   uv run --env-file .env python -m investment_tracker.storage.init
   ```
   This makes a new key in Keychain and an encrypted, empty database. It refuses
   to overwrite either one.
3. Back up the key to your password manager without showing it on screen:
   ```
   security find-generic-password -s investment-tracker -a ledger-key -w | pbcopy
   ```
   Paste it into your password manager, then clear the clipboard with
   `pbcopy < /dev/null`. Without this key, the database and its backups can't be
   opened.

## Using a different data folder
If your data folder isn't `~/InvestmentData`, change it in `CLAUDE.md` and
`.claude/settings.json`.

## Parse a real receipt (run this yourself)
```
uv run python -m investment_tracker.parsers.cmc_pdf ~/InvestmentData/receipt.pdf
```
Compare every field with the PDF. Don't paste real output into Claude.
