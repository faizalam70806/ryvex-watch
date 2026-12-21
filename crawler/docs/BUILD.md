# Ryvex Watch · Engineering checkpoints

Working from the founder plan in ../PLANS.md and the Kestrel source review. Keep the existing Three.js scene, standalone demo and local-only default.

1. Check a fixed public catalog through the PyPI Index API, persist versioned metadata, evaluate explicit runtime targets and bounded version ranges. Retain source timestamps. A missing field or network failure must not become a false answer.
2. Move checks to a durable shared queue with conditional requests, bounded backoff and claim fencing. A local worker runs independently of browser paint and request lifetime.
3. Persist private, versioned missions, observations and evidence. Confirm real transitions before creating local inbox entries. Test using a clearly isolated release replay.
4. Expose the same evaluation logic through FastAPI, server-rendered mission pages, the existing spider and a read-only activity stream. Provide a first-run path and keyboard access without requiring WebGL.
5. Exercise startup, restarts, restore, local isolation and overlapping lists. Keep a portable source archive with an explicit list of files.
6. Prepare the next stage of identity and community capabilities behind a separate deployment boundary. Do not publish, register accounts, send messages or spend money.

7. Split the optional PostgreSQL member web login from the privileged scheduler. Check cross-workspace reads, mutations, revocation, ranking and pooled connection reuse with `python verify_postgres.py`.

The default pilot runs with SQLite. Use SQLAlchemy and Alembic for migration parity with PostgreSQL. All local data stays outside distributable archives. Any later deployment needs verified access controls, recovery and approval to go public.
