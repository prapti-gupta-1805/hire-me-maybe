"""The /me API: auth, profile, facts, preferences, account deletion, and user isolation."""

from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient

from app.main import app

AuthHeaders = Callable[[str], dict[str, str]]  # the `auth` fixture: auth("alice") → headers

pytestmark = pytest.mark.usefixtures("client")


# --- auth --------------------------------------------------------------------------------
async def test_requests_without_a_token_get_401(client: AsyncClient) -> None:
    resp = await client.get("/me")
    assert resp.status_code == 401
    assert resp.headers["www-authenticate"] == "Bearer"


async def test_invalid_token_gets_401(client: AsyncClient, auth: AuthHeaders) -> None:
    assert (await client.get("/me", headers=auth("bad"))).status_code == 401


async def test_unconfigured_auth_gets_503(client: AsyncClient, auth: AuthHeaders) -> None:
    from app.deps import get_auth_verifier

    app.dependency_overrides.pop(get_auth_verifier)
    saved, app.state.auth_verifier = app.state.auth_verifier, None
    try:
        assert (await client.get("/me", headers=auth("alice"))).status_code == 503
    finally:
        app.state.auth_verifier = saved


async def test_first_request_creates_the_user_once(client: AsyncClient, auth: AuthHeaders) -> None:
    first = (await client.get("/me", headers=auth("alice"))).json()
    second = (await client.get("/me", headers=auth("alice"))).json()
    assert first["id"] == second["id"]
    assert first["email"].startswith("alice-")
    assert first["onboarding"] == {
        "has_profile": False, "fact_count": 0, "has_preferences": False, "complete": False,
    }  # fmt: skip


# --- profile -------------------------------------------------------------------------------
async def test_profile_starts_empty_then_saves(client: AsyncClient, auth: AuthHeaders) -> None:
    empty = (await client.get("/me/profile", headers=auth("alice"))).json()
    assert empty["headline"] is None and empty["updated_at"] is None

    body = {
        "headline": "CS student",
        "graduation_date": "2026-05-31",
        "work_authorization": [{"country": "US", "status": "needs_sponsorship"}],
    }
    saved = await client.put("/me/profile", headers=auth("alice"), json=body)
    assert saved.status_code == 200, saved.text
    again = (await client.get("/me/profile", headers=auth("alice"))).json()
    assert again["headline"] == "CS student"
    assert again["work_authorization"][0]["status"] == "needs_sponsorship"


async def test_profile_rejects_bad_country_code(client: AsyncClient, auth: AuthHeaders) -> None:
    body = {"work_authorization": [{"country": "usa", "status": "citizen"}]}
    assert (await client.put("/me/profile", headers=auth("alice"), json=body)).status_code == 422


# --- facts ---------------------------------------------------------------------------------
async def _fact(client: AsyncClient, who: str, auth: AuthHeaders, **body: Any) -> dict[str, Any]:
    resp = await client.post("/me/facts", headers=auth(who), json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_fact_crud(client: AsyncClient, auth: AuthHeaders) -> None:
    job = await _fact(client, "alice", auth, kind="experience",
                      data={"company": "Acme", "title": "Intern"})  # fmt: skip
    assert job["source"] == "manual" and job["user_verified"] is True
    bullet = await _fact(client, "alice", auth, kind="achievement",
                         data={"text": "Shipped X"}, parent_fact_id=job["id"])  # fmt: skip

    listed = (await client.get("/me/facts", headers=auth("alice"))).json()
    assert {f["id"] for f in listed} == {job["id"], bullet["id"]}
    only_exp = (await client.get("/me/facts?kind=experience", headers=auth("alice"))).json()
    assert [f["id"] for f in only_exp] == [job["id"]]

    new_data = {"data": {"company": "Acme Inc", "title": "Intern"}}
    patched = await client.patch(f"/me/facts/{job['id']}", headers=auth("alice"), json=new_data)
    assert patched.json()["data"]["company"] == "Acme Inc"

    # Deleting the experience removes its bullet too (ON DELETE CASCADE).
    resp = await client.delete(f"/me/facts/{job['id']}", headers=auth("alice"))
    assert resp.status_code == 204
    assert (await client.get("/me/facts", headers=auth("alice"))).json() == []


@pytest.mark.parametrize(
    "body",
    [
        {"kind": "experience", "data": {"company": "Acme"}},  # missing title
        {"kind": "skill", "data": {"name": "Python", "level": "expert"}},  # unknown key
        {"kind": "link", "data": {"label": "github", "url": "not a url"}},
        {"kind": "telepathy", "data": {}},  # unknown kind
    ],
)
async def test_invalid_facts_get_422(
    client: AsyncClient, auth: AuthHeaders, body: dict[str, Any]
) -> None:
    assert (await client.post("/me/facts", headers=auth("alice"), json=body)).status_code == 422


async def test_skills_cannot_have_child_facts(client: AsyncClient, auth: AuthHeaders) -> None:
    skill = await _fact(client, "alice", auth, kind="skill", data={"name": "Python"})
    resp = await client.post("/me/facts", headers=auth("alice"), json={
        "kind": "achievement", "data": {"text": "x"}, "parent_fact_id": skill["id"],
    })  # fmt: skip
    assert resp.status_code == 422


# --- user isolation: the most important tests in this file ----------------------------------
async def test_users_cannot_touch_each_others_facts(client: AsyncClient, auth: AuthHeaders) -> None:
    alices = await _fact(client, "alice", auth, kind="skill", data={"name": "Rust"})
    url = f"/me/facts/{alices['id']}"

    # Bob sees nothing of Alice's, and her fact id is simply "not found" for him.
    assert (await client.get("/me/facts", headers=auth("bob"))).json() == []
    patch = await client.patch(url, headers=auth("bob"), json={"data": {"name": "Hacked"}})
    assert patch.status_code == 404
    assert (await client.delete(url, headers=auth("bob"))).status_code == 404

    # Nor can Bob hang his own fact under Alice's.
    resp = await client.post("/me/facts", headers=auth("bob"), json={
        "kind": "achievement", "data": {"text": "x"}, "parent_fact_id": alices["id"],
    })  # fmt: skip
    assert resp.status_code == 404

    # Alice's fact is untouched.
    mine = (await client.get("/me/facts", headers=auth("alice"))).json()
    assert [f["data"]["name"] for f in mine] == ["Rust"]


async def test_users_have_separate_profiles_and_preferences(
    client: AsyncClient, auth: AuthHeaders
) -> None:
    await client.put("/me/profile", headers=auth("alice"), json={"headline": "Alice's"})
    await client.put("/me/preferences", headers=auth("alice"), json={"unknown_policy": "strict"})
    assert (await client.get("/me/profile", headers=auth("bob"))).json()["headline"] is None
    bob_prefs = (await client.get("/me/preferences", headers=auth("bob"))).json()
    assert bob_prefs["version"] == 0 and bob_prefs["unknown_policy"] == "lenient"


# --- preferences ---------------------------------------------------------------------------
async def test_preferences_default_then_version_on_each_save(
    client: AsyncClient, auth: AuthHeaders
) -> None:
    defaults = (await client.get("/me/preferences", headers=auth("alice"))).json()
    assert defaults["version"] == 0
    assert defaults["scoring_weights"]["skills"] == 0.25

    body = {"hard_constraints": [{"id": "c2", "type": "require_paid", "on_unknown": "fail"}]}
    v1 = (await client.put("/me/preferences", headers=auth("alice"), json=body)).json()
    v2 = (await client.put("/me/preferences", headers=auth("alice"), json=body)).json()
    assert (v1["version"], v2["version"]) == (1, 2)
    assert v2["hard_constraints"][0]["type"] == "require_paid"


@pytest.mark.parametrize(
    "constraints",
    [
        [{"id": "c1", "type": "min_fixed_comp", "amount": 0, "currency": "USD", "period": "month"}],
        [{"id": "c1", "type": "no_such_rule"}],
        [{"id": "c1", "type": "require_paid"}, {"id": "c1", "type": "require_paid"}],  # dup id
    ],
)
async def test_invalid_constraints_get_422(
    client: AsyncClient, auth: AuthHeaders, constraints: list[dict[str, Any]]
) -> None:
    resp = await client.put("/me/preferences", headers=auth("alice"),
                            json={"hard_constraints": constraints})  # fmt: skip
    assert resp.status_code == 422


async def test_preview_counts_jobs_passing_cheap_constraints(
    client: AsyncClient, auth: AuthHeaders, sql: Any
) -> None:
    # Two companies with one active job each; the user excludes one company.
    ids = []
    for n in ("A", "B"):
        result = await sql(
            "WITH c AS (INSERT INTO companies (name, normalized_name) VALUES (:name, :name) "
            "RETURNING id), s AS (INSERT INTO job_sources (kind, company_id) "
            "SELECT 'greenhouse', id FROM c RETURNING id, company_id) "
            "INSERT INTO jobs (company_id, source_id, external_id, url, title) "
            "SELECT company_id, id, '1', 'https://x.test', 'SWE' FROM s RETURNING company_id",
            name=f"Test Co {n}",
        )
        ids.append(str(result.scalar_one()))  # type: ignore[attr-defined]

    body = {
        "hard_constraints": [{"id": "c8", "type": "exclude_companies", "company_ids": [ids[0]]}]
    }
    preview = (
        await client.post("/me/preferences/preview", headers=auth("alice"), json=body)
    ).json()
    assert preview["active_jobs"] >= 2
    assert preview["active_jobs"] - preview["passing"] == 1  # exactly the excluded company's job
    assert preview["approximate"] is True
    # Previewing saves nothing.
    assert (await client.get("/me/preferences", headers=auth("alice"))).json()["version"] == 0


# --- onboarding + account deletion ----------------------------------------------------------
async def test_onboarding_completes_with_profile_fact_and_preferences(
    client: AsyncClient, auth: AuthHeaders
) -> None:
    await client.put("/me/profile", headers=auth("alice"), json={"headline": "hi"})
    await _fact(client, "alice", auth, kind="skill", data={"name": "Go"})
    await client.put("/me/preferences", headers=auth("alice"), json={})
    me = (await client.get("/me", headers=auth("alice"))).json()
    assert me["onboarding"] == {
        "has_profile": True, "fact_count": 1, "has_preferences": True, "complete": True,
    }  # fmt: skip


async def test_delete_me_locks_account_until_restored(
    client: AsyncClient, auth: AuthHeaders, sql: Any
) -> None:
    deleted = await client.delete("/me", headers=auth("alice"))
    assert deleted.status_code == 202
    assert deleted.json()["deletion_scheduled_for"] is not None

    locked = await client.get("/me/profile", headers=auth("alice"))
    assert locked.status_code == 403 and "restore" in locked.json()["detail"]

    restored = await client.post("/me/restore", headers=auth("alice"))
    assert restored.status_code == 200 and restored.json()["deletion_scheduled_for"] is None
    assert (await client.get("/me/profile", headers=auth("alice"))).status_code == 200

    # Both steps are in the audit log.
    result = await sql(
        "SELECT action FROM audit_log WHERE user_id = :uid ORDER BY id",
        uid=restored.json()["id"],
    )
    actions = [row[0] for row in result]  # type: ignore[attr-defined]
    assert actions == ["account.deletion_requested", "account.deletion_cancelled"]
