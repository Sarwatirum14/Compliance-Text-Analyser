# Compliance Text Analyser

Reads a contract or policy and marks its dates, names, amounts and risky clauses. It works as a web app and as a command line tool.

![The analyser with a marked-up contract](media/screenshot.png)

## How it works

1. Text is read from a PDF, TXT or MD file.
2. One of two engines extracts the findings:
   - **LLM function calling**: the model must call `record_findings`, whose schema is generated from Pydantic models. Works with OpenAI or any OpenAI-compatible server.
   - **Rules**: patterns that run offline at no cost. Used when no model is configured.
3. Every quote is searched for in the original text. A quote that is not there is dropped, so an invented clause never reaches the report.

Dates such as `03/04/2026` are reported as unclear, because the day and month could be either way round.

## Run it

```bash
pip install -e ".[dev]"
uvicorn compliance.server:app --reload     # http://localhost:8000
compliance-scan samples -o reports         # one JSON report per document
compliance-scan contract.pdf --fail-on high   # exit code 2 if a serious risk is found
pytest
```

To use a model, set `OPENAI_API_KEY` and, if you like, `LLM_MODEL` (default `gpt-4o-mini`). For Ollama, set `OPENAI_BASE_URL=http://localhost:11434/v1` and `LLM_MODEL`.

With Docker: `docker build -t compliance . && docker run -p 7860:7860 compliance`

## Limits

- The rules know 13 kinds of risky wording in English. They miss anything phrased differently.
- The tests check the LLM path with a simulated model. Accuracy with a live model has not been measured.
- Scanned PDFs need OCR first.
- The risk score is a simple weighted count and the output is not legal advice.

The sample documents are fictional.
