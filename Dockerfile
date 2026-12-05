# Debian's Brotli package has no CVE-2026-111497 fix yet. Build the upstream
# 1.1.1 maintenance release separately, keeping compilers out of the runtime.
FROM python:3.12-slim AS brotli-build
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libc6-dev make cmake curl \
    && curl -fsSL https://codeload.github.com/google/brotli/tar.gz/refs/tags/v1.1.1 -o /tmp/brotli.tar.gz \
    && echo "1a84dfaa740994d19254bf78aa7d74a4a8040d1638f3d5f2cdecb188fd520da8  /tmp/brotli.tar.gz" | sha256sum -c - \
    && mkdir /tmp/brotli \
    && tar -xzf /tmp/brotli.tar.gz -C /tmp/brotli --strip-components=1 \
    && cmake -S /tmp/brotli -B /tmp/brotli/build \
        -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=ON \
        -DCMAKE_INSTALL_PREFIX=/opt/brotli -DCMAKE_INSTALL_LIBDIR=lib \
    && cmake --build /tmp/brotli/build --parallel 2 \
    && cmake --install /tmp/brotli/build

FROM python:3.12-slim

# NOTE: /data/materialscope is only a mountpoint default. A directory baked
# into the image is ephemeral container storage, NOT a persistent volume —
# authenticated production requires the operator to set MATERIALSCOPE_HOME to
# an externally mounted volume (see docs/authentication-deployment.md,
# "Supported production topology"). The image deliberately does NOT bake the
# env var in: docker/start.sh applies /data/materialscope only outside
# production so a production deploy cannot silently satisfy the explicit-
# configuration requirement with ephemeral image storage.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    BROWSER_PATH=/usr/bin/chromium \
    CHROME_BIN=/usr/bin/chromium

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        chromium \
        curl \
        fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip \
    && pip install -r requirements.txt

COPY --from=brotli-build /opt/brotli/lib/ /opt/axisbench-brotli/lib/
RUN echo '/opt/axisbench-brotli/lib' > /etc/ld.so.conf.d/00-axisbench-brotli.conf \
    && ldconfig \
    && python -c "import ctypes; lib = ctypes.CDLL('libbrotlidec.so.1'); assert lib.BrotliDecoderVersion() == 0x1001001"

COPY . .

RUN mkdir -p /data/materialscope \
    && chmod +x /app/docker/start.sh

EXPOSE 8050

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD curl --fail "http://127.0.0.1:${PORT:-8050}/health" || exit 1

CMD ["/app/docker/start.sh"]
