"""Only synthetic member workspaces and disposable databases are used here."""

import asyncio
import time

import pytest
from conftest import result
from sqlalchemy import select, update
from test_pilot import GAP, OK, UNCHANGED, browser, sign_in

from app.db.models import (
    Change,
    Correction,
    Credential,
    Erasure,
    Event,
    Feedback,
    Follow,
    Member,
    Mission,
    Notice,
    Observation,
    Project,
    Publication,
    Requirement,
    Revision,
    Workspace,
)
from app.domain import accounts, community, corrections, members, trust
from app.domain.catalog import DEFAULT, Plan
from app.domain.missions import save
from app.jobs.worker import claim, finish
from app.web.server import create_app


def lifecycle(store, app, scheduler=None, *, correct=False):
    worker = scheduler or store

    async def scenario():
        async with browser(app) as a, browser(app) as b, browser(app) as other:
            assert (await a.get("/account")).headers["location"] == "/login"
            await sign_in(store, a, "alpha")
            await sign_in(store, b, "bravo")
            await sign_in(store, other, "alpha")
            assert "2 open" in (await a.get("/account")).text
            assert "1 open" in (await b.get("/account")).text
            assert (await a.post("/account/sessions/others")).status_code == 303
            assert (await other.get("/v1/missions")).status_code == 401
            assert (await b.get("/account")).status_code == 200
            now = time.time()
            with store.write() as s:
                alice = s.get(Member, "alpha").workspace
                bob = s.get(Member, "bravo").workspace
                for who in ("alpha", "bravo"):
                    trust.verify(s, who, True)
                trust.alias(s, alice, "visible")
                m = save(s, alice, Plan("Private project", DEFAULT, {"numpy": ""}), now, "alpha")
                pub = community.submission(s, alice, m.id, "Shared project", 1, now)
                community.decide(s, pub.id, "approve", now)
                community.subscribe(s, bob, pub.id, "follow", now)
                fork = save(
                    s, bob, Plan("Independent copy", DEFAULT, {"numpy": ""}, 86400), now, "bravo"
                )
                private = m.id
                listing = pub.id
            for when, reply in [
                (now, result(GAP)),
                (now + 21600, result(OK, serial=2)),
                (now + 23400, UNCHANGED),
            ]:
                assert finish(worker, claim(worker, when), when, reply=reply)
            with store.write() as s:
                publication = community.listed(s, listing)
                ref = trust.card(s, publication, bob)["changes"][0]["reference"]
                trust.respond(s, listing, ref, bob, "wrong" if correct else "useful", now)
                assert len(s.scalar(select(Notice).filter_by(owner=bob)).items) == 2
            entry = (await a.get("/v1/me/inbox")).json()[0]
            uri = f"/inbox/{entry['id']}/decision"
            assert (await b.post(uri, data={"choice": "retry"})).status_code == 404
            assert (await a.post(uri, data={"choice": "share"})).status_code == 303
            assert "Shared the evidence" in (await a.get("/inbox")).text
            r = await a.post("/account/export")
            assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
            assert "attachment" in r.headers["content-disposition"]
            data = r.json()
            assert data["inbox"][0]["decision"] == "share"
            assert data["member"]["handle"] == "alpha" and data["member"]["alias"] == "visible"
            assert data["missions"][0]["id"] == private
            assert data["changes"] and data["events"] and data["requirements"]
            assert data["inbox"] and data["submissions"] and not data["feedback"]
            for secret in ("bravo", bob, "Independent copy", a.cookies["ryvex_8180"], "credentials"):
                assert secret not in r.text
            assert (await a.post("/account/delete", data={"handle": "alpha"})).status_code == 422
            form = {"handle": "bravo", "understood": "delete"}
            assert (await a.post("/account/delete", data=form)).status_code == 422
            form["handle"] = "alpha"
            with store.write() as s:
                s.execute(update(Credential).filter_by(workspace=alice).values(expires=now + 3000))
            assert (await a.post("/account/delete", data=form)).status_code == 409
            assert (await b.get("/watch/" + listing)).status_code == 200
            if correct:
                report = (await b.get("/v1/me/inbox")).json()[0]
                assert len(report["items"]) == 2 and all(i["evidence"] for i in report["items"])
                with store.write() as s:
                    identifier = trust.reports(s)[0]["response"]
                    corrections.correct(s, identifier, listing, "target", now + 23500, apply=True)
                messages = (await b.get("/v1/me/inbox?view=corrections")).json()
                assert len(messages) == 2 and messages[0]["kind"] == "correction"
                original = messages[0]["items"][0]["correction"]["original"]
                assert original == report["id"]
                for path in ("/inbox?alert=", "/v1/me/inbox?alert="):
                    assert (await a.get(path + str(original))).status_code == 404
                html = (await b.get("/inbox?alert=" + str(original))).text
                assert "Independent copy" in html and "The compatibility result" in html
                assert "Did this alert" not in html and "Shared project" not in html
                for data in ((await b.post("/account/export")).text, str(messages), html):
                    assert listing not in data and "Shared project" not in data
                assert (
                    await b.post(f"/inbox/{original}/decision", data={"choice": "share"})
                ).status_code == 422
            await sign_in(store, a, "alpha")
            assert "Deletion requested" in (await a.post("/account/delete", data=form)).text
            assert (await a.get("/v1/missions")).status_code == 401
            assert (await b.get("/watch/" + listing)).status_code == 404
            assert "Shared project" not in (await b.post("/account/export")).text
            with store.write() as s:
                assert s.get(Erasure, alice)
                assert not s.scalar(select(Credential).filter_by(workspace=alice))
                assert s.get(Mission, private).paused
                assert s.get(Project, "numpy").due == now + 23400 + 86400
                with pytest.raises(ValueError):
                    members.issue(s, "alpha", now)
            assert accounts.purge_next(worker)
            assert not accounts.purge_next(worker)
            with store.sessions() as s:
                assert not s.get(Workspace, alice)
                assert not s.get(Member, "alpha")
                assert not s.scalar(select(Feedback))
                assert not s.scalar(select(Follow))
                assert not s.scalar(select(Publication))
                assert not s.scalar(select(Correction))
                assert list(s.scalars(select(Mission.id))) == [fork.id]
                rev = s.scalar(select(Revision.id))
                for model in (Event, Change, Requirement):
                    assert set(s.scalars(select(model.revision))) == {rev}
                assert len(list(s.scalars(select(Observation)))) == 3
                assert s.get(Member, "bravo")
            assert "Independent copy" in (await b.get("/missions")).text
            inbox = (await b.get("/v1/me/inbox")).json()
            assert len(inbox) == len(inbox[0]["items"]) == 1
            assert inbox[0]["items"][0]["mission"] == fork.id
            assert (await b.post("/account/sessions/all")).status_code == 303
            assert (await b.get("/v1/missions")).status_code == 401

    asyncio.run(scenario())


@pytest.mark.parametrize("correct", [False, True])
def test_local_member_account(local_member_store, correct):
    lifecycle(local_member_store, create_app(local_member_store, members=True), correct=correct)


@pytest.mark.parametrize("correct", [False, True])
def test_policy_member_account(pair, scheduler, correct):
    owner, web = pair
    lifecycle(owner, create_app(web, members=True), scheduler, correct=correct)


def test_operator_has_no_account_endpoints(store):
    app = create_app(store)
    assert not any(r.path.startswith("/account") for r in app.routes if hasattr(r, "path"))
