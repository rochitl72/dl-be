"""
bhashini_service.py — translation through the self-hosted Bhashini (IIIT-H OneMT) service.

Self-hosted translation (the only one).
There is deliberately NO fallback model: if the translator is unreachable we raise
TranslatorOfflineError and the caller keeps the answer in English, rather than
letting a general chat LLM improvise legal text in another language.

Service: multi-file-format-translator backend (FastAPI), default http://127.0.0.1:8001
  POST /api/auth/login        -> HttpOnly cookie `bhashini_session`
  POST /api/translate/json    {"src": "en", "to": "ta", "document": {...}}  (login required)
  GET  /api/health            (no login)

Config (server .env):
  DL_TRANSLATOR_URL       default http://127.0.0.1:8001
  DL_TRANSLATOR_USER      translator account for this app
  DL_TRANSLATOR_PASSWORD  its password (local .env only, never committed)
"""
from __future__ import annotations

import logging
import os
import re
import threading
import time
import unicodedata
from collections import Counter
from typing import Dict, List, Tuple

import httpx

log = logging.getLogger("drivelegal.translator")


class TranslatorOfflineError(Exception):
    """Translator unreachable, rejected our login, or returned something unusable."""


class UnsupportedLanguageError(Exception):
    pass


# BCP-47 (what the PWA sends) -> the translator's ISO codes.
_ISO_FIX = {"od": "or"}

_lock = threading.Lock()
_client: httpx.Client | None = None
_logged_in = False
_supported: set[str] | None = None
_cache: Dict[Tuple[str, str], str] = {}
_CACHE_MAX = 2000


def _base() -> str:
    return os.environ.get("DL_TRANSLATOR_URL", "http://127.0.0.1:8001").rstrip("/")


def _iso(code: str) -> str:
    c = (code or "").strip().split("-")[0].lower()
    return _ISO_FIX.get(c, c)


def _get_client() -> httpx.Client:
    global _client
    if _client is None:
        _client = httpx.Client(base_url=_base(), timeout=httpx.Timeout(60.0, connect=4.0))
    return _client


def _login(timeout: float | None = None) -> None:
    """Log in once; the session cookie is kept in the client's cookie jar."""
    global _logged_in
    user = os.environ.get("DL_TRANSLATOR_USER", "")
    pw = os.environ.get("DL_TRANSLATOR_PASSWORD", "")
    if not user or not pw:
        raise TranslatorOfflineError(
            "DL_TRANSLATOR_USER / DL_TRANSLATOR_PASSWORD are not set in the server .env")
    c = _get_client()
    extra = {"timeout": timeout} if timeout else {}
    try:
        r = c.post("/api/auth/login", json={"username": user, "password": pw}, **extra)
        if r.status_code == 422:      # some builds key the account by e-mail
            r = c.post("/api/auth/login", json={"email": user, "password": pw}, **extra)
    except httpx.HTTPError as e:
        raise TranslatorOfflineError(f"translator unreachable: {e}") from e
    if r.status_code != 200:
        raise TranslatorOfflineError(f"translator login failed (HTTP {r.status_code})")
    _logged_in = True


def _post_json(payload: dict, timeout: float | None = None) -> dict:
    global _logged_in
    for attempt in (1, 2):
        with _lock:
            if not _logged_in:
                _login(timeout)
        try:
            r = _get_client().post("/api/translate/json", json=payload, **({"timeout": timeout} if timeout else {}))
        except httpx.HTTPError as e:
            raise TranslatorOfflineError(f"translator unreachable: {e}") from e
        if r.status_code == 401 and attempt == 1:
            with _lock:
                _logged_in = False          # session expired -> log in again once
            continue
        if r.status_code != 200:
            raise TranslatorOfflineError(f"translator HTTP {r.status_code}: {r.text[:160]}")
        return r.json()
    raise TranslatorOfflineError("translator session could not be established")


def _supported_langs() -> set[str]:
    global _supported
    if _supported is None:
        try:
            r = _get_client().get("/api/languages")
            _supported = {x["iso"] for x in r.json()["languages"]}
        except Exception as e:
            raise TranslatorOfflineError(f"could not read language list: {e}") from e
    return _supported


def check_translator_status() -> bool:
    """Cheap, login-free health probe for /api/health's background poll."""
    try:
        r = httpx.get(f"{_base()}/api/health", timeout=3.0)
        j = r.json()
        return bool(j.get("ok") and j.get("model_weights_ready"))
    except Exception:
        return False


# ── layout-preserving translation ─────────────────────────────────────────────

_BULLET_RE = re.compile(r"^(\s*(?:[•\-*]|\d+[.)])\s+)(.*)$")
_NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


# Section references ("§194D", "s.185(a)", "MV Act §184(c)") must not be transliterated by the MT
# model ("194D" -> "194டி"). They are swapped for opaque tokens before translation and put back after.
_SEC_RE = re.compile(r"(?:MV Act\s*)?(?:§+|\bs\.|\bsec(?:tion)?s?\.?)\s*\d+[A-Z]?(?:\s*\([a-z0-9]+\))*(?:\s*(?:/|r/w|,|and)\s*\d+[A-Z]?(?:\s*\([a-z0-9]+\))*)*", re.I)


def _shield(body: str):
    refs: List[str] = []
    def sub(m):
        refs.append(m.group(0))
        return f"ZQ{len(refs) - 1}Z"
    return _SEC_RE.sub(sub, body), refs


_TOK_RE = re.compile(r"z\s*q\s*(\d+)\s*z", re.I)   # the MT may lower-case or space out the placeholder


def _unshield(tr: str, refs: List[str]) -> str:
    seen = set()
    def back(m):
        i = int(m.group(1))
        if i < len(refs):
            seen.add(i)
            return refs[i]
        return m.group(0)
    tr = _TOK_RE.sub(back, tr)
    missing = [r for i, r in enumerate(refs) if i not in seen]
    tr = re.sub(r"\*\s+\*", "**", tr)          # the translator returns "* *" for markdown bold "**"
    return tr + (f" ({'; '.join(missing)})" if missing else "")


def _numbers(s: str) -> Counter:
    # "१०००" and "1,000" are the same figure
    return Counter("".join(str(unicodedata.digit(c)) for c in n if c != "," and c != ".") for n in _NUM_RE.findall(s))


# the translator often writes a colon as the visarga letter ("कुलः", "மொத்தம்ஃ")
_FAKE_COLON = re.compile("[\u0903\u0983\u0a83\u0b03\u0b83\u0c03\u0c83\u0d03](?=\\s|\\*|$)")


def _restore_colons(source: str, tr: str) -> str:
    missing = source.count(":") - tr.count(":")
    return _FAKE_COLON.sub(":", tr, count=missing) if missing > 0 else tr


def translate_text_checked(
    text: str,
    target_language_code: str,
    source_language_code: str = "en-IN",
) -> dict:
    """Translate keeping line breaks and bullets. Returns
    {"text": str, "numbers_preserved": bool}. numbers_preserved is False when a
    figure (fine amount, section number) present in the source is missing from the
    output -- in a legal answer that must never pass silently."""
    src, tgt = _iso(source_language_code), _iso(target_language_code)
    if not text.strip() or src == tgt:
        return {"text": text, "numbers_preserved": True}

    key = (text, f"{src}>{tgt}")
    if key in _cache:
        return {"text": _cache[key], "numbers_preserved": True}

    langs = _supported_langs()
    if tgt not in langs or src not in langs:
        raise UnsupportedLanguageError(f"language not supported by the translator: {src}->{tgt}")

    lines = text.split("\n")
    jobs: Dict[str, tuple] = {}
    for i, ln in enumerate(lines):
        if not ln.strip():
            continue
        m = _BULLET_RE.match(ln)
        prefix, body = (m.group(1), m.group(2)) if m else ("", ln)
        shielded, refs = _shield(body)
        jobs[f"l{i}"] = (i, prefix, body, shielded, refs)

    out = list(lines)
    kept = 0                       # lines left in English because a figure went missing
    keys: List[str] = list(jobs)
    for start in range(0, len(keys), 40):                   # one request per ≤40 lines
        chunk = keys[start:start + 40]
        res = _post_json({"src": src, "to": tgt, "document": {k: jobs[k][3] for k in chunk}})
        doc = res.get("document")
        if not isinstance(doc, dict):
            raise TranslatorOfflineError("translator returned an unexpected document shape")
        for k in chunk:
            i, prefix, body, shielded, refs = jobs[k]
            tr = _unshield(str(doc.get(k, shielded)), refs)
            if body.count("**") != tr.count("**"):          # MT mangled bold markers -> drop them
                tr = tr.replace("**", "")
            tr = _restore_colons(body, tr)
            if _numbers(body) - _numbers(tr):   # a wrong amount is worse than an English line
                log.warning("translation dropped a figure: %r -> %r", body[:120], tr[:120])
                kept += 1
                continue
            out[i] = prefix + tr

    result = "\n".join(out)
    if not kept:
        if len(_cache) > _CACHE_MAX:
            _cache.clear()
        _cache[key] = result
    return {"text": result, "numbers_preserved": True, "lines_kept_in_source": kept}


def translate_text(text: str, target_language_code: str, source_language_code: str = "en-IN") -> str:
    return translate_text_checked(text, target_language_code, source_language_code)["text"]


# ── incoming messages ─────────────────────────────────────────────────────────

# one language per script; Devanagari is read as Hindi (Marathi shares it)
_SCRIPTS = (("hi", 0x0900, 0x097F), ("bn", 0x0980, 0x09FF), ("pa", 0x0A00, 0x0A7F), ("gu", 0x0A80, 0x0AFF),
            ("or", 0x0B00, 0x0B7F), ("ta", 0x0B80, 0x0BFF), ("te", 0x0C00, 0x0C7F), ("kn", 0x0C80, 0x0CFF),
            ("ml", 0x0D00, 0x0D7F))
_RETRY_AFTER = 30.0
_down_until = 0.0


def script_language(text: str) -> str | None:
    """Language of a message written mostly in an Indian script, else None."""
    letters = [c for c in text or "" if unicodedata.category(c)[0] in "LM"]
    if not letters:
        return None
    counts = Counter(iso for c in letters for iso, lo, hi in _SCRIPTS if lo <= ord(c) <= hi)
    if not counts:
        return None
    iso, n = counts.most_common(1)[0]
    return iso if n * 2 >= len(letters) else None


def incoming_to_english(text: str) -> dict | None:
    """{"english", "lang"} for a message in an Indian script. None when it is not one, the translator is
    not set up or not answering, or a figure got lost; the caller then reads the original."""
    global _down_until
    lang = script_language(text)
    if not lang or not os.environ.get("DL_TRANSLATOR_USER") or time.monotonic() < _down_until:
        return None
    wait = float(os.environ.get("DL_TRANSLATOR_INPUT_TIMEOUT", "8") or 8)
    try:
        res = _post_json({"src": lang, "to": "en", "document": {"l0": text[:600]}}, timeout=wait)
        english = str((res.get("document") or {}).get("l0") or "").strip()
    except Exception as exc:
        log.warning("incoming translation unavailable: %s", exc)
        _down_until = time.monotonic() + _RETRY_AFTER
        return None
    if not english or script_language(english) or _numbers(text[:600]) - _numbers(english):
        log.info("incoming translation rejected: %r", english[:80])
        return None
    return {"english": english, "lang": lang}
