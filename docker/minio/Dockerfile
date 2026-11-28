FROM golang:1.24-alpine AS build

ARG MINIO_VERSION=RELEASE.2025-04-22T22-12-26Z

RUN mkdir -p /out \
    && CGO_ENABLED=0 GOBIN=/out go install "github.com/minio/minio@${MINIO_VERSION}"

FROM alpine:3.21

RUN apk add --no-cache ca-certificates curl \
    && addgroup -g 1000 minio \
    && adduser -D -u 1000 -G minio minio \
    && mkdir -p /data \
    && chown minio:minio /data

COPY --from=build /out/minio /usr/local/bin/minio

USER minio
EXPOSE 9000 9001
ENTRYPOINT ["minio"]
CMD ["server", "/data", "--console-address", ":9001"]
