# Preserve Qdrant engine, configuration and Cargo SBOM. The Factory uses REST only.
FROM qdrant/qdrant:v1.20.3 AS vendor
USER root
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /runtime/qdrant/storage /runtime/qdrant/snapshots /runtime/qdrant/static /runtime/var/lib/dpkg/status.d \
    && cp -a /qdrant/qdrant /qdrant/qdrant.spdx.json /qdrant/config /runtime/qdrant/ \
    && for package in libunwind8 liblzma5; do \
         dpkg-query -s "$package" > "/runtime/var/lib/dpkg/status.d/$package"; \
         dpkg -L "$package" | while IFS= read -r file; do \
           case "$file" in /usr/lib/*) if [ -f "$file" ] || [ -L "$file" ]; then cp -a --parents "$file" /runtime; fi;; esac; \
         done; \
       done
# A real reduced runtime, not a scanner exclusion. No vendor dashboard, package
# manager, shell or unrelated utilities are shipped. Preserve package metadata
# for copied libraries so the security scanner can still inspect them.
FROM gcr.io/distroless/cc-debian13:latest
COPY --from=vendor /runtime/ /
WORKDIR /qdrant
# Preserve existing root-owned Docker volume compatibility; no capabilities in Compose.
USER 0:0
ENV RUN_MODE=production TZ=Etc/UTC QDRANT__TELEMETRY_DISABLED=true
RUN ["/qdrant/qdrant","--version"]
EXPOSE 6333 6334
ENTRYPOINT ["/qdrant/qdrant"]
