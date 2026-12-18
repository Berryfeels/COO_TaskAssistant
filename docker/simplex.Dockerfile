# SimpleX Chat CLI (WebSocket API on :5225) for the optional `simplex`
# compose service. Downloads the official static release binary.
FROM debian:bookworm-slim

ARG TARGETARCH
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl tar \
    && rm -rf /var/lib/apt/lists/*

# Official release asset names: simplex-chat-linux-x86_64 / -aarch64
RUN set -eux; \
    case "$TARGETARCH" in \
      amd64) arch="x86_64" ;; \
      arm64) arch="aarch64" ;; \
      *) echo "unsupported arch: $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    curl -fsSL "https://github.com/simplex-chat/simplex-chat/releases/latest/download/simplex-chat-linux-${arch}.tar.gz" \
      | tar -xz -C /usr/local/bin; \
    chmod +x /usr/local/bin/simplex-chat; \
    simplex-chat --version

EXPOSE 5225
CMD ["simplex-chat"]
