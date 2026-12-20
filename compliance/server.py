"""Web API and interface."""
import logging
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles
from openai import OpenAIError
from pydantic import BaseModel

from . import llm
from .analyse import DocumentError, analyse, read_document

HERE = Path(__file__).resolve().parent
SAMPLES = HERE.parent / "samples"
MAX_BYTES = 5 * 1024 * 1024
app = FastAPI(title="Compliance Text Analyser", version="1.0.0")


class TextIn(BaseModel):
    text: str
    engine: str = "auto"


def run(text, engine):
    if engine not in ("auto", "llm", "rules"):
        raise HTTPException(400, "Unknown engine")
    try:
        return analyse(text, engine)
    except DocumentError as exc:
        raise HTTPException(400, str(exc)) from exc
    except OpenAIError as exc:
        logging.exception("LLM call failed")
        raise HTTPException(502, "The language model did not answer. Try the rules engine.") from exc


@app.get("/api/info")
def info():
    return {"llm": llm.available(), "model": llm.model_name() if llm.available() else None,
            "samples": sorted(p.name for p in SAMPLES.glob("*.txt"))}


@app.get("/api/samples/{name}")
def sample(name: str):
    path = next((p for p in SAMPLES.glob("*.txt") if p.name == name), None)
    if not path:
        raise HTTPException(404, "No such sample")
    return {"text": path.read_text(encoding="utf-8")}


@app.post("/api/analyse")
def analyse_text(body: TextIn):
    return run(body.text, body.engine)


@app.post("/api/analyse-file")
def analyse_file(file: UploadFile = File(...), engine: str = "auto"):
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Files must be under 5 MB")
    try:
        text = read_document(file.filename or "", data)
    except DocumentError as exc:
        raise HTTPException(400, str(exc)) from exc
    return run(text, engine)


app.mount("/", StaticFiles(directory=HERE / "static", html=True), name="ui")
