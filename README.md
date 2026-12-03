# Letter Guard (synthetic demo)

A small prototype of a review step for AI-drafted demand letters.
It takes a letter and its case record, checks every checkable fact (URL, first-seen date, fee, view count,
brand, work title, rights holder), flags risky wording for a lawyer, and ranks cases by estimated value.

**All data is synthetic.** Names, URLs and emails are invented (`example.com`). This is not legal advice.

## Run
    pip install -r requirements.txt
    uvicorn app.main:app --reload      # open http://127.0.0.1:8000
    pytest                             # 3 tests

## How it works
- `app/data.py` makes 24 fake cases.
- `app/drafter.py` writes a letter per case. In the default mock mode about 40% of letters get one known error
  (wrong date, fee, brand, URL, or risky wording) so the checker has something to catch. The UI shows "seeded errors caught".
- `app/checker.py` compares letter vs. record with plain regexes. No AI involved in checking.
- `app/scoring.py`: priority = fee x p(reach contact) x evidence. The 0.7 / 0.35 weights are assumptions.
- Real drafting: copy `.env.example` to `.env`, put your key (Groq `gsk_...` or xAI Grok `xai-...`), restart the server.
  The provider is picked from the key prefix. With a key set, the page drafts all 24 letters with that model (first load
  takes a while; letters are cached in `.cache/`). Without a key it falls back to the mock template.
  Force a mode with `/api/cases?mode=mock` or `?mode=llm`. Any other OpenAI-compatible provider: set `LLM_API_KEY`,
  `LLM_BASE_URL` and `LLM_MODEL`. Request code is tested against a fake server only, not against the real APIs.
- Free plans have token-per-minute limits. The app sends one letter at a time (`LLM_WORKERS=1`), waits and retries on
  a 429 error, and saves every letter in `.cache/` as soon as it arrives. The first load can take a few minutes; if you
  stop it, the next start continues where it stopped.
- With real letters there are no seeded errors, so each flag needs a human look: it is either a real mistake or a
  format difference the checker does not understand yet.

## Limits
- It only checks facts that exist in the case record. It cannot tell if a legal claim is correct.
- Regex matching is simple; real letters would need sturdier extraction.
