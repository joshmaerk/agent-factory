#!/bin/sh
set -eu
# Initial cluster only. Application role is not the administrator.
psql --set=ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres --set=factory_password="$FACTORY_POSTGRES_PASSWORD" <<'SQL'
CREATE ROLE factory LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD :'factory_password';
CREATE DATABASE factory OWNER factory;
REVOKE ALL ON DATABASE factory FROM PUBLIC;
SQL
