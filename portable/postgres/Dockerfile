FROM postgres:18.7-alpine3.24
# Start directly as postgres; the unused privilege-switch executable is not required.
USER root
RUN apk upgrade --no-cache && rm -f /usr/local/bin/gosu && chown postgres:postgres /var/lib/postgresql
USER postgres
