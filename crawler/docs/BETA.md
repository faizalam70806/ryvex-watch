# Ryvex Watch · invitation-only staging

This is a staging path. The normal launcher still starts your private single-operator SQLite workspace. The local pilot still accepts operator codes. Only the separate beta factory accepts Google sign-in. No public server, domain, credentials or real invitations ship with this project.

For a new installation, start with [the Google setup and operator guide](HOSTED.md). It covers private settings, a restricted listener, safe Compose invocation and enrollment reports. The commands below assume you already supplied the correct environment.

## Try the account controls locally

Activate the environment as described in [operations](OPERATIONS.md). Run `python -m app --members --port 8181`. In a second terminal with the same environment, run `python -m app.pilot code lab-lead`. Open [the pilot sign-in](http://127.0.0.1:8181/login) and paste the code privately. Use the account icon in the header or open [My account](http://127.0.0.1:8181/account). A second browser profile with a fresh code for the same handle lets you exercise **Sign out other sessions**.

This local example shares the operator database unless you set a separate SQLite URL in both terminals. Never expose the local pilot or its code endpoint through a tunnel. For synthetic PostgreSQL sign-in tests use `python verify_postgres.py` as described in [PostgreSQL setup](POSTGRES.md).

## Prepare a private HTTPS environment

Start with the [local staging rehearsal](STAGING.md) and [encrypted recovery procedure](RECOVERY.md). Use the real host only after validating those checks.

1. Use a dedicated staging origin, a new database and a separate Google web client. Configure the exact redirect URI as the selected HTTPS origin followed by `/auth/callback`. No trailing slash. Use an operator-controlled private test group. Google provides [OpenID Connect setup](https://developers.google.com/identity/openid-connect/openid-connect) and [button branding rules](https://developers.google.com/identity/branding-guidelines).
2. Supply the four database passwords from [the pilot instructions](PILOT.md). For the web container supply `RYVEX_ORIGIN`, `RYVEX_GOOGLE_CLIENT_ID`, `RYVEX_GOOGLE_CLIENT_SECRET` and `RYVEX_IDENTITY_KEY`. The identity key must be 64 lowercase hex characters from 32 random bytes. Keep it in the deployment secret store and back it up separately. Changing it without migrating identities prevents returning users from signing in. Do not paste these values in chat or put them in the archive. Limit access to the Docker daemon and container environment.
3. The web process expects a TLS reverse proxy on the same host. Restrict staging to testers at the edge. Preserve the configured Host, reject other hosts, disable request and query logging for identity routes, do not cache pages, and disable proxy buffering for mission event streams. Enforce request-size, concurrent-stream and per-client limits at the edge. The application ignores forwarded IP headers. A single proxy can therefore share one login allowance across users. PostgreSQL coordinates per-member budgets across web processes. Login and callback requests also share a database ceiling. Use one web process for the initial pilot until you have tested the actual proxy and capacity.
4. Stop the local Compose pilot first if port 8182 is occupied. Run from the crawler directory with a distinct Compose project. The staging Nginx template assumes the web container is mapped to 127.0.0.1 port 8182. Never reuse the pilot database volume.

```sh
beta_compose() {
  docker compose -p ryvex-beta -f compose.yaml -f compose.beta.yaml "$@"
}
beta_compose config --quiet
beta_compose up --build -d
beta_compose ps -a
beta_compose exec web python -m app.preflight
beta_compose exec worker python -m app.ops status
python check_host.py "$RYVEX_ORIGIN"
```

The web listener remains mapped only to loopback. The HTTP health check confirms database connectivity separately from worker liveness. The preflight checks the external role and policies, anonymous identity and heartbeat. It prints the required callback address and never calls Google. Neither check demonstrates valid TLS, provider consent, working credentials or correct proxy behavior. Stop with `beta_compose down` to retain the volume. Avoid an unredacted Compose configuration dump.

After configuring the private HTTPS proxy on loopback, run `python check_host.py "$RYVEX_ORIGIN" --local-tls 8443` with the actual listening port. See [the local HTTPS procedure](STAGING.md) for private CA certificates and the limits of this check.

## Enroll a tester

- Run `beta_compose run --rm --no-deps migrate python -m app.pilot invite HANDLE` with a new private handle. The displayed invitation is a bearer secret valid for one use within 24 hours. Share it privately through a trusted channel. Never put it into a URL. Reissuing a pending invitation invalidates the old one. The first successful Google account to redeem it owns the new workspace. There is no email matching or automatic merge.
- On the first visit, the tester enters the invitation and chooses their Google account. On return, they leave the invitation blank. A linked account cannot use pilot codes. Public voting eligibility remains a separate operator decision.
- `beta_compose run --rm --no-deps migrate python -m app.pilot revoke HANDLE` invalidates sessions and outstanding invites. A linked user can still sign in again. Use `disable HANDLE` to block beta access and end sessions. `enable HANDLE` restores eligibility without restoring sessions. Disabling access leaves schedules and publications in place. Review those separately.
- A lost provider account requires manual review. Never issue a pilot code or bind an identity by matching email. Account relinking and key rotation tooling are outside this release.

## What Ryvex stores

The authorization code flow uses PKCE S256, a nonce and single-use state bound to a five-minute browser cookie. Only the openid scope is requested. The server exchanges the code over HTTPS using fixed Google endpoints after consuming the matching flow. It validates the signed token using PyJWT with RS256, issuer, audience, expiry, subject, issue time and nonce checks. Provider tokens and raw provider identifiers are not persisted. Ryvex stores a keyed reference to the issuer and subject plus the private handle. See [OAuth security guidance](https://www.rfc-editor.org/rfc/rfc9700.html) and [OpenID Connect ID token validation](https://openid.net/specs/openid-connect-core-1_0.html#IDTokenValidation).

Beta cookies are host-only, HttpOnly, Secure and SameSite Lax. Writes require the exact configured Origin. Session digests are separate from login-flow records. Sessions last 12 hours. The account page shows live session expiries without device fingerprinting. Ending other sessions also invalidates outstanding codes. Account JSON exports are private and omit credentials and provider bindings.

**Deletion** requires the current handle, explicit confirmation and a session issued less than ten minutes ago. It immediately stops the member’s private watches, withdraws reviewed copies, cancels follows and ends sessions. The worker removes one queued account per transaction, even when fetching is suspended. It removes associated history, votes and references to those listings in grouped notices. Independent private forks and shared PyPI observations remain. An offline worker delays physical deletion. Historical backups may contain prior records. Before restoring, reconcile subsequent deletion requests and revocations with the restored database. Do not reuse a stale backup as an active login service.

## Launch gate

Keep the listener private until a real consent and callback round trip, sign-out and revocation, reverse-proxy isolation, encrypted restore and deletion reconciliation, edge throttling under realistic traffic and a real participant workflow have been verified. No live provider call, invitation delivery, paid service or public deployment is performed by the offline test runner.
