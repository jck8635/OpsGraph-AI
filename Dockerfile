FROM python:3.12-slim AS runtime-dependencies
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements-runtime.txt .
RUN pip install --no-cache-dir -r requirements-runtime.txt

FROM runtime-dependencies AS training
RUN pip install --no-cache-dir 'torch>=2.7,<3' --index-url https://download.pytorch.org/whl/cpu
COPY backend/ backend/
COPY experiments/ experiments/
RUN python -m experiments.dataset && python -m experiments.train && \
    python -c "import joblib; a=joblib.load('models/selected.joblib'); assert a['name']=='LOF' and not a['neural'], 'Revisit production runtime when the selected model changes'"

FROM runtime-dependencies AS production
RUN groupadd -g 10001 opsgraph && useradd -u 10001 -g 10001 -M opsgraph && install -d -m 0700 -o opsgraph -g opsgraph /state
COPY backend/ backend/
COPY experiments/dataset.py experiments/
COPY deploy/smoke.py deploy/
COPY docs/experiment-results/*.json docs/experiment-results/
COPY --from=training /app/data/metrics.csv data/
COPY --from=training /app/models/selected.joblib models/
ENV OPSGRAPH_HISTORY_PATH=/state/incidents.sqlite
USER 10001:10001
EXPOSE 8000
CMD ["sh", "-c", "exec python -m uvicorn backend.main:app --host 0.0.0.0 --port \"${PORT:-8000}\" --workers 1 --no-proxy-headers"]
