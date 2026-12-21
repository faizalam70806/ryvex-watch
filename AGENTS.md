# Working on Ryvex Watch

Read [the handoff](DEVELOPMENT_HANDOFF.md) and [the changelog](CHANGELOG.md) before continuing a milestone. Check the current branch, status and recent commits. A fresh clone has all required development context. Local operator notes and previous chat history are optional.

Work on the editable application in `crawler/`. Use its virtual environment for Python commands. Run focused tests while editing and use `python verify_release.py` for a clean portable check. The handoff covers the full PostgreSQL and browser rehearsal. Record which suites actually ran, any skipped checks and the next concrete task in the handoff when a milestone changes.

The desktop workspace holds real user data. Use disposable data for tests. Keep secrets, operator records, participant files and deployment settings out of source control. The project is in local beta preparation. A deployment or outreach needs an explicit request from the owner.
