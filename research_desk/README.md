data: how the research desk works (a guide, not a rules file)

# Research Desk (teaching mode)

A place to learn how to read a company's financial statements. Nothing here trades, and
nothing here is a recommendation.

## Build a model for a company

```
uv run python research_desk/build_model.py AAPL
```

This makes `research_desk/models/AAPL_model.xlsx`. Any US-listed ticker works.

- **Where the numbers come from:** only the SEC's free EDGAR data, taken from the company's
  annual reports (10-K) for the last 3 fiscal years. Every statement tab shows the filing
  date and a link to the filing.
- **Missing numbers:** blanks stay blank. They are listed on the Start Here tab and are never
  guessed.
- **Downloads:** saved in `data/sec_cache/` (Apple's file is about 4 MB), so building again
  the same day downloads nothing. The builder makes at most 10 requests a second, under the
  SEC's limit.
- **SEC contact:** the SEC needs a name and email with every request. It is `SEC_USER_AGENT`
  in your private `.env` file.

## The workbook tabs

| Tab | What it is |
|---|---|
| Start Here | Color code, sources, the list of blanks. A learning file, not a recommendation. |
| Income Statement, Balance Sheet, Cash Flow | Real formulas, a "What it means" note on every line, and check rows that must be 0. |
| Ratios | Margins, growth, debt, cash and returns, each with "How to read it". |
| DCF | Yellow guesses, a 5-year forecast, terminal value, value per share and a 5x5 table. It shows a range, not a fair price. |
| Learn | Plain-English lessons. |
| Your Turn | 12 questions. Answer them before opening the last tab. |
| Answers | The answers are formulas, so they follow the model. |

**Lines marked "(worked out)"** are a 10-K total minus the named lines above it. That way the
totals match the filing exactly, even when a company uses its own line names.

## Your files

- `journal.md`: your notes, one entry per company. It stays on this Mac and is not uploaded
  to GitHub.
- `models/*.xlsx` and `AAPL-worked-example-model.xlsx` also stay on this Mac only. Rebuild
  any model with the command above.

## How Claude helps here

The research desk rules are in the project's `CLAUDE.md`:

1. Claude asks you 2-3 questions first.
2. It explains using the model's own cells.
3. It ends with one thing for you to try.
4. It never gives a buy, sell or hold verdict, or a price target.
