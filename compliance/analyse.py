"""Runs an engine, then verifies every finding against the source text before reporting it."""
import io
import re

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from . import llm, rules
from .schema import Findings

WEIGHT = {"high": 30, "medium": 12, "low": 4}
MAX_CHARS = 60_000


class DocumentError(ValueError):
    """The document cannot be read."""


def read_document(name: str, data: bytes) -> str:
    if name.lower().endswith(".pdf"):
        try:
            text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
        except (PyPdfError, ValueError, KeyError) as exc:
            raise DocumentError("This PDF could not be read. It may be damaged or password protected.") from exc
        if not text.strip():
            raise DocumentError("No text found. This looks like a scanned PDF, which needs OCR first.")
    elif name.lower().endswith((".txt", ".md")):
        text = data.decode("utf-8", errors="replace")
    else:
        raise DocumentError("Please use a PDF, TXT or MD file.")
    return text


def locate(text: str, quote: str) -> tuple[int, int] | None:
    """Find a quote, allowing only for different whitespace and letter case."""
    words = quote.split()
    if not words:
        return None
    m = re.search(r"\s+".join(map(re.escape, words)), text, re.I)
    return m.span() if m else None


def analyse(text: str, engine: str = "auto", client=None) -> dict:
    text = text.replace("\r\n", "\n").strip()
    if not text:
        raise DocumentError("There is no text to analyse.")
    if len(text) > MAX_CHARS:
        raise DocumentError(f"Please keep documents under {MAX_CHARS:,} characters.")
    use_llm = engine == "llm" or (engine == "auto" and llm.available())
    if use_llm and client is None and not llm.available():
        raise DocumentError("The LLM engine is not configured on this server.")
    found: Findings = llm.extract(text, client) if use_llm else rules.extract(text)

    report, rejected, used = {"dates": [], "entities": [], "risks": []}, 0, set()
    for key in report:
        for item in getattr(found, key):
            span = locate(text, item.quote)
            if key == "risks" and span and not use_llm:      # rules can match one phrase several times
                while span and (key, span, item.category) in used:
                    nxt = locate(text[span[1]:], item.quote)
                    span = (nxt[0] + span[1], nxt[1] + span[1]) if nxt else None
            if span is None:
                rejected += 1                                # invented quote: never shown as a finding
                continue
            mark = (key, span, getattr(item, "category", ""))
            if mark in used:
                continue
            used.add(mark)
            report[key].append({**item.model_dump(), "start": span[0], "end": span[1]})
        report[key].sort(key=lambda x: x["start"])
    score = min(100, sum(WEIGHT[r["severity"]] for r in report["risks"]))
    return {**report, "risk_score": score, "rejected_quotes": rejected, "characters": len(text), "text": text,
            "engine": f"llm:{llm.model_name()}" if use_llm else "rules"}
