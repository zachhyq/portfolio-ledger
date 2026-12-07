# Investment tracker

A personal app that imports broker trade confirmations (PDFs), stores them in an
encrypted local database and shows portfolio performance. One user, running only
on the owner's Mac.

## At the start of every task
- Read `docs/STATUS.md` for the current phase and the next task.
- `docs/PLAN.md` holds the design, decisions and timeline.
- Propose a short plan and wait for agreement before changing files.

## Privacy rules: never break these
- Never read, list, open or ask for anything in `~/InvestmentData`, or any real
  receipt, database, export, backup or log. The owner runs real imports.
- Use only fake data. Tests generate fake receipts; never copy real values in.
- Error messages and logs must not contain receipt text, names, addresses or
  account numbers.
- Never commit PDFs, CSVs, databases, keys or `.env` files.
- App code makes no network calls unless `docs/PLAN.md` allows it.

## Code rules
- Python 3.12 or later. Prefer the standard library.
- Use uv for everything Python: `uv run` to run code, `uv add` (`uv add --dev` for
  test-only packages) to change dependencies. Commit `uv.lock`.
- Money is never a float. Database: integer cents for money; integer millionths
  for quantities, prices and exchange rates. Python: `Decimal`.
- Parsers reject what they can't verify (`ParseError`). Never guess or silently fix.
- Each broker parser outputs the same standard transaction fields. Nothing outside
  a parser knows a broker's layout.
- All database access goes through `investment_tracker/storage/`.
- Run the tests before saying a task is done:
  `uv run python -m unittest discover -s tests -t .`

## At the end of every task
- Update `docs/STATUS.md`: what was done, the next task, open questions.
- Suggest a commit message. Commit only when the owner agrees.
