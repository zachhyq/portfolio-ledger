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
1. Create `.env` in this folder with the database path, for example
   `INVESTMENT_DB_PATH=/Users/you/InvestmentData/ledger.db`. `.env` is gitignored.
   Without it, leave out `--env-file .env` below and the default
   `~/InvestmentData/ledger.db` is used.
2. Create the folder, then run:
   ```
   uv run --env-file .env python -m investment_tracker.storage.init
   ```
   This makes a new key in Keychain and an encrypted, empty database. It refuses
   to overwrite either one. When macOS asks whether Python may use Keychain,
   "Allow" asks again each time; "Always Allow" lets any program run with this
   project's Python read the key without asking.
3. Back up the key to your password manager without showing it on screen:
   ```
   security find-generic-password -s investment-tracker -a ledger-key -w | pbcopy
   ```
   Paste it into your password manager, then clear the clipboard with
   `pbcopy < /dev/null`. Without this key, the database and its backups can't be
   opened.

## Using a different data folder
If your data folder isn't `~/InvestmentData`:
- Set `INVESTMENT_DB_PATH` in `.env` to a file inside it.
- Add the folder to `.claude/settings.json`: `Read(...)` and `Edit(...)` rules in
  `permissions.deny`, and the folder in `sandbox.filesystem.denyRead`. Change the
  folder name in `CLAUDE.md` too. Otherwise Claude could open it.
- Keep it out of iCloud. A Desktop folder is synced if iCloud Drive's "Desktop &
  Documents Folders" option is on.

## Parse real receipts (run this yourself)
One file:
```
uv run python -m investment_tracker.parsers.cmc_pdf ~/InvestmentData/receipt.pdf
```
Every PDF in the folder:
```
for f in ~/InvestmentData/*.pdf; do echo "== ${f:t}"; uv run python -m investment_tracker.parsers.cmc_pdf "$f"; done
```
Compare every field with the PDF. The output holds real values: share only
`PARSE FAILED` lines with Claude.
