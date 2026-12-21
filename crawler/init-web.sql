-- Run as the PostgreSQL administrator on a dedicated pilot database.
-- Supply a unique password through the psql client's environment.
\getenv web_password RYVEX_WEB_PASSWORD
CREATE ROLE ryvex_web LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS PASSWORD :'web_password';
GRANT CONNECT ON DATABASE ryvex TO ryvex_web;
GRANT USAGE ON SCHEMA public TO ryvex_web;
ALTER ROLE ryvex_web IN DATABASE ryvex SET search_path TO public, pg_temp;
