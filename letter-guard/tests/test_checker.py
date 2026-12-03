from app.main import build


def test_every_seeded_error_is_flagged():
    rows = build("mock")["cases"]
    seeded = [r for r in rows if r["seeded_error"]]
    assert seeded, "demo should contain seeded errors"
    assert all(r["issues"] for r in seeded)


def test_clean_letters_have_no_issues():
    rows = build("mock")["cases"]
    clean = [r for r in rows if not r["seeded_error"]]
    assert clean and all(not r["issues"] for r in clean)


def test_ranking_is_by_priority():
    p = [r["priority"] for r in build("mock")["cases"]]
    assert p == sorted(p, reverse=True)


def test_llm_path_with_fake_server():
    import httpx
    from app.data import make_cases
    from app.drafter import draft_all, mock_draft
    import os
    seen = {}

    def handler(req):
        seen["auth"] = req.headers["authorization"]; seen["url"] = str(req.url)
        return httpx.Response(200, json={"choices": [{"message": {"content": "Re: x"}}]})

    os.environ["XAI_API_KEY"] = "xai-test"
    cases = make_cases(2)
    import app.drafter as d
    d.CACHE_FILE = d.CACHE_FILE.with_name("test_cache.json")
    letters, seeded, used = draft_all(cases, "auto", client=httpx.Client(transport=httpx.MockTransport(handler)))
    d.CACHE_FILE.unlink(missing_ok=True)
    del os.environ["XAI_API_KEY"]
    assert letters == ["Re: x", "Re: x"] and used.startswith("llm:")
    assert seen["auth"] == "Bearer xai-test" and seen["url"].endswith("/v1/chat/completions")


def test_provider_is_picked_from_key(monkeypatch):
    from app.drafter import llm_config
    for k in ("LLM_API_KEY", "GROQ_API_KEY", "XAI_API_KEY", "LLM_BASE_URL", "XAI_BASE_URL", "XAI_MODEL", "GROQ_MODEL", "LLM_MODEL"):
        monkeypatch.delenv(k, raising=False)
    assert llm_config() is None
    monkeypatch.setenv("XAI_API_KEY", "gsk_abc")
    monkeypatch.setenv("XAI_MODEL", "grok-4")
    c = llm_config()
    assert c["provider"] == "groq" and c["base"] == "https://api.groq.com/openai/v1" and c["model"] == "openai/gpt-oss-20b"
    monkeypatch.setenv("XAI_API_KEY", "xai-abc")
    c = llm_config()
    assert c["provider"] == "xai" and c["base"] == "https://api.x.ai/v1" and c["model"] == "grok-4"


def test_429_is_retried_and_progress_is_cached(tmp_path, monkeypatch):
    import httpx
    import app.drafter as d
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, text='{"error":{"message":"Please try again in 2.5s."}}')
        return httpx.Response(200, json={"choices": [{"message": {"content": "Re: ok"}}]})

    waits = []
    monkeypatch.setattr(d, "_sleep", lambda s: waits.append(s))
    monkeypatch.setattr(d, "CACHE_FILE", tmp_path / "c.json")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_x")
    for k in ("LLM_API_KEY", "XAI_API_KEY", "LLM_BASE_URL", "XAI_BASE_URL"):
        monkeypatch.delenv(k, raising=False)
    from app.data import make_cases
    letters, _, used = d.draft_all(make_cases(2), "llm", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert letters == ["Re: ok", "Re: ok"] and used.startswith("llm:groq/")
    assert waits == [3.5] and (tmp_path / "c.json").exists()
    assert d._retry_wait(httpx.Response(429, text="try again in 1m2.5s")) == 62.5


def test_lookalike_dashes_and_spaces_do_not_cause_false_flags():
    from app.checker import check
    c = dict(url="https://example.com/a/ad-1", first_seen="2026-10-08", fee=8400, views=1400000,
             infringer="Acme", title="T", holder="H")
    letter = 'Dear Acme Legal Team, H owns "T". See https://example.com/a/ad-1, seen on 2026\u201110\u201108, with 1,400,000\u202fviews. Fee $8,400.'
    assert check(letter, c) == []


def test_role_mixup_and_wrong_signature_are_flagged():
    from app.checker import check
    c = dict(url="https://example.com/a/ad-1", first_seen="2026-10-08", fee=40, views=4000,
             infringer="Acme", title="T", holder="Rights Co")
    bad = ('Dear Acme Legal Team, Rights Co owns "T". See https://example.com/a/ad-1, seen 2026-10-08, '
           '4,000 views.\nWe would like to request a license and are prepared to pay $40.\nSincerely,\nAcme')
    kinds = {i["kind"] for i in check(bad, c)}
    assert {"Sender", "Role mix-up"} <= kinds
