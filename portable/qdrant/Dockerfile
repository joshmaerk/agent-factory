FROM qdrant/qdrant:v1.20.3
# Retain vendor application and SBOM; apply available OS security fixes.
USER root
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*
