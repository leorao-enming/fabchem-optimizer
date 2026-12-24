# Release reference runtime (ADR 0001 Findings 5-6).
#
# STATUS: first built and smoke-tested by the `docker-smoke` job in
# .github/workflows/solver.yml, GitHub Actions run 47052595990 (2026-12-03): IPOPT optimal, RESULT: PASS. Not yet built on a
# developer machine (no Docker there).
#
# The base image is pinned to the digest that build resolved (python:3.11-slim-bookworm).
FROM python:3.11-slim-bookworm@sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1

# Shared libraries the IDAES IPOPT binary needs (Finding 6). The binary is built for
# Ubuntu 22.04; IDAES has no Debian 12 build (Finding 5).
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgfortran5 liblapack3 libblas3 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . /app

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.lock \
    && pip install --no-cache-dir -e . --no-deps \
    && idaes get-extensions --distro ubuntu2204

CMD ["python", "scripts/container_smoke.py"]
