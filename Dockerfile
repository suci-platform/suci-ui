# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
# The Sūci console as a container: docker build -t suci-ui .
# Settings come as in any install: SUCI_* variables, or the server's settings files mounted and named with --settings.
FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/* && pip install --no-cache-dir uv
WORKDIR /opt/suci-ui
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project
COPY app app
COPY config config
COPY sutras sutras
COPY run_suci_web.py ./
RUN useradd --system --uid 19480 suci && chown -R suci /opt/suci-ui
USER suci
ENV SUCI_CONSOLE_HOST=0.0.0.0 PYTHONUNBUFFERED=1
EXPOSE 19480
ENTRYPOINT ["/opt/suci-ui/.venv/bin/python", "run_suci_web.py"]
