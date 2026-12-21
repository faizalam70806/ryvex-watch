"""Prepare private beta inputs. No network provisioning, secret echo or container startup."""

import argparse
import json
import os
import re
import secrets
import stat
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from app.beta_settings import CALLBACK, Settings
from staging import PASSWORDS, ROOT, SETTINGS, compose_binary, nginx_config, validate_project

KEYS = {"RYVEX_" + name for name in PASSWORDS + SETTINGS}
HEX_KEYS = ["RYVEX_" + key for key in (*PASSWORDS, "IDENTITY_KEY")]


def private_path(path):
    if not path.is_absolute() or path.is_symlink():
        raise ValueError("Use an absolute path without a file symlink.")
    parent = path.parent.resolve(strict=True)
    directory = parent.stat()
    # A standalone deployment can be installed at /watch. Its parent is not
    # necessarily a checkout. Source distributions also contain the sample CSV.
    project = ROOT.parent if (ROOT.parent / "pypi-sample.csv").is_file() else ROOT
    if parent.is_relative_to(project) or any(
        (p / ".git").is_file() or (p / ".git" / "HEAD").exists() for p in (parent, *parent.parents)
    ):
        raise ValueError("Keep deployment files outside the checkout and any Git repository.")
    if directory.st_uid != os.getuid() or stat.S_IMODE(directory.st_mode) != 0o700:
        raise ValueError("Use a dedicated, personally owned directory with mode 0700.")
    return parent / path.name


def read_private(path):
    path = private_path(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as file:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) not in (0o400, 0o600)
            or info.st_nlink != 1
        ):
            raise ValueError("Expected a private regular file with mode 0400 or 0600.")
        data = file.read(65537)
        if len(data) > 65536:
            raise ValueError("Private input is too large.")
        try:
            return data.decode("utf-8")
        except UnicodeError:
            raise ValueError("Use UTF-8 text.") from None


def write_new(path, text):
    path = private_path(path)
    with NamedTemporaryFile(dir=path.parent) as tmp:
        tmp.write(text.encode())
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, path)


def validate(values):
    if set(values) != KEYS:
        raise ValueError("Expected exactly the eight Ryvex beta settings.")
    if any(not re.fullmatch(r"[0-9a-f]{64}", values[k]) for k in HEX_KEYS):
        raise ValueError("Expected generated 32-byte keys for the database and identity binding.")
    if len(set(values.values())) != len(KEYS):
        raise ValueError("Use independent secrets for each role.")
    settings = Settings(*(values["RYVEX_" + name] for name in SETTINGS))
    if not re.fullmatch(r"[A-Za-z0-9._~-]{12,512}", settings.secret):
        raise ValueError("Check the Google client secret format.")
    nginx_config(settings.origin.removeprefix("https://"))
    return settings


def load(path):
    values = {}
    for line in read_private(path).splitlines():
        key, sep, value = line.partition("=")
        if not sep or key in values or not value:
            raise ValueError("Malformed or duplicate setting in the beta configuration.")
        values[key] = value
    validate(values)
    return values


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate field in the Google web client file.")
    return fields


def web_client(source, origin):
    try:
        web = json.loads(read_private(source), object_pairs_hook=unique_fields)["web"]
        if web["redirect_uris"] != [origin + CALLBACK]:
            raise ValueError("Use a dedicated client with exactly the planned redirect URI.")
        client, secret = web["client_id"], web["client_secret"]
        if not isinstance(client, str) or not isinstance(secret, str):
            raise TypeError()
    except (KeyError, TypeError, RecursionError, json.JSONDecodeError):
        raise ValueError("Expected a downloaded Google Web application client JSON.") from None
    return client, secret


def save_settings(values, dest):
    settings = validate(values)
    write_new(dest, "".join(f"{key}={values[key]}\n" for key in sorted(values)))
    return settings.origin + CALLBACK


def initialize(host, source, dest):
    nginx_config(host)
    origin = "https://" + host
    client, secret = web_client(source, origin)
    values = {key: secrets.token_hex(32) for key in HEX_KEYS}
    values.update(RYVEX_ORIGIN=origin, RYVEX_GOOGLE_CLIENT_ID=client, RYVEX_GOOGLE_CLIENT_SECRET=secret)
    return save_settings(values, dest)


def rotate(env, source, dest):
    """Stage a new Google secret without changing the identity key or any role password."""
    values = load(env)
    client, secret = web_client(source, values["RYVEX_ORIGIN"])
    if client != values["RYVEX_GOOGLE_CLIENT_ID"]:
        raise ValueError("Use a replacement secret for the same Google web client.")
    if secret == values["RYVEX_GOOGLE_CLIENT_SECRET"]:
        raise ValueError("The supplied secret is already configured.")
    values["RYVEX_GOOGLE_CLIENT_SECRET"] = secret
    return save_settings(values, dest)


def compose_check(path):
    values = load(path)
    # Reconstruct the file from validated fields to avoid a second read of a changed file.
    with TemporaryDirectory(prefix="ryvex-validate-") as temp:
        env_file = Path(temp) / "beta.env"
        write_new(env_file, "".join(f"{k}={v}\n" for k, v in values.items()))
        result = subprocess.run(
            [
                *compose_binary(),
                "--env-file",
                str(env_file),
                "-p",
                "ryvex-beta",
                "-f",
                "compose.yaml",
                "-f",
                "compose.beta.yaml",
                "config",
                "--format",
                "json",
            ],
            cwd=ROOT,
            env={"PATH": os.environ["PATH"], "HOME": temp},
            capture_output=True,
            timeout=30,
            check=False,
        )
        if result.returncode:
            raise RuntimeError("Compose rejected the configuration.")
        try:
            validate_project(json.loads(result.stdout), values, beta=True)
        except (KeyError, TypeError, IndexError, json.JSONDecodeError):
            raise ValueError("Incomplete Compose configuration.") from None
    return values["RYVEX_ORIGIN"] + CALLBACK


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    commands.add_parser("plan").add_argument("host")
    init = commands.add_parser("init")
    init.add_argument("host")
    init.add_argument("client_json", type=Path)
    init.add_argument("output", type=Path)
    change = commands.add_parser("rotate", help="Stage a replacement secret for the existing client")
    change.add_argument("env", type=Path)
    change.add_argument("client_json", type=Path)
    change.add_argument("output", type=Path)
    commands.add_parser("check").add_argument("env", type=Path)
    test = commands.add_parser(
        "rehearse", help="Start and cancel one anonymous login over loopback HTTPS"
    )
    test.add_argument("env", type=Path)
    test.add_argument("--local-tls", type=int, required=True, metavar="PORT")
    test.add_argument("--ca-file", type=Path)
    edge = commands.add_parser("edge")
    edge.add_argument("host")
    edge.add_argument("output", type=Path)
    edge.add_argument("--bind", help="Dedicated host IPv4 address. Defaults to loopback only.")
    edge.add_argument("--allow", action="append", default=[], help="One direct tester IPv4 address")
    args = cli.parse_args()
    try:
        if args.action == "plan":
            nginx_config(args.host)
            print("Google Web application redirect URI")
            print("https://" + args.host + CALLBACK)
        elif args.action == "init":
            uri = initialize(args.host, args.client_json, args.output)
            print("Created new private beta settings. Preserve the identity key separately.", uri)
        elif args.action == "rotate":
            uri = rotate(args.env, args.client_json, args.output)
            print("Staged a replacement Google secret. The active settings are unchanged.", uri)
        elif args.action == "rehearse":
            from signin_check import rehearse

            values = load(args.env)
            print(
                json.dumps(
                    rehearse(
                        values["RYVEX_ORIGIN"],
                        values["RYVEX_GOOGLE_CLIENT_ID"],
                        args.local_tls,
                        args.ca_file,
                    ),
                    indent=2,
                )
            )
        elif args.action == "check":
            print("Verified settings and Compose mapping offline.", compose_check(args.env))
        else:
            if args.allow and not args.bind:
                raise ValueError("Specify a dedicated bind address to add testers.")
            config = nginx_config(
                args.host, 443 if args.bind else 8443, bind=args.bind, testers=args.allow
            )
            write_new(args.output, config)
            print("Wrote restricted TLS configuration only. No listener started.")
    except FileExistsError:
        sys.exit("Destination exists. Refusing to replace it.")
    except (OSError, subprocess.SubprocessError):
        sys.exit("Failed to prepare beta files. Check private paths and local tools.")
    except (ValueError, RuntimeError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
