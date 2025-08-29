# nomis_sandbox/Dockerfile
FROM python:3.11-slim

# non-root user
ARG UNAME=runner
ARG UID=1000
ARG GID=1000

# basic packages (minimal, but useful)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    git \
    ca-certificates \
    tini \
 && rm -rf /var/lib/apt/lists/*

# create user
RUN groupadd -g ${GID} ${UNAME} || true \
 && useradd -m -u ${UID} -g ${GID} -s /bin/bash ${UNAME} || true

# set workdir
WORKDIR /work

# install python tooling
RUN python -m pip install --no-cache-dir pip setuptools wheel \
  && python -m pip install --no-cache-dir pytest flake8

# drop privileges by default
USER ${UNAME}

# entrypoint: keep container alive for ad-hoc commands (we'll call with bash -lc)
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["bash", "-lc", "pytest -q"]
