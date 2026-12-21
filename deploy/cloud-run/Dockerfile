# Use build.sh to create an allowlisted, offline build context.
FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/home/job OPENBLAS_NUM_THREADS=1
RUN apt-get update && apt-get install -y --no-install-recommends git openssh-client ca-certificates && rm -rf /var/lib/apt/lists/*
COPY packages/ /usr/local/lib/python3.12/site-packages/
COPY codex /usr/local/bin/codex
WORKDIR /app
COPY --chown=10001:10001 embeddings/ .cache/embeddings/bge-small-zh-v1.5/
COPY editions.json data/bbs/2027/editions.json
COPY books/ data/books/
COPY rm_hotfix/ rm_hotfix/
COPY schemas/ schemas/
COPY instructions.md .
RUN useradd --create-home --uid 10001 --user-group job
USER 10001:10001
RUN codex --version && python -c 'from rm_hotfix import review; from google.cloud import storage, secretmanager; review.agent.RankedLibrary(review.load_books()[0], [], hybrid=True)'
ENTRYPOINT ["python","-m","rm_hotfix.daily"]
