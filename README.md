# Qraya · قراية

**Turn your course PDFs into a tutor.** Upload a course, then ask it questions, get a summary, or quiz yourself. Every answer cites the page it comes from.

Runs **100% free**: locally with [Ollama](https://ollama.com), or online with the free tiers of Gemini or Groq.

> Status: v0.1, first ESIAI Oujda project (ACT 2 of my [portfolio RPG](https://github.com/kami-p/reda-portfolio-rpg)).

## Features

- **Ask**: questions in French, English or Arabic, answered only from your course, with page citations.
- **Summary**: structured summary of the whole course (long courses are summarized part by part, then merged).
- **Quiz**: multiple-choice questions, on the whole course or a topic you choose, with explanations and the page to revise.

## How it works (RAG)

```
PDF ──► text per page ──► chunks (~180 words, tagged with page) ──► embeddings ──► SQLite
                                                                                    │
question ──► embedding ──► cosine similarity ──► top 5 chunks ──► LLM prompt ──► answer + (p. N)
```

1. **Indexing**: `pypdf` extracts each page; text is cut into overlapping chunks that never cross a page, so every chunk has one page to cite.
2. **Embeddings**: each chunk becomes a vector (`nomic-embed-text` locally). Vectors are stored in SQLite.
3. **Retrieval**: the question is embedded too; NumPy finds the closest chunks by cosine similarity.
4. **Generation**: only those chunks are given to the model, with the rule "answer from these excerpts only, cite pages".

## Setup (Windows, macOS, Linux)

**1. Install** [Python 3.11+](https://www.python.org/downloads/) and [Ollama](https://ollama.com/download).

**2. Download the two models** (once, ~2.3 GB total):

```bash
ollama pull llama3.2:3b
```

```bash
ollama pull nomic-embed-text
```

**3. Install the project:**

```bash
git clone https://github.com/kami-p/qraya.git
```

```bash
cd qraya
```

```bash
python -m venv .venv
```

Activate it: `.venv\Scripts\activate` on Windows, `source .venv/bin/activate` on macOS/Linux. Then:

```bash
pip install -r requirements.txt
```

Copy `.env.example` to `.env` (the defaults use Ollama, nothing to change).

**4. Run:**

```bash
uvicorn app.main:app --reload
```

Open **http://localhost:8000** and drop a course PDF.

## Choosing a model

| Setup | Chat model | Notes |
|---|---|---|
| Any laptop (8 GB RAM) | `llama3.2:3b` | Default. A few seconds per answer on CPU. |
| 16 GB RAM | `qwen2.5:7b` | Better French and better quizzes. `ollama pull qwen2.5:7b`, then set `OLLAMA_CHAT_MODEL`. |
| Online demo | Gemini or Groq | Free tier with rate limits. Set `CHAT_PROVIDER` and the API key in `.env`. |

Model names and free-tier limits change over time: check the provider's page if a default name stops working.

**Switching the embedding provider** (`EMBED_PROVIDER`) means re-uploading courses: vectors from different models aren't comparable. The app detects it and tells you.

## Project structure

```
app/
  config.py   settings from .env
  llm.py      the only file that talks to Ollama / Gemini / Groq
  pdf.py      PDF text extraction + chunking
  store.py    SQLite + NumPy vector store
  rag.py      ask / summarize / quiz logic and prompts
  main.py     FastAPI routes, serves web/
web/          front end (HTML, CSS, vanilla JS)
data/         your database and uploaded PDFs (git-ignored)
```

## API

| Method | Route | Body |
|---|---|---|
| GET | `/api/health` | – |
| GET | `/api/courses` | – |
| POST | `/api/courses` | form-data `file` (PDF) |
| DELETE | `/api/courses/{id}` | – |
| POST | `/api/courses/{id}/ask` | `{"question": "..."}` |
| POST | `/api/courses/{id}/summary` | – |
| POST | `/api/courses/{id}/quiz` | `{"count": 5, "topic": ""}` |

Interactive docs: http://localhost:8000/docs

## Roadmap

- [x] Upload, index, ask with page citations
- [x] Summary and quiz
- [ ] Save quiz scores, bring back the questions you got wrong (spaced repetition)
- [ ] Flashcards
- [ ] OCR for scanned PDFs and photos of handwritten notes
- [ ] Streaming answers
- [ ] Accounts and shared courses for a class
- [ ] Online demo

## Author

**Mohamed Reda Laaouj** · Computer Science & AI engineering student, ESIAI Oujda · [LinkedIn](https://www.linkedin.com/in/reda0108) · [GitHub](https://github.com/kami-p)
