import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from .checker import check
from .data import make_cases
from .drafter import draft_all
from .scoring import priority

app = FastAPI(title="Letter Guard (synthetic demo)")
ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"


def load_env():
    """Tiny .env reader: KEY=value lines. Real environment variables win."""
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text().splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env()


def build(mode="auto"):
    cases = make_cases()
    letters, seeded, used = draft_all(cases, mode)
    rows = []
    for c, letter, err in zip(cases, letters, seeded):
        rows.append(dict(**c, letter=letter, issues=check(letter, c), seeded_error=err, priority=priority(c)))
    rows.sort(key=lambda r: r["priority"], reverse=True)
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return dict(mode=used, cases=rows)


@app.get("/api/cases")
def api_cases(mode: str = "auto"):
    try:
        return build(mode)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")
