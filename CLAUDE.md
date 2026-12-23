# Working on Ryvex Watch

Start with [AI_HANDOFF.md](AI_HANDOFF.md). Follow [AGENTS.md](AGENTS.md), [DEVELOPMENT_HANDOFF.md](DEVELOPMENT_HANDOFF.md) and [CHANGELOG.md](CHANGELOG.md). Check `git status -sb`, `git log -3 --oneline` and the remote. Preserve unrelated changes. No history rewriting.

Ryvex is a community monitoring network. Its first crawler **Kestrel** answers when a Windows Python upgrade is worth retrying. Keep private missions, reviewed copies and evidence-backed alerts central. Preserve the existing Three.js experience and accessible HTML paths. The free [public edition](crawler/docs/PUBLIC_EDITION.md) is live on GitHub Pages. See [current work](docs/NEXT_TASKS.md).

One Python application, FastAPI/Jinja and vanilla JS, SQLAlchemy/Alembic, SQLite desktop or PostgreSQL 16 multi-user, separate scheduler in Compose. Use Python 3.12 for parity. See [versions and boundaries](docs/ARCHITECTURE.md). Use existing pins, Ruff (104 columns), small domain functions and explicit transaction scopes. Add behavioral tests with synthetic inputs. Keep migrations additive and review role grants, erasure, export and restore together.

From the repository root, on a fresh Linux checkout only create the environment if absent.

```sh
cd crawler
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q tests/test_corrections.py tests/test_web.py
ruff check app edition tests *.py
ruff format --check app edition tests *.py
python verify_release.py
```

- Offline preview: `python -m app.community_replay /tmp/ryvex-example.html` with a new filename. Rebuild legacy demo with `python build.py` only after changes to its sources. Package with `python bundle.py /tmp/ryvex-new.zip`.
- Public edition: edit it here in `crawler/edition/`, never in the public repository. Follow its [publishing steps](crawler/docs/PUBLIC_EDITION.md). Keep workspace code, records and email addresses out of the export. Both repositories are public, so never commit secrets, personal data or local paths.
- Desktop launch: `python -m app` starts real polling and may migrate the selected store. Use only for intended operator use. Never run against existing records for tests. Use the [staging guide](crawler/docs/STAGING.md) and disposable stores.
- Keep fetching deterministic, catalog-only, bounded and policy compliant. No arbitrary URL fetching, external AI calls or invented activity. Label simulations. Keep secrets outside the checkout. No deployment, paid resources, invitations or outreach without owner approval.
- Record actual passes, skips, blockers and next action when a milestone changes. Do not claim production readiness from simulations. See [decisions](docs/DECISIONS.md).
