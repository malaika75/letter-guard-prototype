import hashlib
import json
import os
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import httpx

from .data import BRANDS

CACHE_FILE = Path(__file__).resolve().parent.parent / ".cache" / "letters.json"

TEMPLATE = """Re: Unlicensed use of "{title}"

Dear {infringer} Legal Team,

On behalf of {holder}, we are writing about your advertisement on {platform} ({url}), first observed on {date}. The ad uses "{title}" and has received approximately {views:,} views.

{holder} has not granted {infringer} a license for this use. We propose a retroactive license for ${fee:,}. Please reply to this letter.

Sincerely,
{holder}"""

ERROR_KINDS = ["date", "amount", "brand", "url", "risky"]

PROMPT = """You draft a short, polite licensing demand letter for a SYNTHETIC demo (all parties are fictional).
The letter is written by sender_rights_holder and addressed to recipient_brand. It tells the brand that its ad used the sender's work without a license and asks the brand to pay license_fee_usd for a retroactive license. The sender is the one asking to be paid. Never write that the sender will pay, or that the sender asks for a license.
recipient_email is the brand's address where this letter is sent. Do not tell the brand to contact that address; ask them to reply to this letter.
Use ONLY the facts below. Do not add facts, threats or legal claims.
Copy exactly: ad_url as given, first_seen_date as YYYY-MM-DD, the fee as $ with thousands commas (for example $1,440), views as "N views" with commas, and all names. Use plain keyboard hyphens and spaces.
Sign the letter with the name of sender_rights_holder.
Return only the letter text, starting with a "Re:" line.

FACTS:
{facts}"""

FACT_KEYS = ("holder", "title", "infringer", "platform", "url", "first_seen", "views", "fee", "contact")


def mock_draft(case, idx, error=None):
    d = dict(title=case["title"], infringer=case["infringer"], holder=case["holder"],
             platform=case["platform"], url=case["url"], date=case["first_seen"],
             views=case["views"], fee=case["fee"], contact=case["contact"])
    if error == "date":
        d["date"] = (date.fromisoformat(case["first_seen"]) + timedelta(days=9)).isoformat()
    elif error == "amount":
        d["fee"] = case["fee"] * 10
    elif error == "brand":
        d["infringer"] = BRANDS[(idx + 1) % len(BRANDS)]
    elif error == "url":
        d["url"] = case["url"].rsplit("-", 1)[0] + "-0000"
    text = TEMPLATE.format(**d)
    if error == "risky":
        text = text.replace("Sincerely", "Continued willful infringement may lead to criminal liability.\n\nSincerely")
    return text


GROQ_BASE = "https://api.groq.com/openai/v1"
XAI_BASE = "https://api.x.ai/v1"


def llm_config():
    """Picks the provider from the key. Groq keys start with gsk_, xAI (Grok) keys with xai-.
    Env vars: GROQ_API_KEY / XAI_API_KEY (or LLM_API_KEY), optional LLM_MODEL / GROQ_MODEL / XAI_MODEL,
    optional LLM_BASE_URL for any other OpenAI-compatible provider. Returns None if no key is set."""
    key = os.getenv("LLM_API_KEY") or os.getenv("GROQ_API_KEY") or os.getenv("XAI_API_KEY")
    if not key:
        return None
    custom = os.getenv("LLM_BASE_URL") or os.getenv("XAI_BASE_URL")
    if custom:
        base, provider = custom, "custom"
    elif key.startswith("xai-"):
        base, provider = XAI_BASE, "xai"
    else:
        base, provider = GROQ_BASE, "groq"
    default = {"groq": "openai/gpt-oss-20b", "xai": "grok-4", "custom": ""}[provider]
    model = os.getenv("LLM_MODEL") or (os.getenv("XAI_MODEL") if provider == "xai" else os.getenv("GROQ_MODEL")) or default
    if not model:
        raise RuntimeError("Set LLM_MODEL in .env for a custom provider.")
    return dict(key=key, model=model, base=base.rstrip("/"), provider=provider)


_sleep = time.sleep


def _retry_wait(resp):
    """Seconds to wait after a 429: Retry-After header, or 'try again in 5.2s' from the message."""
    ra = resp.headers.get("retry-after")
    if ra:
        try:
            return float(ra)
        except ValueError:
            pass
    m = re.search(r"try again in ([\dhms.]+)", resp.text)
    if m:
        unit = {"ms": 0.001, "s": 1, "m": 60, "h": 3600}
        return sum(float(n) * unit[u] for n, u in re.findall(r"([\d.]+)(ms|h|m|s)", m.group(1)))
    return 20.0


def llm_draft(case, cfg, client=None, retries=8):
    facts = {"sender_rights_holder": case["holder"], "work_title": case["title"],
             "recipient_brand": case["infringer"], "platform": case["platform"], "ad_url": case["url"],
             "first_seen_date": case["first_seen"], "views": case["views"], "license_fee_usd": case["fee"],
             "recipient_email": case["contact"]}
    body = {"model": cfg["model"],
            "messages": [{"role": "user", "content": PROMPT.format(facts=json.dumps(facts, indent=1))}]}
    http = client or httpx.Client(timeout=120)
    for attempt in range(retries):
        r = http.post(cfg["base"] + "/chat/completions", json=body,
                      headers={"Authorization": f"Bearer {cfg['key']}"})
        if r.status_code == 429 and attempt < retries - 1:
            _sleep(min(_retry_wait(r) + 1, 65))  # rate limit: wait, then try the same letter again
            continue
        if r.status_code != 200:
            raise RuntimeError(f"LLM API error {r.status_code} from {cfg['base']} (model {cfg['model']}): {r.text[:200]}")
        text = (r.json()["choices"][0]["message"].get("content") or "").strip()
        if not text:
            raise RuntimeError(f"Model {cfg['model']} returned an empty letter. Try another model in .env.")
        return text


def _cache_key(case, model):
    facts = json.dumps({k: case[k] for k in FACT_KEYS}, sort_keys=True)
    return hashlib.sha1((model + PROMPT + facts).encode()).hexdigest()


def draft_all(cases, mode="auto", seed=11, client=None):
    """Returns (letters, seeded_errors, mode_used).
    mode: "mock" = fixed template with seeded errors; "llm" = Groq or xAI via an OpenAI-compatible API;
    "auto" = llm when XAI_API_KEY is set, otherwise mock."""
    cfg = llm_config() if mode in ("auto", "llm") else None
    if mode == "llm" and not cfg:
        raise RuntimeError("No API key found. Add GROQ_API_KEY to the .env file.")
    if cfg:
        cache = json.loads(CACHE_FILE.read_text()) if CACHE_FILE.exists() else {}

        def one(c):
            k = _cache_key(c, cfg["model"])
            if k not in cache:
                cache[k] = llm_draft(c, cfg, client)
                CACHE_FILE.parent.mkdir(exist_ok=True)
                CACHE_FILE.write_text(json.dumps(cache))  # save after every letter so progress survives errors
            return cache[k]

        workers = int(os.getenv("LLM_WORKERS", "1"))  # 1 = one letter at a time, kind to free-tier limits
        with ThreadPoolExecutor(workers) as ex:
            letters = list(ex.map(one, cases))
        return letters, [None] * len(cases), "llm:" + cfg["provider"] + "/" + cfg["model"]
    r = random.Random(seed)
    letters, seeded, k = [], [], 0
    for i, c in enumerate(cases):
        err = None
        if r.random() < 0.4:
            err = ERROR_KINDS[k % len(ERROR_KINDS)]
            k += 1
        letters.append(mock_draft(c, i, err))
        seeded.append(err)
    return letters, seeded, "mock"
