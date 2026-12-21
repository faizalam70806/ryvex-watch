-- First boot of a new PostgreSQL 16 volume only. psql quotes the role password.
\getenv ryvex_password RYVEX_DB_PASSWORD
CREATE ROLE ryvex_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'ryvex_password';
REVOKE ALL ON DATABASE ryvex FROM PUBLIC;
GRANT CONNECT ON DATABASE ryvex TO ryvex_app;
GRANT USAGE, CREATE ON SCHEMA public TO ryvex_app;
