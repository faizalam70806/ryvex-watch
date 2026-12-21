-- Administrator bootstrap for the scheduler's dedicated login.
\getenv worker_password RYVEX_WORKER_PASSWORD
CREATE ROLE ryvex_worker LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS PASSWORD :'worker_password';
GRANT CONNECT ON DATABASE ryvex TO ryvex_worker;
GRANT USAGE ON SCHEMA public TO ryvex_worker;
ALTER ROLE ryvex_worker IN DATABASE ryvex SET search_path TO public, pg_temp;
