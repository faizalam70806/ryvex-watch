"""Post settled gains and losses to the public GitHub alert pages.

Anyone subscribed to a page gets an email from GitHub. Ryvex never sees who they
are. Each comment carries its change IDs, so a repeated run posts nothing twice.
"""

import json
import os
import re
import time
from pathlib import Path

import httpx

from app.domain.catalog import TARGETS
from edition.check import read
from edition.site import HERE, SITE, difference, sentence

WINDOW = 7 * 86400
BOT = "github-actions[bot]"
MARK = re.compile(r"<!-- ryvex:([a-z0-9_-]+) -->")
FILE = re.compile(r"[A-Za-z0-9._+!-]{1,300}")


def message(changes):
    parts = []
    for c in changes:
        # File names come from outside. Quote plain ones and leave out anything odd.
        name = c["after"]["file"]
        file = f"\n`{name}`\n" if name and FILE.fullmatch(name) else ""
        parts.append(
            f"<!-- ryvex:{c['id']} -->\n**{sentence(c)}**\n\n{difference(c)}\n{file}\n"
            f"[See the evidence]({SITE}packages/{c['project']}/#{c['target']})"
        )
    parts.append("A wheel means pip can install without compiling. It is not a test of your code.")
    return "\n\n".join(parts)


def announce(changes, topics, client, now):
    posted = 0
    recent = [c for c in changes if c["kind"] != "update" and c["at"] > now - WINDOW]
    for target in TARGETS:
        mine = [c for c in recent if c["target"] == target]
        if not mine or target not in topics:
            continue
        path = f"issues/{int(topics[target])}/comments"
        since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - WINDOW - 86400))
        done, page = set(), 1
        while True:
            reply = client.get(path, params={"since": since, "per_page": 100, "page": page})
            reply.raise_for_status()
            comments = reply.json()
            for comment in comments:
                if comment["user"]["login"] == BOT:
                    done.update(MARK.findall(comment["body"]))
            if len(comments) < 100:
                break
            page += 1
        fresh = [c for c in reversed(mine) if c["id"] not in done]
        if fresh:
            client.post(path, json={"body": message(fresh)}).raise_for_status()
            posted += len(fresh)
    return posted


if __name__ == "__main__":
    with httpx.Client(
        base_url=f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/",
        headers={
            "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        timeout=20,
    ) as github:
        topics = json.loads((HERE / "alerts.json").read_text(encoding="utf-8"))
        count = announce(read(Path("data/changes.json"), []), topics, github, time.time())
    print(f"Announced {count} changes")
