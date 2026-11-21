# Release reference runtime (ADR 0001 Findings 5-6).
#
# STATUS: NOT YET BUILT. Docker is not installed on the machine this was written on; the
# first build is the CI job `docker-smoke` in .github/workflows/solver.yml (manual). Until
# that job has passed, nothing here is verified. ADR 0001's Debian 12 run used the same base,
# apt packages and extension distro, but by hand rather than through this file.
#
# TODO: pin the base image by digest (python:3.11-slim-bookworm@sha256:...) once a first
#       build has been done and the digest recorded. The tag is pinned for now.
# TODO: there is no lock file, so `pip install -e .` resolves floating ranges from
#       pyproject.toml. Generate a lock (pip-compile / uv) and install from it.
FROM python:3.11-slim-bookworm

# Shared libraries the IDAES IPOPT binary needs (Finding 6). The binary is built for
# Ubuntu 22.04; IDAES has no Debian 12 build (Finding 5).
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgfortran5 liblapack3 libblas3 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . /app

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -e . \
    && idaes get-extensions --distro ubuntu2204

CMD ["python", "scripts/container_smoke.py"]
