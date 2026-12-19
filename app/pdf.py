"""Read a PDF and cut it into small overlapping chunks, each tagged with its page number."""
import re
from pathlib import Path

from pypdf import PdfReader

from . import config


def read_pages(path: Path) -> list[str]:
    reader = PdfReader(str(path))
    return [_clean(page.extract_text() or "") for page in reader.pages]


def _clean(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"-\n(\w)", r"\1", text)  # re-join words split across lines
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_pages(pages: list[str]) -> list[dict]:
    """Chunks never cross a page boundary, so every chunk has exactly one page to cite."""
    size, overlap = config.CHUNK_WORDS, config.CHUNK_OVERLAP
    step = max(1, size - overlap)
    chunks = []
    for page_no, text in enumerate(pages, start=1):
        words = text.split()
        if len(words) < 8:  # skip near-empty pages (covers, blank pages)
            continue
        for start in range(0, len(words), step):
            piece = words[start:start + size]
            chunks.append({"page": page_no, "text": " ".join(piece)})
            if start + size >= len(words):
                break
    return chunks
