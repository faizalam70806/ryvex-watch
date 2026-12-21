# Private staging rehearsal · v0.18 local beta

Run these checks before asking a tester to sign in. They use generated configuration, synthetic participants and short-lived local services. The default SQLite operator service on port 8180 is outside this environment.

## Prerequisites

Use a regular Linux user and Python 3.12. Install the pinned development requirements in the project virtual environment. The full rehearsal expects these executables on PATH.

- PostgreSQL 16 server and client tools, including initdb, pg_ctl, psql, pg_dump and pg_restore
- Docker Compose v2, either the standalone docker-compose executable or the Docker CLI plugin
- Nginx with HTTP SSL and request and connection limiting, OpenSSL, age and age-keygen

From the crawler directory run the following.

```sh
python staging.py check
python verify_postgres.py --staging
```

The first command asks [Docker Compose to resolve both configurations](https://docs.docker.com/reference/cli/docker/compose/config/). It ignores the project .env and supplies random values and a throwaway home directory. It checks required settings, distinct volumes, host port bindings, migration order, role separation, web launch flags and read-only application filesystems. It does not start containers or print the merged secrets.

The second command runs the configuration check and the entire test suite, including two integrations enabled by the staging flag. PostgreSQL listens on a private Unix socket. The initial database requires SCRAM passwords for each of the three application roles. A deliberately mismatched password is rejected before the migrations and role checks. Per-test databases still use local trust inside the private temporary directory. Use a personal OS account.

The HTTPS test serves the actual beta routes behind Nginx with an ephemeral certificate, on two random loopback ports. The client trusts only that certificate for the request. Traffic stays local even though it uses a reserved example hostname. A simulated Google provider signs test tokens. The worker receives synthetic package metadata. The test substitutes temporary loopback listeners when validating the dedicated host configuration. It confirms a disallowed local peer receives 403 without reaching the application even with a forwarded address. Tests cover browser binding, proxy header filtering, host and origin checks, body size, sign-in throttling, live event delivery, ending another session and account removal. The separate [encrypted recovery test](RECOVERY.md) uses a disposable age identity.

The tests do not start a Docker engine, contact a real identity provider, change the OS trust store, register a domain or send invitations. The configuration check alone cannot prove that Docker can build the image or start the application.

For a future dedicated server, see [Google setup and the restricted host renderer](HOSTED.md).

## Clean release check

With the prerequisites above and the optional browser package below, run these commands from `crawler/`. Choose a new filename for the ZIP.

```sh
python bundle.py ../Ryvex-Watch-v0.18-local.zip
python verify_release.py --archive ../Ryvex-Watch-v0.18-local.zip --staging --browser /usr/bin/brave-browser
```

Without `--archive`, the verifier builds a temporary candidate. It compares all member names and bytes with the local distribution manifest, rejects extra and duplicate entries, and checks relative Markdown file links. It copies the matching bytes to a temporary directory and tests there. It clears inherited Ryvex, PostgreSQL, pytest and Alembic overrides for child processes. Use a clean virtual environment and trusted checkout. The ZIP contains the application distribution. Root planning and handoff documents stay in Git.

The first run checks the standalone demo, a new SQLite installation and the portable tests. The staging flag adds a disposable PostgreSQL run followed by a separate synthetic scale run. The browser option enables the browser tests. A successful comparison says the ZIP matches the local inputs. For independent confirmation, rebuild on the same Python and compression toolchain in a fresh clone and compare SHA-256 values. ZIP member times and modes are normalized.

## Private Nginx prefix

The repository includes a standalone template at `deploy/staging.nginx.conf`. The renderer accepts a lowercase DNS hostname. It refuses to overwrite the output. Use an empty private directory outside the project. Supply your own certificate and private key in that directory with the names `fullchain.pem` and `privkey.pem`. Keep the key readable only by the serving account. Never commit it. Run the following with the activated virtual environment, a fresh prefix and your configured RYVEX_ORIGIN.

```sh
umask 077
prefix="$HOME/ryvex-private-edge"
mkdir "$prefix"
python staging.py render "${RYVEX_ORIGIN#https://}" "$prefix/nginx.conf"
# Provision the certificate and key privately before validating the configuration.
nginx -e stderr -p "$prefix/" -c nginx.conf -t
```

After validating the certificates and [starting the beta stack](BETA.md), the foreground command is `nginx -e stderr -p "$prefix/" -c nginx.conf -g 'daemon off;'`. Stop it with Ctrl+C. The default mapping is deliberately private.

| Component | Address |
| --- | --- |
| Beta application | 127.0.0.1 port 8182 |
| Nginx TLS listener | 127.0.0.1 port 8443 |
| Browser origin | The configured HTTPS hostname on standard port 443 |

For a private acceptance run, a trusted ingress or private network must route the standard TLS port to this listener with the original hostname and SNI. A bare localhost URL on port 8443 will fail the origin or certificate check. No public bind is configured. Avoid passing through unreviewed forwarded-address headers. The limiter sees the network peer, so clients behind one intermediary can share a budget.

[Proxy buffering](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_buffering) and caching are off. Nginx preserves the incoming Host, drops forwarding headers and [limits sign-in starts](https://nginx.org/en/docs/http/ngx_http_limit_req_module.html) to 12 per minute per peer with a burst of five. It allows four simultaneous event streams per peer. Request logging is disabled and the application virtual host discards proxy error logs because they can include callback query strings. Verify ingress, application and monitoring logs separately. Use status checks for availability. Revisit redacted observability before public hosting.

## Remaining live checks

Run the actual container image on a Docker host. Confirm the database is reachable only by its intended services, HTTPS works on the configured origin, and provider consent can be cancelled and repeated. Test a first invitation, a second sign-in, revocation and deletion on a disposable member. The TLS rehearsal uses two independent HTTP cookie jars. A real browser consent flow still needs a registered Google client. Keep public sign-up and outbound delivery disabled.

## Process and host acceptance · v0.9

The staging runner also copies the runtime app, migrations, demo and vendor assets into a temporary directory. It replays the resolved migration, worker and web commands with the active Python interpreter and the generated role passwords. It substitutes the isolated database socket and an inherited loopback listener for the Compose network. A missing heartbeat must fail before the worker starts. The test then verifies a live heartbeat, the beta login form, rejection of a wrong host, protection of private missions, both role checks, the worker status command and orderly scheduler termination. The local test does not build the Dockerfile or emulate container isolation.

On the intended Docker host start the beta project with [the beta instructions](BETA.md). Wait for the migration job to exit and the three other services to become healthy. Use the correct trusted Docker context and run the check from the crawler directory with your expected origin.

```sh
python check_host.py "$RYVEX_ORIGIN"
```

The checker selects containers by [Compose project and service labels](https://docs.docker.com/reference/compose-file/services/#labels). It uses selected [Docker inspect fields](https://docs.docker.com/reference/cli/docker/inspect/) without requesting environment values or health logs. It checks the database volume name, project network, loopback port and actual mapping, migration result, image consistency, application mounts, permissions, launch modes and health. It runs only preflight probes inside the web and worker containers. The web probe performs local anonymous reads. No service is started or changed by the command. Resolve failures before enabling the edge. A healthy worker may be intentionally paused. The final web preflight requires active scheduling.

The checker expects exactly one instance of each service in the unmodified ryvex-beta layout. Complete any one-off maintenance first. A passing result cannot verify the external TLS route, off-host recovery, provider credentials or a participant outcome. The unit tests for Docker inspection use synthetic responses. See [verification](VERIFICATION.md) for the separate Docker Engine run.

## Browser rehearsals

Install the optional Python package playwright==1.66.1 in the development environment and choose a trusted Chromium executable that supports sandboxed headless operation. Run this version of the staging command to add the browser scenario.

```sh
python verify_postgres.py --staging --browser /usr/bin/brave-browser
```

The runner starts fresh isolated browser contexts at widths of 1360, 365 and 768 pixels. Test hostname resolution redirects the beta origin to local Nginx and blocks other names. The browser trusts the ephemeral test certificate key during the run. A Chromium test session intercepts only the authorization redirect and returns a synthetic response to the same tab. The app exchanges the simulated code against a local, signed provider fixture. The mobile account scenario checks cancellation and retry, rejected invite reuse, returning with a blank invitation, sign-out and disabled access. It exercises a genuine login form submission and cookie binding. Real Google consent is still a separate test.

The creator saves a private watch and submits a copy. The operator approves it through the domain service. The subscriber follows it and records a decision after a synthetic late wheel upload. The third profile must get a 404 for the private URL and no inbox entry. The test checks that a repeated completion does not duplicate the alert, and that withdrawal removes the public title from the subscriber's inbox. Selected screens are checked for horizontal overflow. This is an automated browser scenario with simulated time and source data. It is excluded from pilot metrics.

### Outage and retry exercise · v0.13

A separate 375-pixel profile opens a two-package mission. The disposable worker receives synthetic NumPy wheel evidence and a simulated PyPI HTTP 429 for pandas. The test verifies that no match or gap is attributed to the failed check. The browser uses a controlled clock to cross the cooldown. The scheduler independently refuses an early claim. A later successful source-only result allows the browser to retry pandas alone, keeping the earlier NumPy observation. Neither initial evidence nor the source failure should deliver an alert.

The exercise also disables EventSource for the patrol and the returning profile. The worker log must receive a new fetch only once. A new timeout must appear in the profile after a periodic refresh. Separate HTTP tests cover pagination, owner isolation, pause and archive handling.

### Browser behavior fixed in v0.9

The sign-in page and ordinary forms use [same-origin referrer policy](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Referrer-Policy). In Chromium the previous no-referrer policy on the form document caused its own submission to send a null Origin, resulting in HTTP 403. The server still rejects null and foreign origins. Authorization redirects and callbacks retain no-referrer. The browser caches successful static files privately for five minutes. Account pages, API responses and static errors retain no-store.

## Docker host checks · v0.12

The project has also been tested inside an isolated Linux VM with Docker Engine. Repeat acceptance in the intended deployment environment. Use a new private host or a separate test VM. The beta project uses the image tag `ryvex-watch:beta` and the pilot uses `ryvex-watch:pilot`. They still share a loopback port, so run them on separate hosts or at different times.

### Optional disconnected build

For a normal build use [the beta guide](BETA.md). For a disconnected rehearsal, use a clean extraction with the same Linux architecture as the guest. The tested combination is Linux amd64 and CPython 3.12. Use a trusted connected preparation environment. Choose an empty transfer directory outside the source tree. Check that its image archive filename is unused.

```sh
python3.12 -m pip download --only-binary=:all: --require-hashes -r deploy/linux-amd64-py312.lock --dest deploy/wheels
docker pull python:3.12-slim
docker pull postgres:16
docker image save -o "$TRANSFER/ryvex-images.tar" python:3.12-slim postgres:16
```

Transfer the two images and the clean source extraction including deploy/wheels to the guest through your approved channel. Verify the transferred files against the trusted source. The distribution ZIP excludes the wheels. Do not move an existing installation's var directory, shell secrets or local environment files. Image tags can change. Preserve the exact tested image IDs and wheel checksums when you need to repeat the same release.

In the guest run these commands from the crawler directory. Supply the eight beta settings described in the beta guide. For offline testing use new disposable values and an example hostname. The `beta_compose` function uses the explicit beta override and project name.

```sh
docker image load -i "$TRANSFER/ryvex-images.tar"
docker build --network none --build-arg RYVEX_OFFLINE=1 -t ryvex-watch:beta .
beta_compose() {
  docker compose -p ryvex-beta -f compose.yaml -f compose.beta.yaml "$@"
}
beta_compose up --no-build --pull never -d
beta_compose ps -a
python3 check_host.py "$RYVEX_ORIGIN"
```

BuildKit provides the wheel directory as a [read-only build mount](https://docs.docker.com/reference/dockerfile/#run---mounttypebind). Offline mode tells pip to use only the staged wheels. Each of the 30 tested Linux amd64 wheels has a SHA-256 hash in the lock file. The ordinary connected build uses requirements-pg.txt so it remains portable. The [network setting](https://docs.docker.com/reference/cli/docker/buildx/build/#network) applies to build commands. The separate [Compose flags](https://docs.docker.com/reference/cli/docker/compose/up/) prevent an implicit rebuild or pull. Removing the guest's external network adapter also prevents live source and identity calls. Private container networking inside the guest must remain enabled.

### Local HTTPS check

Start the private Nginx prefix described above. For a certificate trusted by the operating system, run the first command. To trust a private CA for this probe only, run the second instead.

```sh
python3 check_host.py "$RYVEX_ORIGIN" --local-tls 8443
python3 check_host.py "$RYVEX_ORIGIN" --local-tls 8443 --ca-file "$BETA_CA_FILE"
```

The probe connects only to 127.0.0.1 and uses the expected hostname for TLS verification and the Host header. It checks database health, login form, response headers, signed-out redirect and rejection of an invalid Host. It sends no cookies or invitations and never follows a redirect. A private CA file should contain the trusted public certificate chain. Never supply the private key. This result covers the loopback proxy. Actual ingress, real provider consent and the browser return still need separate verification.

On a disposable host, record the ID of a synthetic workspace, stop with `beta_compose down`, and repeat startup with the original settings. Do not add the volume removal flag. Verify that the workspace ID is unchanged, the migration job exited successfully again and the HTTPS probe passes. Perform the [container backup exercise](RECOVERY.md) before admitting users.
