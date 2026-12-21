FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv/watch
COPY requirements.txt requirements-pg.txt deploy/linux-amd64-py312.lock ./
ARG RYVEX_OFFLINE=0
RUN --mount=type=bind,source=deploy/wheels,target=/wheels \
    case "$RYVEX_OFFLINE" in \
      0) set -- -r requirements-pg.txt ;; \
      1) set -- --require-hashes --no-index --find-links=/wheels -r linux-amd64-py312.lock ;; \
      *) echo 'RYVEX_OFFLINE must be 0 or 1' >&2; exit 2 ;; \
    esac && \
    python -m pip install --no-cache-dir --only-binary=:all: "$@" && \
    python -m pip check
COPY app/ app/
COPY migrations/ migrations/
COPY vendor/ vendor/
COPY Kestrel.html ./
USER 10001:10001
CMD ["python", "-m", "app.jobs.worker"]
