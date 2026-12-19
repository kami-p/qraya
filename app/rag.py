"""The study features: ask, summarize, quiz. Each one = find the right course text, then prompt the model."""
import json
import random
import re

from . import config, llm, store

RULES = (
    "You are Qraya, a study assistant for a university student. "
    "Answer in the same language as the student's request (French, English or Arabic). "
    "Use ONLY the course excerpts given to you. If they don't contain the answer, say so plainly."
)


def _check_embeddings(course: dict) -> None:
    if course["embed_model"] != config.embed_model():
        raise llm.LLMError(
            f"This course was indexed with {course['embed_model']} but the app now uses {config.embed_model()}. "
            "Switch EMBED_PROVIDER back, or delete and re-upload the course."
        )


def _excerpts(chunks: list[dict]) -> str:
    return "\n\n".join(f"[page {c['page']}]\n{c['text']}" for c in chunks)


# ---------- ask ----------

def ask(course: dict, question: str) -> dict:
    _check_embeddings(course)
    qvec = llm.embed([question])[0]
    hits = store.search(course["id"], qvec, config.TOP_K)
    if not hits:
        return {"answer": "This course has no readable text (is it a scanned PDF?).", "sources": []}
    prompt = (
        f"Course excerpts:\n\n{_excerpts(hits)}\n\n---\n"
        f"Question: {question}\n\n"
        "Answer clearly and concisely. After each fact, cite its page like (p. 3)."
    )
    answer = llm.chat(RULES, prompt)
    sources = sorted({h["page"] for h in hits})
    return {
        "answer": answer.strip(),
        "sources": [{"page": p, "snippet": next(h["text"][:220] for h in hits if h["page"] == p)} for p in sources],
    }


# ---------- summary ----------

def _blocks(chunks: list[dict]) -> list[list[dict]]:
    """Group consecutive chunks into blocks small enough for one model call."""
    blocks, cur, size = [], [], 0
    for c in chunks:
        if cur and size + len(c["text"]) > config.BLOCK_CHARS:
            blocks.append(cur)
            cur, size = [], 0
        cur.append(c)
        size += len(c["text"])
    if cur:
        blocks.append(cur)
    return blocks


def summarize(course: dict) -> dict:
    chunks = store.all_chunks(course["id"])
    if not chunks:
        return {"summary": "This course has no readable text (is it a scanned PDF?)."}
    blocks = _blocks(chunks)
    style = ("Write in the language of the course. Use short headings and bullet points. "
             "Keep definitions, formulas and methods. Mention page numbers like (p. 4).")
    if len(blocks) == 1:
        text = llm.chat(RULES, f"Course excerpts:\n\n{_excerpts(blocks[0])}\n\n---\nSummarize this course. {style}")
        return {"summary": text.strip()}
    # Long course: summarize each part, then merge the partial summaries (map-reduce).
    parts = [
        llm.chat(RULES, f"Course excerpts (part {i}/{len(blocks)}):\n\n{_excerpts(b)}\n\n---\n"
                        f"Summarize this part. {style}")
        for i, b in enumerate(blocks, start=1)
    ]
    merged = "\n\n".join(f"Part {i}:\n{p}" for i, p in enumerate(parts, start=1))
    text = llm.chat(RULES, f"Partial summaries of one course:\n\n{merged}\n\n---\n"
                           f"Merge them into one well-organized summary without repeating yourself. {style}")
    return {"summary": text.strip()}


# ---------- quiz ----------

def quiz(course: dict, count: int = 5, topic: str = "") -> dict:
    count = max(1, min(count, 10))
    if topic:
        _check_embeddings(course)
        picked = store.search(course["id"], llm.embed([topic])[0], max(4, count))
    else:
        chunks = store.all_chunks(course["id"])
        picked = sorted(random.sample(chunks, min(len(chunks), max(4, count))), key=lambda c: c["id"])
    if not picked:
        return {"questions": []}
    budget, ctx = config.BLOCK_CHARS, []
    for c in picked:
        if sum(len(x["text"]) for x in ctx) + len(c["text"]) > budget:
            break
        ctx.append(c)
    prompt = (
        f"Course excerpts:\n\n{_excerpts(ctx)}\n\n---\n"
        f"Write {count} multiple-choice questions that test understanding of these excerpts"
        f"{' about: ' + topic if topic else ''}. Use the language of the course.\n"
        'Reply with JSON only, in this exact shape:\n'
        '{"questions": [{"question": "...", "choices": ["...", "...", "...", "..."], '
        '"answer": 0, "explanation": "...", "page": 1}]}\n'
        '"answer" is the index (0-3) of the correct choice. "page" is the page the answer comes from.'
    )
    raw = llm.chat(RULES, prompt, json_mode=True)
    return {"questions": _parse_questions(raw, {c["page"] for c in ctx})}


def _parse_questions(raw: str, pages: set[int]) -> list[dict]:
    """Small models sometimes wrap JSON in text or code fences: dig it out and keep only valid questions."""
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        raise llm.LLMError("The model didn't return a quiz. Try again (or use a bigger model).")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        raise llm.LLMError("The model returned a broken quiz. Try again (or use a bigger model).")
    items = data.get("questions", data if isinstance(data, list) else [])
    good = []
    for q in items:
        try:
            choices = [str(c) for c in q["choices"]][:4]
            answer = int(q["answer"])
            if len(choices) < 2 or not 0 <= answer < len(choices):
                continue
            page = int(q.get("page") or 0)
            good.append({
                "question": str(q["question"]),
                "choices": choices,
                "answer": answer,
                "explanation": str(q.get("explanation", "")),
                "page": page if page in pages else None,
            })
        except (KeyError, TypeError, ValueError):
            continue
    if not good:
        raise llm.LLMError("The model's quiz had no usable questions. Try again (or use a bigger model).")
    return good
