"""The only place that talks to an AI provider.

Switching provider = changing CHAT_PROVIDER / EMBED_PROVIDER in .env.
The rest of the app only calls chat() and embed().
"""
import httpx

from . import config


class LLMError(Exception):
    """Raised with a message that can be shown to the user."""


def _post(url: str, json: dict, headers: dict | None = None) -> dict:
    try:
        r = httpx.post(url, json=json, headers=headers, timeout=config.REQUEST_TIMEOUT)
    except httpx.ConnectError:
        if "localhost" in url or "127.0.0.1" in url:
            raise LLMError("Can't reach Ollama. Is it running? (open the Ollama app or run `ollama serve`)")
        raise LLMError(f"Can't reach {httpx.URL(url).host}. Check your internet connection.")
    except httpx.TimeoutException:
        raise LLMError("The model took too long to answer. Try a smaller model or a shorter request.")
    if r.status_code == 404 and "localhost" in url:
        raise LLMError(f"Ollama doesn't have that model yet. Run `ollama pull <model>` (see README). Details: {r.text[:200]}")
    if r.status_code == 429:
        raise LLMError("Rate limit reached on the free tier. Wait a minute and try again.")
    if r.status_code >= 400:
        raise LLMError(f"Provider error {r.status_code}: {r.text[:300]}")
    return r.json()


# ---------- chat ----------

def chat(system: str, user: str, json_mode: bool = False) -> str:
    p = config.CHAT_PROVIDER
    if p == "ollama":
        return _ollama_chat(system, user, json_mode)
    if p == "gemini":
        return _gemini_chat(system, user, json_mode)
    if p == "groq":
        return _groq_chat(system, user, json_mode)
    raise LLMError(f"Unknown CHAT_PROVIDER '{p}' (use ollama, gemini or groq)")


def _ollama_chat(system, user, json_mode):
    body = {
        "model": config.OLLAMA_CHAT_MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "stream": False,
        "options": {"temperature": 0.2},
    }
    if json_mode:
        body["format"] = "json"
    return _post(f"{config.OLLAMA_URL}/api/chat", body)["message"]["content"]


def _gemini_chat(system, user, json_mode):
    if not config.GEMINI_API_KEY:
        raise LLMError("GEMINI_API_KEY is missing in .env")
    gen = {"temperature": 0.2}
    if json_mode:
        gen["responseMimeType"] = "application/json"
    data = _post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{config.GEMINI_CHAT_MODEL}:generateContent",
        {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": gen,
        },
        headers={"x-goog-api-key": config.GEMINI_API_KEY},
    )
    try:
        return "".join(part.get("text", "") for part in data["candidates"][0]["content"]["parts"])
    except (KeyError, IndexError):
        raise LLMError(f"Gemini returned no answer: {str(data)[:300]}")


def _groq_chat(system, user, json_mode):
    if not config.GROQ_API_KEY:
        raise LLMError("GROQ_API_KEY is missing in .env")
    body = {
        "model": config.GROQ_CHAT_MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0.2,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    data = _post(
        "https://api.groq.com/openai/v1/chat/completions",
        body,
        headers={"Authorization": f"Bearer {config.GROQ_API_KEY}"},
    )
    return data["choices"][0]["message"]["content"]


# ---------- embeddings ----------

def embed(texts: list[str]) -> list[list[float]]:
    out: list[list[float]] = []
    for i in range(0, len(texts), 32):  # small batches keep requests light
        batch = texts[i:i + 32]
        if config.EMBED_PROVIDER == "ollama":
            out += _post(f"{config.OLLAMA_URL}/api/embed",
                         {"model": config.OLLAMA_EMBED_MODEL, "input": batch})["embeddings"]
        elif config.EMBED_PROVIDER == "gemini":
            out += _gemini_embed(batch)
        else:
            raise LLMError(f"Unknown EMBED_PROVIDER '{config.EMBED_PROVIDER}' (use ollama or gemini)")
    return out


def _gemini_embed(batch):
    if not config.GEMINI_API_KEY:
        raise LLMError("GEMINI_API_KEY is missing in .env")
    model = config.GEMINI_EMBED_MODEL
    data = _post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents",
        {"requests": [{"model": f"models/{model}", "content": {"parts": [{"text": t}]}} for t in batch]},
        headers={"x-goog-api-key": config.GEMINI_API_KEY},
    )
    return [e["values"] for e in data["embeddings"]]
