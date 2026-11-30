"""A small client for OpenAI-compatible chat APIs (Gemini and Groq both offer one), with retries and a disk cache.

Keys: set GEMINI_API_KEY / GROQ_API_KEY. Free tiers are small, so every response is saved under runs/ and a
saved response is reused instead of calling the model again. Delete the file to force a new call.
"""

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    key_env: str


PROVIDERS = {
    "gemini": Provider("gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"),
    "groq": Provider("groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY"),
}

RETRY_STATUSES = {429, 500, 502, 503, 504}


class LLMError(RuntimeError):
    pass


def chat(provider: str, model: str, messages: list[dict], temperature: float = 0.2, max_attempts: int = 6) -> dict:
    """Send one chat request. Returns the parsed JSON response. Backs off on rate limits and overloads."""
    p = PROVIDERS[provider]
    key = os.environ.get(p.key_env)
    if not key:
        raise LLMError(f"set {p.key_env} to call {provider}")
    body = json.dumps({"model": model, "messages": messages, "temperature": temperature}).encode()
    request = urllib.request.Request(
        f"{p.base_url}/chat/completions",
        data=body,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "User-Agent": "company-summaries/0.1",  # Groq blocks the default Python-urllib agent
        },
    )

    delay = 5.0
    for attempt in range(1, max_attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:300]
            if e.code not in RETRY_STATUSES or attempt == max_attempts:
                raise LLMError(f"{provider} {model}: HTTP {e.code}: {detail}") from e
            wait = float(e.headers.get("retry-after") or delay)
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == max_attempts:
                raise LLMError(f"{provider} {model}: {e}") from e
            wait = delay
        print(f"    {provider} busy or rate-limited, retrying in {wait:.0f}s (attempt {attempt})")
        time.sleep(wait)
        delay = min(delay * 2, 90)
    raise LLMError("unreachable")


def cached_chat(run: str, item_id: str, provider: str, model: str, messages: list[dict], **kwargs) -> dict:
    """chat(), but saved to runs/<run>/<item_id>.json. Reused only if the prompt and model are unchanged."""
    prompt_hash = hashlib.sha256(json.dumps([provider, model, messages], sort_keys=True).encode()).hexdigest()[:16]
    path = RUNS / run / f"{item_id}.json"
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved.get("prompt_hash") == prompt_hash:
            return {**saved, "cached": True}

    started = time.time()
    response = chat(provider, model, messages, **kwargs)
    record = {
        "item_id": item_id,
        "provider": provider,
        "model": model,
        "prompt_hash": prompt_hash,
        "messages": messages,
        "text": response["choices"][0]["message"]["content"],
        "usage": response.get("usage"),
        "seconds": round(time.time() - started, 2),
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    return record
