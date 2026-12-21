# Ryvex Watch · Google sign-in for an invitation-only beta

The current milestone is local acceptance. No hosting plan, Google project or payment is required for the rehearsal. Run commands from the `crawler` directory. Keep the desktop operator on 127.0.0.1 port 8180 separate from this environment.

## 1. Try it now without credentials

Use Python 3.12 on Linux. The first command uses only the standard library. The [staging prerequisites](STAGING.md) cover the remaining commands, including the optional Chromium run.

```sh
python3 hosted.py plan beta.example.org
python3 staging.py check
python3 verify_postgres.py --staging --browser /absolute/path/to/chromium
```

The example name is reserved for tests. The plan prints `https://beta.example.org/auth/callback`. The staging run creates a temporary PostgreSQL cluster with a private socket, a loopback HTTPS listener and simulated accounts. It does not modify browser trust settings or connect to Google. Omit the browser option to skip the browser exercises. The default local service and the [pilot code flow](PILOT.md) cannot accept a Google callback.

**Stop here for a local-only rehearsal.** The remaining steps are for a future, approved server.

## 2. Register a web client later

1. Pick one lowercase DNS name on a domain you control. Plan a dedicated HTTPS listener on port 443. Set `BETA_HOST` to the bare name, with no scheme or path. Run `python3 hosted.py plan "$BETA_HOST"`. Save the URL for step 4.
2. Select a dedicated project in [Google Cloud Console](https://console.cloud.google.com/). Open **Google Auth platform → Branding**. Use **Get started** if prompted. Enter Ryvex Watch, a monitored support address and the developer contact. Supply accurate domain and privacy details if requested. Review [Google’s consent setup](https://developers.google.com/workspace/guides/configure-oauth-consent).
3. Under **Audience** choose **External** for testers outside your organization. Keep the project in **Testing** and add your test accounts where appropriate. Ryvex requests only `openid`. Under **Data Access**, avoid adding email, profile, Drive or Gmail access. Google describes an [exception for basic sign-in scopes](https://support.google.com/cloud/answer/15549945). Enforce membership with Ryvex invitations and the network allowlist even in Testing.
4. Under **Clients → Create client**, choose **Web application**. Give this beta a dedicated client. Add the single URL from step 1 to **Authorized redirect URIs**. Leave JavaScript origins empty for this server-side flow. Match scheme, hostname and path exactly. A trailing slash, a port like 8443 or a second callback fails the Ryvex import. See [Google’s web client instructions](https://developers.google.com/workspace/guides/create-credentials) and [OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect).
5. At creation, download the JSON containing the client ID and secret to private storage. [Google limits secret visibility](https://support.google.com/cloud/answer/15549257). Transfer the file only through a trusted channel. Keep secrets and invitations out of chat, commits, screenshots, command arguments and CI output.

## 3. Prepare the host configuration

Use a dedicated Linux account with Docker Compose v2 and a private directory outside all checkouts. Avoid synced directories. Run the following on the intended host, replacing the download path with the actual file path. Use a fresh directory and a new PostgreSQL volume for the first installation.

```sh
umask 077
private="$HOME/.config/ryvex-beta"
mkdir -p "$private"
chmod 700 "$private"
install -m 600 /absolute/path/to/downloaded-client.json "$private/web.json"
python3 hosted.py init "$BETA_HOST" "$private/web.json" "$private/beta.env"
python3 hosted.py check "$private/beta.env"
```

The importer reads a regular file owned by you with mode 0400 or 0600. It refuses a symlink, multiple links, a mismatched redirect, an existing output or an invalid web client. It generates four independent PostgreSQL passwords and a stable identity key. Protect the original download too. Store an independent, encrypted recovery copy of the identity key and deployment settings. Losing the key breaks the link to existing accounts. Preserve it during client-secret rotation. Running init again for an existing database would generate unrelated passwords and identities.

The check validates the merged Compose configuration locally and prints only the callback on success. It cannot tell whether Google accepts the secret. Avoid printing the environment file or a full Compose configuration. Anyone with administrative Docker access can inspect container environments.

## 4. Restrict the edge before inviting anyone

The default renderer creates only a loopback listener on port 8443. Use the [local HTTPS instructions](STAGING.md) with this file.

```sh
mkdir -m 700 "$private/edge"
python3 hosted.py edge "$BETA_HOST" "$private/edge/nginx.conf"
```

For the later dedicated host, use a **different** prefix, its assigned interface IPv4 address and an individual, stable source IPv4 address per tester. Add the operator too. Confirm these settings at the host firewall first. Do not publish the database, Docker socket, web port 8182 or desktop port 8180.

```sh
prefix="$private/restricted"
mkdir -m 700 "$prefix"
python3 hosted.py edge "$BETA_HOST" "$prefix/nginx.conf" \
    --bind "$SERVER_IPV4" --allow "$OPERATOR_IPV4" --allow "$TESTER_IPV4"
```

This produces a standalone Nginx configuration with listeners on the specified interface and 127.0.0.1 port 443. It starts nothing. Nginx checks the direct peer using [ordered allow and deny rules](https://nginx.org/en/docs/http/ngx_http_access_module.html). All clients sharing a permitted address pass this check. Require individual invitations. Do not put a CDN, shared proxy or address-translating load balancer in front of these rules. IPv6 ingress and changing mobile IP addresses need a separate network design.

Supply a valid certificate chain and matching private key as `fullchain.pem` and `privkey.pem` in the chosen prefix. Arrange restricted permissions, renewal and a supervised Nginx service with permission to bind 443. Use `nginx -e stderr -p "$prefix/" -c nginx.conf -t` as the service account. Keep request logging off anywhere that could capture an OAuth code. Verify both an approved peer and a denied peer before handing out invitations.

## 5. Start the approved beta and check it

Use the Docker Engine on this dedicated host. Confirm the context before running anything. Use a fresh shell with the same `private` and `BETA_HOST` values as above. The function uses a clean environment because [Compose gives exported shell values precedence](https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/) over an environment file. These commands assume a system Docker Engine with the Compose v2 plugin.

```sh
settings="$private/beta.env"
beta_compose() {
  env -i HOME="$HOME" PATH="$PATH" docker --host unix:///var/run/docker.sock compose \
    --env-file "$settings" -p ryvex-beta -f compose.yaml -f compose.beta.yaml "$@"
}
beta_compose config --quiet
beta_compose up --build -d
beta_compose ps -a
env -i HOME="$HOME" PATH="$PATH" DOCKER_HOST=unix:///var/run/docker.sock \
    python3 check_host.py "https://$BETA_HOST" --local-tls 443
```

Wait for the database, web and worker to become healthy and the migration service to finish with code zero. Start the approved proxy before the last check. On a disconnected test host follow the [offline build](STAGING.md) instead. The private proxy variant uses port 8443. The host check reads container settings, confirms private ports, validates restricted roles and checks a worker heartbeat. It sends no invitations.

The three long-running services use [Docker’s unless-stopped policy](https://docs.docker.com/engine/containers/start-containers-automatically/). The migrator runs during deployment. Arrange separate startup for the engine and proxy. Test a reboot and rerun the host check. An unhealthy service still needs investigation. Use `beta_compose down` to stop and retain the database volume. Before upgrading, make an [encrypted backup](RECOVERY.md) and test recovery in isolation. Never serve a restored snapshot until later account deletions and revocations have been reconciled.

### Rehearse the callback before real consent

Run once against the approved proxy after the host check. Use the same environment file as Compose. This command requires only standard-library Python on the host.

```sh
python3 hosted.py rehearse "$settings" --local-tls 443
```

For a temporary loopback listener with a test CA, use `--local-tls 8443 --ca-file /absolute/path/to/public-ca.pem`. Connections stay on 127.0.0.1 with the configured hostname for TLS. The command checks signed-out routes and starts one anonymous sign-in. It checks the configured client ID, redirect URI, scope, PKCE challenge and flow cookie. It then sends a cancellation to the local callback without following the external redirect. The callback must clear its temporary cookie and return to sign-in. It must not issue a session.

This check consumes sign-in rate limits and writes temporary login state. An interrupted flow expires after five minutes. Do not use it as a container health check. The report omits cookies and authorization URLs. A pass cannot confirm the secret, identity key or Google's live configuration. Continue with an actual consent and return test.

## 6. Validate one operator account first

```sh
beta_operator() {
  beta_compose run --rm --no-deps -T migrate python -m app.pilot "$@"
}
beta_operator enrollment
beta_operator invite first-tester
beta_operator enrollment --handle first-tester
```

Use a trusted, unrecorded terminal for `invite`. Its output grants one first sign-in for 24 hours. On the approved device open the HTTPS site, enter the invitation once and complete Google consent. Check that the address ends at `/missions`. Sign out under **My account**, return with a blank invitation and confirm the same workspace. Test refusal from a second, unrelated account without an invitation. A real sign-in is still required even after every offline check passes.

| Report | Meaning |
| --- | --- |
| `enrollment` | Aggregate current identities. Local operator and pilot accounts are excluded. |
| `enrollment --handle first-tester` | One private state and, for an active invite, the UTC expiry. |
| `enrollment --unclaimed` | Private handles without a live invitation or linked identity. Review before reissuing. |

`invited` means a live one-use invite. `unclaimed` can result from expiry or deliberate revocation. `joined` means an enabled linked account, regardless of open sessions. `disabled` and `deletion_pending` take priority over linkage. The worker removes completed deletions from this snapshot. Counts measure current enrollment only. They do not measure invitation delivery or retention.

Run `beta_operator disable first-tester` and verify an open private page redirects on refresh and fresh sign-in fails. Enable access with `beta_operator enable first-tester` and sign in again. Use [the account guide](BETA.md) for revocation, erasure and handling lost access.

Before inviting a second person, verify the real host, DNS, certificate renewal, direct-peer restrictions, callbacks, throttling, reboot and restore. Give participants a support contact and a backup retention policy. Never email an invitation to an unverified destination or include it in a URL.

## 7. Change a Google client secret on an existing beta

Use this only for an existing deployment. Preserve the original settings and the separately backed-up identity key. Follow [Google’s client secret rotation instructions](https://support.google.com/googleapi/answer/6158849?hl=en) for the **same** web client. Store the replacement client JSON privately with mode 0600 in the protected directory. Confirm the currently selected settings path in the shell function from step 5.

```sh
previous="$settings"
candidate="$private/beta-next.env"
python3 hosted.py rotate "$previous" "$private/replacement.json" "$candidate"
python3 hosted.py check "$candidate"
```

Use an unused candidate filename each time. If either command fails, stop before switching. The utility changes only the Google secret, refuses to overwrite files and leaves the running deployment alone. A different client ID, callback or unchanged secret is rejected. Never run `init` for a rotation.

For a planned handover on the same app version, schedule a brief web interruption. Verify the previous image is still the current local beta image. Use the function from step 5 to select the candidate and recreate only web.

```sh
settings="$candidate"
beta_compose up -d --no-deps --no-build --pull never --force-recreate web
beta_compose ps -a
```

Wait for web health, repeat the host and cancellation checks, then sign in from a fresh browser profile as a previously linked test account. Verify its private mission opens without a new invitation. If this fails and the previous secret is still usable and uncompromised, set `settings="$previous"`, repeat the web recreation and recheck access. Investigate before proceeding.

After success, persist the chosen settings path in the deployment configuration and recovery instructions before the next Compose command in another shell. Update protected backups. Disable the superseded secret in Google and recheck real sign-in before removing the old secret. A suspected leak requires immediate incident handling.

## Troubleshooting

- **Redirect mismatch** — Compare the plan with the one authorized URI in Clients and the result of `hosted.py check`. Re-download the updated web client configuration through Google if needed. Preserve the original identity key.
- **403 before sign-in** — Confirm the source address and HTTPS hostname, then test the loopback proxy on the server. Avoid widening access to solve a routing problem.
- **Sign-in didn’t finish** — Start again in one tab. For a first visit, inspect the handle state and expiry. For a returning member, leave the invitation blank and choose the same provider account. Avoid sharing any callback URL when reporting errors.
- **429** — Wait before retrying. Accounts behind one gateway can share request limits.
- **Failed health check** — Inspect service health, migration exit status and worker suspension. Do not replace the database volume or regenerate settings to fix an authentication failure.
