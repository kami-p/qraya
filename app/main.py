"""Web server: a small JSON API plus the static front end in web/.

Run:  uvicorn app.main:app --reload   then open http://localhost:8000
"""
import re
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config, llm, pdf, rag, store

app = FastAPI(title="Qraya", version="0.1.0")
store.init()


@app.exception_handler(llm.LLMError)
def _llm_error(_, exc: llm.LLMError):
    return JSONResponse(status_code=502, content={"detail": str(exc)})


def _course_or_404(cid: int) -> dict:
    course = store.get_course(cid)
    if not course:
        raise HTTPException(404, "Course not found")
    return course


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)


class QuizIn(BaseModel):
    count: int = Field(5, ge=1, le=10)
    topic: str = Field("", max_length=200)


@app.get("/api/health")
def health():
    return {
        "chat": f"{config.CHAT_PROVIDER}:{config.chat_model()}",
        "embeddings": config.embed_model(),
    }


@app.get("/api/courses")
def courses():
    return store.list_courses()


@app.post("/api/courses")
def upload(file: UploadFile):
    # Plain `def` (not async): FastAPI runs it in a worker thread, so slow model calls don't block the server.
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(400, "Please upload a PDF file")
    data = file.file.read(config.MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"PDF is larger than {config.MAX_UPLOAD_MB} MB")
    if not data.startswith(b"%PDF"):
        raise HTTPException(400, "That file isn't a valid PDF")

    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w.\-]+", "_", Path(file.filename).name)[:80]
    path = config.UPLOAD_DIR / f"{uuid.uuid4().hex[:8]}_{safe}"
    path.write_bytes(data)

    try:
        pages = pdf.read_pages(path)
    except Exception:
        path.unlink(missing_ok=True)
        raise HTTPException(400, "Couldn't read this PDF (is it password-protected?)")
    chunks = pdf.chunk_pages(pages)
    if not chunks:
        path.unlink(missing_ok=True)
        raise HTTPException(422, "No text found in this PDF. Scanned PDFs need OCR first (planned for later).")
    try:
        vectors = llm.embed([c["text"] for c in chunks])
    except llm.LLMError:
        path.unlink(missing_ok=True)
        raise
    name = Path(file.filename).stem.replace("_", " ").strip() or "Course"
    cid = store.add_course(name, path.name, len(pages), chunks, vectors)
    return {"id": cid, "name": name, "pages": len(pages), "chunks": len(chunks)}


@app.delete("/api/courses/{cid}")
def delete(cid: int):
    course = _course_or_404(cid)
    store.delete_course(cid)
    (config.UPLOAD_DIR / course["filename"]).unlink(missing_ok=True)
    return {"ok": True}


@app.post("/api/courses/{cid}/ask")
def ask(cid: int, body: AskIn):
    return rag.ask(_course_or_404(cid), body.question.strip())


@app.post("/api/courses/{cid}/summary")
def summary(cid: int):
    return rag.summarize(_course_or_404(cid))


@app.post("/api/courses/{cid}/quiz")
def quiz(cid: int, body: QuizIn):
    return rag.quiz(_course_or_404(cid), body.count, body.topic.strip())


# The front end (must be mounted last so /api routes win)
app.mount("/", StaticFiles(directory=config.ROOT / "web", html=True), name="web")
