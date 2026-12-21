"""PostgreSQL provisioning and connection checks for the dedicated pilot."""

from pathlib import Path

from sqlalchemy import text

PROTECTED = (
    "workspaces",
    "members",
    "missions",
    "revisions",
    "requirements",
    "events",
    "changes",
    "notices",
    "publications",
    "follows",
    "feedback",
    "corrections",
    "credentials",
    "identities",
    "login_flows",
    "erasures",
    "request_windows",
)


def provision(store):
    if store.sqlite:
        raise ValueError("Web policies require the dedicated PostgreSQL pilot database")
    with store.engine.begin() as conn:
        owner = conn.scalar(text("SELECT current_user"))
        if owner != "ryvex_app":
            raise RuntimeError("Apply web policies as ryvex_app after migrations.")
        if not conn.scalar(text("SELECT EXISTS(SELECT FROM pg_roles WHERE rolname='ryvex_web')")):
            raise RuntimeError("Create the separate ryvex_web login using the pilot bootstrap SQL.")
        if not conn.scalar(text("SELECT EXISTS(SELECT FROM pg_roles WHERE rolname='ryvex_worker')")):
            raise RuntimeError("Create the separate worker login using init-worker.sql.")
        for filename in ("web_access.sql", "worker_access.sql"):
            conn.exec_driver_sql(Path(__file__).with_name(filename).read_text(encoding="utf-8"))


def verify_web(store):
    if not store.restricted:
        raise RuntimeError("Restricted store required")
    with store.engine.connect() as conn:
        permitted = conn.scalar(
            text("""
            SELECT current_user='ryvex_web' AND current_schema()='public'
             AND NOT pg_has_role(current_user,'ryvex_app','MEMBER')
             AND NOT pg_has_role(current_user,'ryvex_worker','MEMBER')
             AND NOT has_function_privilege(current_user,'public.ryvex_purge_next()','EXECUTE')
             AND NOT has_schema_privilege(current_user,'public','CREATE')
             AND NOT has_any_column_privilege(current_user,'public.corrections','SELECT,INSERT,UPDATE')
             AND NOT has_table_privilege(current_user,'public.corrections','DELETE')
             AND NOT has_table_privilege(current_user,'public.credentials','SELECT')
             AND NOT has_table_privilege(current_user,'public.registry','UPDATE')
             AND NOT has_table_privilege(current_user,'public.erasures','SELECT')
             AND NOT has_table_privilege(current_user,'public.identities','SELECT')
             AND NOT has_table_privilege(current_user,'public.login_flows','SELECT')
             AND has_function_privilege(current_user,'public.ryvex_sessions()','EXECUTE')
             AND has_function_privilege(current_user,'public.ryvex_beta_login(text,text,text)','EXECUTE')
             AND has_function_privilege(current_user,'public.ryvex_request_erasure(text)','EXECUTE')
             AND has_function_privilege(current_user,'public.ryvex_actor()','EXECUTE')
             AND has_function_privilege(current_user,'public.ryvex_retry_after(text)','EXECUTE')
             AND (SELECT bool_and(row_security_active(('public.'||name)::regclass))
                  FROM unnest(CAST(:names AS text[])) AS x(name))
        """),
            {"names": list(PROTECTED)},
        )
        if not permitted:
            raise RuntimeError(
                "Refusing to serve with missing PostgreSQL policies or an elevated web login."
            )


def verify_worker(store):
    if not store.scheduler:
        raise RuntimeError("Expected a dedicated scheduler connection")
    with store.engine.connect() as conn:
        ok = conn.scalar(
            text("""
            SELECT current_user='ryvex_worker' AND current_schema()='public'
              AND NOT pg_has_role(current_user,'ryvex_app','MEMBER')
              AND NOT pg_has_role(current_user,'ryvex_web','MEMBER')
              AND NOT has_schema_privilege(current_user,'public','CREATE')
             AND NOT has_any_column_privilege(current_user,'public.corrections','SELECT,INSERT,UPDATE')
             AND NOT has_table_privilege(current_user,'public.corrections','DELETE')
              AND NOT has_any_column_privilege(current_user,'public.credentials','SELECT')
              AND NOT has_any_column_privilege(current_user,'public.identities','SELECT')
              AND NOT has_any_column_privilege(current_user,'public.members','SELECT')
              AND NOT has_any_column_privilege(current_user,'public.login_flows','SELECT')
              AND NOT has_any_column_privilege(current_user,'public.missions','UPDATE')
              AND NOT has_column_privilege(current_user,'public.registry','stopped','UPDATE')
              AND NOT has_function_privilege(current_user,'public.ryvex_exchange(text,text)','EXECUTE')
              AND has_column_privilege(current_user,'public.registry','heartbeat','UPDATE')
              AND has_function_privilege(current_user,'public.ryvex_purge_next()','EXECUTE')
              AND row_security_active('public.missions')
        """)
        )
        if not ok:
            raise RuntimeError("Refusing to start with an elevated or incomplete worker role")
