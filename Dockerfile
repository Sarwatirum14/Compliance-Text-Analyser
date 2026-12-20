FROM python:3.12-slim
RUN useradd -m -u 1000 app
WORKDIR /srv
COPY pyproject.toml ./
COPY compliance ./compliance
COPY samples ./samples
RUN pip install --no-cache-dir -e .
USER app
EXPOSE 7860
CMD ["uvicorn", "compliance.server:app", "--host", "0.0.0.0", "--port", "7860"]
