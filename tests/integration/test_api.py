"""Integration tests for the FastAPI REST, SSE, and OpenAPI contracts."""

import asyncio
import json
import subprocess
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID, uuid4

import httpx2
import pytest
import redis.asyncio as aioredis
from argon2 import PasswordHasher
from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.config import Settings, get_settings
from src.domain.entities.agent_run import AgentRun, AgentRunStatus
from src.domain.entities.card import Card
from src.domain.entities.handoff_report import HandoffReport
from src.domain.entities.plan import Plan, PlanDraftCard, PlanStatus
from src.domain.entities.project import Project
from src.domain.handoff import HandoffPayload, Verdict
from src.infrastructure.db.repositories import (
    SqlAgentRunRepository,
    SqlAuditEventRepository,
    SqlCardRepository,
    SqlHandoffReportRepository,
    SqlPlanRepository,
    SqlProjectRepository,
)
from src.infrastructure.git.worktree_manager import GitWorktreeManager
from src.infrastructure.queue.arq_queue import (
    LOG_STREAM_EOF,
    control_channel,
    log_channel,
    plan_log_channel,
)
from src.interfaces.api.main import create_app

ROOT = Path(__file__).resolve().parents[2]
ADMIN_EMAIL = "admin@kumido.local"
ADMIN_PASSWORD = "correct horse battery staple"
JWT_SECRET = "test-secret-that-is-at-least-32-characters"
COOKIE_NAME = "kumido_session"


def _git(cwd: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return result.stdout


def _redis_url_with_db(url: str, database: int) -> str:
    parts = urlsplit(url)
    host = "127.0.0.1" if parts.hostname in {"localhost", "::1"} else parts.hostname
    netloc = f"{host}:{parts.port}" if parts.port is not None else (host or "")
    return urlunsplit(parts._replace(netloc=netloc, path=f"/{database}"))


@pytest.fixture
async def test_redis_url() -> AsyncIterator[str]:
    url = _redis_url_with_db(get_settings().redis_url, 15)
    client: Redis = aioredis.from_url(url)
    await client.flushdb()
    try:
        yield url
    finally:
        await client.flushdb()
        await client.aclose()


@pytest.fixture(scope="module")
def password_hash() -> str:
    return PasswordHasher().hash(ADMIN_PASSWORD)


@pytest.fixture
def settings(
    password_hash: str,
    test_database_url: str,
    test_redis_url: str,
    tmp_path: Path,
) -> Settings:
    return get_settings().model_copy(
        update={
            "app_env": "test",
            "database_url": test_database_url,
            "redis_url": test_redis_url,
            "configs_dir": ROOT / "configs",
            "workspaces_root": tmp_path / "workspaces",
            "projects_root": tmp_path / "projects",
            "admin_email": ADMIN_EMAIL,
            "admin_password_hash": password_hash,
            "jwt_secret": JWT_SECRET,
            "auth_cookie_name": COOKIE_NAME,
            "auth_cookie_secure": False,
        }
    )


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    application = create_app()
    application.dependency_overrides[get_settings] = lambda: settings
    return application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx2.AsyncClient]:
    async with app.router.lifespan_context(app):
        transport = httpx2.ASGITransport(app=app)
        async with httpx2.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as test_client:
            yield test_client


async def _login(client: httpx2.AsyncClient) -> None:
    response = await client.post(
        "/api/auth/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    assert response.status_code == 200
    assert response.json() == {"email": ADMIN_EMAIL}


async def _seed_project_card(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    column_id: str = "backlog",
    branch_name: str | None = None,
    worktree_path: str | None = None,
    is_blocked: bool = False,
    retry_count: int = 0,
    project_slug: str = "demo",
    repo_url: str = "https://github.com/example/demo.git",
    default_branch: str = "main",
) -> tuple[Project, Card]:
    async with session_factory() as session:
        project = await SqlProjectRepository(session).save(
            Project(
                id=uuid4(),
                name="Demo",
                slug=project_slug,
                repo_url=repo_url,
                default_branch=default_branch,
            )
        )
        card = await SqlCardRepository(session).save(
            Card(
                id=uuid4(),
                project_id=project.id,
                code="KMD-1",
                title="Export report",
                brief="Add CSV export to the reporting endpoint.",
                acceptance_criteria=["Endpoint returns 200"],
                column_id=column_id,
                branch_name=branch_name,
                worktree_path=worktree_path,
                is_blocked=is_blocked,
                retry_count=retry_count,
            )
        )
        await session.commit()
    return project, card


async def _seed_run(
    session_factory: async_sessionmaker[AsyncSession],
    card: Card,
    *,
    status: AgentRunStatus,
    log_text: str = "",
    diff_text: str | None = None,
    exit_code: int | None = None,
    commit_sha: str | None = None,
) -> AgentRun:
    now = datetime.now(UTC)
    run = AgentRun(
        id=uuid4(),
        card_id=card.id,
        role_id="coder",
        model_used="opencode/coder",
        prompt_snapshot="Implement the card.",
        status=status,
        log_text=log_text,
        diff_text=diff_text,
        exit_code=exit_code,
        commit_sha=commit_sha,
        started_at=now,
        finished_at=now if status in {
            AgentRunStatus.COMPLETED,
            AgentRunStatus.FAILED,
            AgentRunStatus.CANCELLED,
        } else None,
    )
    async with session_factory() as session:
        saved = await SqlAgentRunRepository(session).save(run)
        await session.commit()
    return saved


async def _seed_plan(
    session_factory: async_sessionmaker[AsyncSession],
    project_id: UUID,
    *,
    prompt: str = "Add CSV export.",
    status: PlanStatus = PlanStatus.DRAFTING,
    summary: str = "",
    draft_cards: list[PlanDraftCard] | None = None,
    revision_count: int = 0,
    feedback_history: list[str] | None = None,
    log_text: str = "",
    error_message: str | None = None,
) -> Plan:
    async with session_factory() as session:
        saved = await SqlPlanRepository(session).save(
            Plan(
                id=uuid4(),
                project_id=project_id,
                prompt=prompt,
                status=status,
                summary=summary,
                draft_cards=list(draft_cards or []),
                revision_count=revision_count,
                feedback_history=list(feedback_history or []),
                log_text=log_text,
                error_message=error_message,
            )
        )
        await session.commit()
    return saved


async def _wait_until[T](
    probe: Callable[[], Awaitable[T | None]],
    *,
    max_wait_seconds: float = 5.0,
    interval: float = 0.05,
) -> T:
    deadline = time.monotonic() + max_wait_seconds
    while time.monotonic() < deadline:
        value = await probe()
        if value is not None:
            return value
        await asyncio.sleep(interval)
    raise AssertionError(f"Condition not met within {max_wait_seconds} seconds")


async def _has_subscriber(redis: Redis, channel: str) -> bool | None:
    result = await redis.pubsub_numsub(channel)
    return True if result and result[0][1] > 0 else None


def _parse_sse(body: str) -> list[tuple[str | None, str]]:
    events: list[tuple[str | None, str]] = []
    normalized = body.replace("\r\n", "\n").replace("\r", "\n")
    for block in normalized.split("\n\n"):
        if not block.strip():
            continue
        event_name: str | None = None
        data_lines: list[str] = []
        for line in block.split("\n"):
            if line.startswith(":") or not line:
                continue
            field, _, value = line.partition(":")
            if value.startswith(" "):
                value = value[1:]
            if field == "event":
                event_name = value
            elif field == "data":
                data_lines.append(value)
        if event_name is not None or data_lines:
            events.append((event_name, "\n".join(data_lines)))
    return events


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/api/projects", None),
        ("POST", "/api/projects", {}),
        ("GET", "/api/projects/directories", None),
        ("POST", "/api/projects/directories/init-git", {"path": "demo"}),
        ("GET", f"/api/projects/{uuid4()}", None),
        ("GET", f"/api/projects/{uuid4()}/workflow", None),
        ("GET", f"/api/cards?project_id={uuid4()}", None),
        ("POST", "/api/cards", {}),
        ("GET", f"/api/cards/{uuid4()}", None),
        ("POST", f"/api/cards/{uuid4()}/move", {"column_id": "done"}),
        ("GET", f"/api/cards/{uuid4()}/diff", None),
        ("POST", f"/api/cards/{uuid4()}/approve", None),
        ("POST", f"/api/runs/{uuid4()}/cancel", None),
        ("GET", f"/api/runs/{uuid4()}/stream", None),
        ("GET", f"/api/projects/{uuid4()}/plans", None),
        ("POST", f"/api/projects/{uuid4()}/plans", {"prompt": "Add CSV export"}),
        ("GET", f"/api/plans/{uuid4()}", None),
        ("GET", f"/api/plans/{uuid4()}/events", None),
        ("PATCH", f"/api/plans/{uuid4()}", {"draft_cards": []}),
        ("POST", f"/api/plans/{uuid4()}/revise", {"feedback": "Change"}),
        ("POST", f"/api/plans/{uuid4()}/approve", None),
        ("POST", f"/api/plans/{uuid4()}/discard", None),
    ],
)
async def test_business_endpoints_require_admin(
    client: httpx2.AsyncClient,
    method: str,
    path: str,
    body: dict[str, str] | None,
) -> None:
    response = await client.request(method, path, json=body)

    assert response.status_code == 401
    assert response.json() == {"detail": "Not authenticated"}


async def test_project_card_move_diff_approve_flow(
    client: httpx2.AsyncClient,
    app: FastAPI,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    await _login(client)

    project_response = await client.post(
        "/api/projects",
        json={
            "name": "Demo",
            "slug": "demo",
            "repo_url": "https://github.com/example/demo.git",
        },
    )
    assert project_response.status_code == 201
    project = project_response.json()
    project_id = project["id"]
    assert project["slug"] == "demo"
    assert project["card_prefix"] == "KMD"
    assert project["workflow_name"] == "engineering"

    listed = await client.get("/api/projects")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [project_id]

    fetched = await client.get(f"/api/projects/{project_id}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Demo"

    workflow_response = await client.get(f"/api/projects/{project_id}/workflow")
    assert workflow_response.status_code == 200
    workflow = workflow_response.json()
    assert workflow["name"] == "engineering"
    assert workflow["initial_column"] == "backlog"
    assert workflow["max_retries"] == 2
    columns = {column["id"]: column for column in workflow["columns"]}
    assert list(columns) == [
        "backlog",
        "coding",
        "qa_review",
        "ready_to_approve",
        "blocked",
        "done",
    ]
    assert columns["backlog"]["transitions"]["manual"] == ["coding"]
    assert columns["coding"]["agent"] == "coder"
    assert columns["coding"]["mode"] == "agent"
    assert columns["qa_review"]["transitions"]["on_fail"] == "coding"
    assert columns["done"]["terminal"] is True

    card_response = await client.post(
        "/api/cards",
        json={
            "project_id": project_id,
            "title": "Export report",
            "brief": "Add CSV export to the reporting endpoint.",
            "acceptance_criteria": ["Returns CSV", "Handles empty data"],
        },
    )
    assert card_response.status_code == 201
    card = card_response.json()
    card_id = card["id"]
    assert card["code"] == "KMD-1"
    assert card["column_id"] == "backlog"
    assert card["acceptance_criteria"] == ["Returns CSV", "Handles empty data"]

    card_list = await client.get("/api/cards", params={"project_id": project_id})
    assert card_list.status_code == 200
    assert len(card_list.json()) == 1
    assert card_list.json()[0]["id"] == card_id
    assert card_list.json()[0]["latest_run"] is None

    detail = await client.get(f"/api/cards/{card_id}")
    assert detail.status_code == 200
    detail_body = detail.json()
    assert detail_body["runs"] == []
    assert detail_body["handoffs"] == []
    assert detail_body["latest_run"] is None

    empty_diff = await client.get(f"/api/cards/{card_id}/diff")
    assert empty_diff.status_code == 200
    assert empty_diff.json() == {
        "card_id": card_id,
        "run_id": None,
        "role_id": None,
        "commit_sha": None,
        "diff_text": "",
    }

    moved = await client.post(
        f"/api/cards/{card_id}/move",
        json={"column_id": "coding"},
    )
    assert moved.status_code == 200
    assert moved.json()["column_id"] == "coding"

    queued = await app.state.api.redis.queued_jobs()
    assert any(
        job.function == "execute_agent_run"
        and tuple(job.args) == (card_id, "coder")
        for job in queued
    )

    invalid_move = await client.post(
        f"/api/cards/{card_id}/move",
        json={"column_id": "done"},
    )
    assert invalid_move.status_code == 409

    invalid_input = await client.post(
        "/api/cards",
        json={"project_id": project_id, "title": "   ", "brief": "Missing title"},
    )
    assert invalid_input.status_code == 422
    assert "title" in invalid_input.json()["detail"].lower()

    missing_project = await client.post(
        "/api/cards",
        json={"project_id": str(uuid4()), "title": "X", "brief": "Y"},
    )
    assert missing_project.status_code == 404

    run = await _seed_run(
        session_factory,
        Card(
            id=UUID(card_id),
            project_id=UUID(project_id),
            code="KMD-1",
            title="Export report",
            brief="Add CSV export.",
            column_id="coding",
        ),
        status=AgentRunStatus.COMPLETED,
        log_text="implemented export\n",
        diff_text="diff --git a/export.py b/export.py\n+def export():\n",
        exit_code=0,
        commit_sha="abc123",
    )
    handoff_payload = HandoffPayload(
        role="coder",
        verdict=Verdict.PASS,
        summary="Implemented CSV export.",
        changed_files=["export.py"],
        commands_run=["pytest"],
    )
    async with session_factory() as session:
        cards = SqlCardRepository(session)
        stored_card = await cards.get_by_id(UUID(card_id))
        assert stored_card is not None
        stored_card.column_id = "ready_to_approve"
        stored_card.branch_name = "kumido/kmd-1"
        stored_card.worktree_path = "/workspaces/demo/worktrees/kmd-1"
        await cards.save(stored_card)
        await SqlHandoffReportRepository(session).save(
            HandoffReport(
                id=uuid4(),
                run_id=run.id,
                card_id=stored_card.id,
                role_id="coder",
                verdict=Verdict.PASS,
                payload=handoff_payload,
            )
        )
        await session.commit()

    detail = await client.get(f"/api/cards/{card_id}")
    assert detail.status_code == 200
    detail_body = detail.json()
    assert detail_body["column_id"] == "ready_to_approve"
    assert detail_body["branch_name"] == "kumido/kmd-1"
    assert detail_body["latest_run"]["id"] == str(run.id)
    assert detail_body["latest_run"]["status"] == "COMPLETED"
    assert detail_body["runs"][0]["diff_text"] == run.diff_text
    assert detail_body["runs"][0]["exit_code"] == 0
    assert detail_body["handoffs"][0]["run_id"] == str(run.id)
    assert detail_body["handoffs"][0]["verdict"] == "PASS"
    assert detail_body["handoffs"][0]["payload"]["summary"] == "Implemented CSV export."

    diff_response = await client.get(f"/api/cards/{card_id}/diff")
    assert diff_response.status_code == 200
    assert diff_response.json() == {
        "card_id": card_id,
        "run_id": str(run.id),
        "role_id": "coder",
        "commit_sha": "abc123",
        "diff_text": run.diff_text,
    }

    approved = await client.post(f"/api/cards/{card_id}/approve")
    assert approved.status_code == 200
    assert approved.json()["column_id"] == "done"

    queued = await app.state.api.redis.queued_jobs()
    assert any(
        job.function == "cleanup_card_worktree"
        and tuple(job.args) == (card_id, True)
        for job in queued
    )

    approvable_again = await client.post(f"/api/cards/{card_id}/approve")
    assert approvable_again.status_code == 409

    async with session_factory() as session:
        audits = await SqlAuditEventRepository(session).list_by_card(UUID(card_id))
    event_types = {event.event_type for event in audits}
    assert {"card.created", "card.moved", "card.approved"} <= event_types


async def test_project_directory_endpoints_and_local_project_creation(
    client: httpx2.AsyncClient,
    settings: Settings,
    tmp_path: Path,
) -> None:
    await _login(client)

    empty = await client.get("/api/projects/directories")
    assert empty.status_code == 200
    assert empty.json() == []

    projects_root = settings.projects_root
    projects_root.mkdir(parents=True)
    folder = projects_root / "field-app"
    folder.mkdir()
    (folder / "README.md").write_text("field\n", encoding="utf-8")
    (projects_root / ".hidden").mkdir()
    (projects_root / "node_modules").mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()

    listed = await client.get("/api/projects/directories")
    assert listed.status_code == 200
    assert listed.json() == [
        {
            "name": "field-app",
            "path": "field-app",
            "is_git_repo": False,
            "default_branch": None,
            "has_commits": False,
            "is_dirty": False,
        }
    ]

    not_ready = await client.post(
        "/api/projects",
        json={
            "name": "Field App",
            "slug": "field-app",
            "repo_url": "field-app",
        },
    )
    assert not_ready.status_code == 422
    assert "not a Git repository" in not_ready.json()["detail"]

    traversal = await client.post(
        "/api/projects/directories/init-git",
        json={"path": "../outside"},
    )
    assert traversal.status_code == 400
    absolute_traversal = await client.post(
        "/api/projects/directories/init-git",
        json={"path": str(outside)},
    )
    assert absolute_traversal.status_code == 400
    traversal_project = await client.post(
        "/api/projects",
        json={"name": "Bad", "slug": "bad", "repo_url": "../outside"},
    )
    assert traversal_project.status_code == 400

    initialized = await client.post(
        "/api/projects/directories/init-git",
        json={"path": "field-app"},
    )
    assert initialized.status_code == 200
    initialized_body = initialized.json()
    assert initialized_body["name"] == "field-app"
    assert initialized_body["path"] == "field-app"
    assert initialized_body["is_git_repo"] is True
    assert initialized_body["default_branch"] == "main"
    assert initialized_body["has_commits"] is True
    assert initialized_body["is_dirty"] is False

    listed_after = await client.get("/api/projects/directories")
    assert listed_after.status_code == 200
    assert listed_after.json() == [initialized_body]

    created = await client.post(
        "/api/projects",
        json={
            "name": "Field App",
            "slug": "field-app",
            "repo_url": "field-app",
            "default_branch": "main",
        },
    )
    assert created.status_code == 201
    assert created.json()["repo_url"] == "field-app"


async def test_merge_approval_merges_local_branch_and_rejects_dirty_tree(
    client: httpx2.AsyncClient,
    app: FastAPI,
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    await _login(client)
    repo = settings.projects_root / "local-demo"
    repo.mkdir(parents=True)
    (repo / "README.md").write_text("base\n", encoding="utf-8")
    initialized = await client.post(
        "/api/projects/directories/init-git",
        json={"path": "local-demo"},
    )
    assert initialized.status_code == 200

    manager = GitWorktreeManager(settings.workspaces_root, settings.projects_root)
    await manager.ensure_repo("local-demo", "local-demo", default_branch="main")
    info = await manager.create_worktree("local-demo", "KMD-1", base_branch="main")
    (info.worktree_path / "README.md").write_text("base\nfeature\n", encoding="utf-8")
    _git(
        info.worktree_path,
        "-c",
        "user.name=Kumido Test",
        "-c",
        "user.email=test@kumido.local",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-am",
        "add feature",
    )
    project, card = await _seed_project_card(
        session_factory,
        column_id="ready_to_approve",
        branch_name=info.branch_name,
        worktree_path=str(info.worktree_path),
        project_slug="local-demo",
        repo_url="local-demo",
    )

    (repo / "README.md").write_text("base\ndirty\n", encoding="utf-8")
    dirty = await client.post(
        f"/api/cards/{card.id}/approve",
        json={"mode": "merge"},
    )
    assert dirty.status_code == 409
    assert "uncommitted changes" in dirty.json()["detail"]
    detail = await client.get(f"/api/cards/{card.id}")
    assert detail.status_code == 200
    assert detail.json()["column_id"] == "ready_to_approve"
    queued = await app.state.api.redis.queued_jobs()
    assert not any(job.function == "cleanup_card_worktree" for job in queued)

    (repo / "README.md").write_text("base\n", encoding="utf-8")
    merged = await client.post(
        f"/api/cards/{card.id}/approve",
        json={"mode": "merge"},
    )
    assert merged.status_code == 200
    assert merged.json()["column_id"] == "done"
    assert _git(repo, "branch", "--show-current").strip() == "main"
    assert "feature" in (repo / "README.md").read_text(encoding="utf-8")
    queued = await app.state.api.redis.queued_jobs()
    assert any(
        job.function == "cleanup_card_worktree"
        and tuple(job.args) == (str(card.id), False)
        for job in queued
    )
    async with session_factory() as session:
        audits = await SqlAuditEventRepository(session).list_by_card(card.id)
    approved_events = [event for event in audits if event.event_type == "card.approved"]
    assert len(approved_events) == 1
    assert approved_events[0].metadata["mode"] == "merge"
    assert project.slug == "local-demo"


@pytest.mark.parametrize(
    ("target_column", "expected_role"),
    [
        ("backlog", None),
        ("qa_review", "qa"),
    ],
)
async def test_blocked_card_recovery_move_is_accepted(
    client: httpx2.AsyncClient,
    app: FastAPI,
    session_factory: async_sessionmaker[AsyncSession],
    target_column: str,
    expected_role: str | None,
) -> None:
    await _login(client)
    _, card = await _seed_project_card(
        session_factory,
        column_id="blocked",
        is_blocked=True,
        retry_count=2,
    )

    response = await client.post(
        f"/api/cards/{card.id}/move",
        json={"column_id": target_column},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["column_id"] == target_column
    assert body["is_blocked"] is False
    assert body["retry_count"] == 0

    queued = await app.state.api.redis.queued_jobs()
    if expected_role is None:
        assert not any(job.function == "execute_agent_run" for job in queued)
    else:
        assert any(
            job.function == "execute_agent_run"
            and tuple(job.args) == (str(card.id), expected_role)
            for job in queued
        )


async def test_not_found_and_validation_error_mappings(
    client: httpx2.AsyncClient,
) -> None:
    await _login(client)
    missing_id = uuid4()

    assert (await client.get(f"/api/projects/{missing_id}")).status_code == 404
    assert (await client.get(f"/api/projects/{missing_id}/workflow")).status_code == 404
    assert (await client.get(f"/api/cards/{missing_id}")).status_code == 404
    assert (await client.get(f"/api/cards/{missing_id}/diff")).status_code == 404
    assert (
        await client.post(f"/api/cards/{missing_id}/approve")
    ).status_code == 404
    assert (
        await client.post(
            f"/api/cards/{missing_id}/move",
            json={"column_id": "coding"},
        )
    ).status_code == 404
    assert (await client.post(f"/api/runs/{missing_id}/cancel")).status_code == 404
    assert (await client.get(f"/api/runs/{missing_id}/stream")).status_code == 404
    assert (await client.get(f"/api/plans/{missing_id}")).status_code == 404
    assert (await client.get(f"/api/plans/{missing_id}/events")).status_code == 404
    assert (
        await client.patch(
            f"/api/plans/{missing_id}",
            json={"draft_cards": []},
        )
    ).status_code == 404
    assert (
        await client.post(
            f"/api/plans/{missing_id}/revise",
            json={"feedback": "Change course"},
        )
    ).status_code == 404
    assert (await client.post(f"/api/plans/{missing_id}/approve")).status_code == 404
    assert (await client.post(f"/api/plans/{missing_id}/discard")).status_code == 404
    assert (
        await client.post(
            "/api/projects",
            json={"name": "  ", "slug": "demo", "repo_url": "repo"},
        )
    ).status_code == 422


async def test_cancel_run_publishes_control_signal_and_audits(
    client: httpx2.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    test_redis_url: str,
) -> None:
    await _login(client)
    _, card = await _seed_project_card(session_factory, column_id="coding")
    run = await _seed_run(session_factory, card, status=AgentRunStatus.RUNNING)

    redis_client: Redis = aioredis.from_url(test_redis_url, decode_responses=True)
    pubsub = redis_client.pubsub()
    channel = control_channel(run.id)
    await pubsub.subscribe(channel)
    confirmation = await pubsub.get_message(
        ignore_subscribe_messages=False,
        timeout=2,
    )
    assert confirmation is not None
    assert confirmation["type"] == "subscribe"
    try:
        cancelled = await client.post(f"/api/runs/{run.id}/cancel")
        assert cancelled.status_code == 200
        assert cancelled.json()["id"] == str(run.id)
        assert cancelled.json()["status"] == "RUNNING"

        message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=2)
        assert message is not None
        assert message["data"] == "cancel"
    finally:
        await pubsub.unsubscribe(channel)
        await pubsub.aclose()
        await redis_client.aclose()

    async with session_factory() as session:
        runs = SqlAgentRunRepository(session)
        stored = await runs.get_by_id(run.id)
        assert stored is not None
        stored.status = AgentRunStatus.COMPLETED
        stored.exit_code = 0
        await runs.save(stored)
        await session.commit()
        audits = await SqlAuditEventRepository(session).list_by_card(card.id)
    assert any(
        event.event_type == "run.cancel_requested"
        and event.actor == "human"
        and event.metadata["run_id"] == str(run.id)
        for event in audits
    )

    not_cancellable = await client.post(f"/api/runs/{run.id}/cancel")
    assert not_cancellable.status_code == 409


@pytest.mark.parametrize(
    ("status", "exit_code"),
    [
        (AgentRunStatus.COMPLETED, 0),
        (AgentRunStatus.FAILED, -1),
        (AgentRunStatus.CANCELLED, -1),
    ],
)
async def test_sse_replays_terminal_run_history_then_closes(
    client: httpx2.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    status: AgentRunStatus,
    exit_code: int,
) -> None:
    await _login(client)
    _, card = await _seed_project_card(session_factory, column_id="coding")
    run = await _seed_run(
        session_factory,
        card,
        status=status,
        log_text="alpha\nbeta with colon: yes\n",
        exit_code=exit_code,
    )

    response = await asyncio.wait_for(
        client.get(f"/api/runs/{run.id}/stream"),
        timeout=5,
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = _parse_sse(response.text)
    assert events[:2] == [
        ("log", "alpha"),
        ("log", "beta with colon: yes"),
    ]
    assert events[-1][0] == "status"
    status_payload = json.loads(events[-1][1])
    assert status_payload == {
        "run_id": str(run.id),
        "status": status.value,
        "exit_code": exit_code,
    }
    assert len(events) == 3


async def test_sse_streams_live_pubsub_logs_and_closes_on_eof(
    client: httpx2.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    test_redis_url: str,
) -> None:
    await _login(client)
    _, card = await _seed_project_card(session_factory, column_id="coding")
    run = await _seed_run(
        session_factory,
        card,
        status=AgentRunStatus.RUNNING,
        log_text="historical line\n",
    )
    redis_client: Redis = aioredis.from_url(test_redis_url, decode_responses=True)
    channel = log_channel(run.id)
    stream_task = asyncio.create_task(client.get(f"/api/runs/{run.id}/stream"))
    try:
        await _wait_until(
            lambda: _has_subscriber(redis_client, channel),
            max_wait_seconds=5.0,
        )
        await asyncio.sleep(0.25)
        await redis_client.publish(channel, "live line")
        await asyncio.sleep(0.1)

        async with session_factory() as session:
            runs = SqlAgentRunRepository(session)
            stored = await runs.get_by_id(run.id)
            assert stored is not None
            stored.status = AgentRunStatus.COMPLETED
            stored.exit_code = 0
            stored.finished_at = datetime.now(UTC)
            await runs.save(stored)
            await session.commit()
        await redis_client.publish(channel, LOG_STREAM_EOF)

        response = await asyncio.wait_for(stream_task, timeout=5)
    finally:
        if not stream_task.done():
            stream_task.cancel()
            with suppress(asyncio.CancelledError):
                await stream_task
        await redis_client.aclose()

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = _parse_sse(response.text)
    assert ("log", "historical line") in events
    assert ("log", "live line") in events
    assert events[-1][0] == "status"
    status_payload = json.loads(events[-1][1])
    assert status_payload == {
        "run_id": str(run.id),
        "status": "COMPLETED",
        "exit_code": 0,
    }


async def test_sse_status_poll_closes_active_run_without_eof(
    client: httpx2.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    test_redis_url: str,
) -> None:
    await _login(client)
    _, card = await _seed_project_card(session_factory, column_id="coding")
    run = await _seed_run(
        session_factory,
        card,
        status=AgentRunStatus.RUNNING,
        log_text="historical line\n",
    )
    redis_client: Redis = aioredis.from_url(test_redis_url, decode_responses=True)
    channel = log_channel(run.id)
    stream_task = asyncio.create_task(client.get(f"/api/runs/{run.id}/stream"))
    try:
        await _wait_until(
            lambda: _has_subscriber(redis_client, channel),
            max_wait_seconds=5.0,
        )
        await asyncio.sleep(0.25)
        async with session_factory() as session:
            runs = SqlAgentRunRepository(session)
            stored = await runs.get_by_id(run.id)
            assert stored is not None
            stored.status = AgentRunStatus.FAILED
            stored.exit_code = -1
            stored.finished_at = datetime.now(UTC)
            await runs.save(stored)
            await session.commit()

        response = await asyncio.wait_for(stream_task, timeout=7)
    finally:
        if not stream_task.done():
            stream_task.cancel()
            with suppress(asyncio.CancelledError):
                await stream_task
        await redis_client.aclose()

    assert response.status_code == 200
    events = _parse_sse(response.text)
    assert events[0] == ("log", "historical line")
    assert events[-1][0] == "status"
    assert json.loads(events[-1][1]) == {
        "run_id": str(run.id),
        "status": "FAILED",
        "exit_code": -1,
    }


async def test_openapi_schema_documents_all_api_endpoints(
    client: httpx2.AsyncClient,
) -> None:
    response = await client.get("/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    paths = schema["paths"]
    expected_paths = {
        "/health",
        "/api/auth/login",
        "/api/auth/logout",
        "/api/auth/me",
        "/api/projects",
        "/api/projects/directories",
        "/api/projects/directories/init-git",
        "/api/projects/{project_id}",
        "/api/projects/{project_id}/workflow",
        "/api/cards",
        "/api/cards/{card_id}",
        "/api/cards/{card_id}/move",
        "/api/cards/{card_id}/diff",
        "/api/cards/{card_id}/approve",
        "/api/runs/{run_id}/cancel",
        "/api/runs/{run_id}/stream",
        "/api/projects/{project_id}/plans",
        "/api/plans/{plan_id}",
        "/api/plans/{plan_id}/events",
        "/api/plans/{plan_id}/revise",
        "/api/plans/{plan_id}/approve",
        "/api/plans/{plan_id}/discard",
    }
    assert expected_paths <= set(paths)
    assert {"get", "post"} <= set(paths["/api/projects"])
    assert {"post"} <= set(paths["/api/cards"])
    assert "get" in paths["/api/cards/{card_id}"]
    assert "get" in paths["/api/runs/{run_id}/stream"]
    assert {"get", "post"} <= set(paths["/api/projects/{project_id}/plans"])
    assert {"get", "patch"} <= set(paths["/api/plans/{plan_id}"])
    assert "post" in paths["/api/plans/{plan_id}/revise"]
    assert "post" in paths["/api/plans/{plan_id}/approve"]
    assert "post" in paths["/api/plans/{plan_id}/discard"]

    cards_get = paths["/api/cards"]["get"]
    list_parameters = {parameter["name"]: parameter for parameter in cards_get["parameters"]}
    assert list_parameters["project_id"]["required"] is True
    assert list_parameters["project_id"]["schema"]["type"] == "string"

    stream_get = paths["/api/runs/{run_id}/stream"]["get"]
    assert "text/event-stream" in stream_get["responses"]["200"]["content"]
    plan_stream_get = paths["/api/plans/{plan_id}/events"]["get"]
    assert "text/event-stream" in plan_stream_get["responses"]["200"]["content"]

    schemas = schema["components"]["schemas"]
    for schema_name in (
        "ProjectResponse",
        "WorkflowResponse",
        "CardDetailResponse",
        "CardDiffResponse",
        "AgentRunResponse",
        "CardResponse",
        "PlanResponse",
        "PlanDraftCardResponse",
    ):
        assert schema_name in schemas


async def test_planner_endpoints_create_edit_revise_approve_and_discard(
    client: httpx2.AsyncClient,
    app: FastAPI,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    await _login(client)
    project_response = await client.post(
        "/api/projects",
        json={
            "name": "Demo",
            "slug": "demo",
            "repo_url": "https://github.com/example/demo.git",
        },
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["id"]

    assert (
        await client.post(
            f"/api/projects/{project_id}/plans",
            json={"prompt": "   "},
        )
    ).status_code == 422
    assert (
        await client.post(
            f"/api/projects/{uuid4()}/plans",
            json={"prompt": "Add CSV export"},
        )
    ).status_code == 404
    assert (await client.get(f"/api/projects/{uuid4()}/plans")).status_code == 404

    created_response = await client.post(
        f"/api/projects/{project_id}/plans",
        json={"prompt": "  Add CSV export  "},
    )
    assert created_response.status_code == 201
    created = created_response.json()
    plan_id = created["id"]
    assert created["project_id"] == project_id
    assert created["prompt"] == "Add CSV export"
    assert created["status"] == "DRAFTING"
    assert created["summary"] == ""
    assert created["draft_cards"] == []
    assert created["revision_count"] == 0
    assert created["feedback_history"] == []
    assert created["log_text"] == ""
    assert created["error_message"] is None
    queued = await app.state.api.redis.queued_jobs()
    assert (
        sum(
            job.function == "run_planner" and tuple(job.args) == (plan_id,)
            for job in queued
        )
        == 1
    )

    listed = await client.get(f"/api/projects/{project_id}/plans")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [plan_id]
    fetched = await client.get(f"/api/plans/{plan_id}")
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "DRAFTING"

    early_patch = await client.patch(
        f"/api/plans/{plan_id}",
        json={"draft_cards": []},
    )
    assert early_patch.status_code == 409
    early_revise = await client.post(
        f"/api/plans/{plan_id}/revise",
        json={"feedback": "Change"},
    )
    assert early_revise.status_code == 409
    assert (await client.post(f"/api/plans/{plan_id}/approve")).status_code == 409
    assert (await client.post(f"/api/plans/{plan_id}/discard")).status_code == 409

    first_id = uuid4()
    second_id = uuid4()
    async with session_factory() as session:
        plans = SqlPlanRepository(session)
        stored = await plans.get_by_id(UUID(plan_id))
        assert stored is not None
        stored.status = PlanStatus.READY_FOR_REVIEW
        stored.summary = "Generated approach"
        stored.log_text = "read files\nwrote plan\n"
        stored.draft_cards = [
            PlanDraftCard(
                id=second_id,
                title="Second",
                brief="Second brief.",
                order=2,
            ),
            PlanDraftCard(
                id=first_id,
                title="First",
                brief="First brief.",
                order=1,
            ),
        ]
        await plans.save(stored)
        await session.commit()

    ready = await client.get(f"/api/plans/{plan_id}")
    assert ready.status_code == 200
    ready_body = ready.json()
    assert ready_body["status"] == "READY_FOR_REVIEW"
    assert ready_body["summary"] == "Generated approach"
    assert ready_body["log_text"] == "read files\nwrote plan\n"

    invalid_patch = await client.patch(
        f"/api/plans/{plan_id}",
        json={"draft_cards": [{"title": "   ", "brief": "Brief."}]},
    )
    assert invalid_patch.status_code == 422

    patched_response = await client.patch(
        f"/api/plans/{plan_id}",
        json={
            "draft_cards": [
                {
                    "id": str(second_id),
                    "title": "  Second edited  ",
                    "brief": "  Second brief edited.  ",
                    "acceptance_criteria": ["Zero rows returns header", " "],
                    "target_files": ["src/export.py", ""],
                    "selected": True,
                    "order": 3,
                },
                {
                    "title": "First new",
                    "brief": "First brief new.",
                    "acceptance_criteria": ["Endpoint returns 200"],
                    "target_files": ["src/api.py"],
                    "selected": False,
                    "order": 1,
                },
                {
                    "title": "Added third",
                    "brief": "Added brief.",
                    "selected": True,
                    "order": 5,
                },
            ]
        },
    )
    assert patched_response.status_code == 200
    patched = patched_response.json()
    assert [(card["title"], card["order"]) for card in patched["draft_cards"]] == [
        ("Second edited", 1),
        ("First new", 2),
        ("Added third", 3),
    ]
    assert patched["draft_cards"][0]["id"] == str(second_id)
    assert patched["draft_cards"][0]["brief"] == "Second brief edited."
    assert patched["draft_cards"][0]["acceptance_criteria"] == [
        "Zero rows returns header"
    ]
    assert patched["draft_cards"][0]["target_files"] == ["src/export.py"]
    assert patched["draft_cards"][1]["selected"] is False
    assert UUID(patched["draft_cards"][2]["id"])

    blank_feedback = await client.post(
        f"/api/plans/{plan_id}/revise",
        json={"feedback": "   "},
    )
    assert blank_feedback.status_code == 422

    revised_response = await client.post(
        f"/api/plans/{plan_id}/revise",
        json={"feedback": "  Keep the JSON output unchanged.  "},
    )
    assert revised_response.status_code == 200
    revised = revised_response.json()
    assert revised["status"] == "DRAFTING"
    assert revised["revision_count"] == 1
    assert revised["feedback_history"] == ["Keep the JSON output unchanged."]
    assert revised["log_text"] == ""
    assert revised["draft_cards"][0]["title"] == "Second edited"
    queued = await app.state.api.redis.queued_jobs()
    assert (
        sum(
            job.function == "run_planner" and tuple(job.args) == (plan_id,)
            for job in queued
        )
        == 2
    )
    assert (await client.post(f"/api/plans/{plan_id}/approve")).status_code == 409

    async with session_factory() as session:
        plans = SqlPlanRepository(session)
        stored = await plans.get_by_id(UUID(plan_id))
        assert stored is not None
        stored.status = PlanStatus.READY_FOR_REVIEW
        stored.summary = "Revised approach"
        stored.draft_cards = [
            PlanDraftCard(
                id=uuid4(),
                title="Second task",
                brief="Second brief.",
                order=2,
                selected=True,
            ),
            PlanDraftCard(
                id=uuid4(),
                title="Skipped task",
                brief="Skipped brief.",
                order=3,
                selected=False,
            ),
            PlanDraftCard(
                id=uuid4(),
                title="First task",
                brief="First brief.",
                order=1,
                selected=True,
                acceptance_criteria=["Works"],
                target_files=["src/first.py"],
            ),
        ]
        await plans.save(stored)
        await session.commit()

    approved_response = await client.post(f"/api/plans/{plan_id}/approve")
    assert approved_response.status_code == 200
    created_cards = approved_response.json()
    assert [card["code"] for card in created_cards] == ["KMD-1", "KMD-2"]
    assert [card["title"] for card in created_cards] == ["First task", "Second task"]
    assert all(card["column_id"] == "backlog" for card in created_cards)
    assert all(card["plan_id"] == plan_id for card in created_cards)
    assert created_cards[0]["acceptance_criteria"] == ["Works"]
    assert created_cards[0]["brief"] == "First brief."

    cards_list = await client.get("/api/cards", params={"project_id": project_id})
    assert cards_list.status_code == 200
    assert [card["code"] for card in cards_list.json()] == ["KMD-1", "KMD-2"]
    assert [card["plan_id"] for card in cards_list.json()] == [plan_id, plan_id]
    approved_plan = await client.get(f"/api/plans/{plan_id}")
    assert approved_plan.status_code == 200
    assert approved_plan.json()["status"] == "APPROVED"

    assert (await client.post(f"/api/plans/{plan_id}/approve")).status_code == 409
    assert (await client.post(f"/api/plans/{plan_id}/discard")).status_code == 409
    cards_after_resubmit = await client.get(
        "/api/cards",
        params={"project_id": project_id},
    )
    assert len(cards_after_resubmit.json()) == 2

    empty_selection = await _seed_plan(
        session_factory,
        UUID(project_id),
        status=PlanStatus.READY_FOR_REVIEW,
        summary="Nothing selected",
        draft_cards=[
            PlanDraftCard(
                id=uuid4(),
                title="Skipped",
                brief="Skipped brief.",
                selected=False,
                order=1,
            )
        ],
    )
    no_selection = await client.post(f"/api/plans/{empty_selection.id}/approve")
    assert no_selection.status_code == 400
    assert "Select at least one" in no_selection.json()["detail"]

    discardable = await _seed_plan(
        session_factory,
        UUID(project_id),
        status=PlanStatus.READY_FOR_REVIEW,
        summary="Discard me",
    )
    discarded_response = await client.post(f"/api/plans/{discardable.id}/discard")
    assert discarded_response.status_code == 200
    assert discarded_response.json()["status"] == "DISCARDED"
    discarded_again = await client.post(f"/api/plans/{discardable.id}/discard")
    assert discarded_again.status_code == 200
    assert discarded_again.json()["status"] == "DISCARDED"
    assert len(
        (await client.get("/api/cards", params={"project_id": project_id})).json()
    ) == 2


@pytest.mark.parametrize(
    ("status", "error_message"),
    [
        (PlanStatus.READY_FOR_REVIEW, None),
        (PlanStatus.FAILED, "Planner timed out"),
    ],
)
async def test_plan_sse_replays_terminal_plan_history_then_closes(
    client: httpx2.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    status: PlanStatus,
    error_message: str | None,
) -> None:
    await _login(client)
    project, _ = await _seed_project_card(session_factory)
    plan = await _seed_plan(
        session_factory,
        project.id,
        status=status,
        log_text="alpha\nbeta with colon: yes\n",
        error_message=error_message,
    )

    response = await asyncio.wait_for(
        client.get(f"/api/plans/{plan.id}/events"),
        timeout=5,
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = _parse_sse(response.text)
    assert events[:2] == [("log", "alpha"), ("log", "beta with colon: yes")]
    assert events[-1][0] == "status"
    assert json.loads(events[-1][1]) == {
        "plan_id": str(plan.id),
        "status": status.value,
    }
    assert len(events) == 3


async def test_plan_sse_streams_live_pubsub_logs_and_closes_on_eof(
    client: httpx2.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    test_redis_url: str,
) -> None:
    await _login(client)
    project, _ = await _seed_project_card(session_factory)
    plan = await _seed_plan(
        session_factory,
        project.id,
        status=PlanStatus.DRAFTING,
        log_text="historical line\n",
    )
    redis_client: Redis = aioredis.from_url(test_redis_url, decode_responses=True)
    channel = plan_log_channel(plan.id)
    stream_task = asyncio.create_task(client.get(f"/api/plans/{plan.id}/events"))
    try:
        await _wait_until(
            lambda: _has_subscriber(redis_client, channel),
            max_wait_seconds=5.0,
        )
        await asyncio.sleep(0.25)
        await redis_client.publish(channel, "live line")
        await asyncio.sleep(0.1)

        async with session_factory() as session:
            plans = SqlPlanRepository(session)
            stored = await plans.get_by_id(plan.id)
            assert stored is not None
            stored.status = PlanStatus.READY_FOR_REVIEW
            stored.summary = "Live result"
            await plans.save(stored)
            await session.commit()
        await redis_client.publish(channel, LOG_STREAM_EOF)

        response = await asyncio.wait_for(stream_task, timeout=5)
    finally:
        if not stream_task.done():
            stream_task.cancel()
            with suppress(asyncio.CancelledError):
                await stream_task
        await redis_client.aclose()

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = _parse_sse(response.text)
    assert ("log", "historical line") in events
    assert ("log", "live line") in events
    assert events[-1][0] == "status"
    assert json.loads(events[-1][1]) == {
        "plan_id": str(plan.id),
        "status": "READY_FOR_REVIEW",
    }


async def test_plan_sse_status_poll_closes_drafting_plan_without_eof(
    client: httpx2.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    test_redis_url: str,
) -> None:
    await _login(client)
    project, _ = await _seed_project_card(session_factory)
    plan = await _seed_plan(
        session_factory,
        project.id,
        status=PlanStatus.DRAFTING,
        log_text="historical line\n",
    )
    redis_client: Redis = aioredis.from_url(test_redis_url, decode_responses=True)
    channel = plan_log_channel(plan.id)
    stream_task = asyncio.create_task(client.get(f"/api/plans/{plan.id}/events"))
    try:
        await _wait_until(
            lambda: _has_subscriber(redis_client, channel),
            max_wait_seconds=5.0,
        )
        await asyncio.sleep(0.25)
        async with session_factory() as session:
            plans = SqlPlanRepository(session)
            stored = await plans.get_by_id(plan.id)
            assert stored is not None
            stored.status = PlanStatus.FAILED
            stored.error_message = "Planner timed out"
            await plans.save(stored)
            await session.commit()

        response = await asyncio.wait_for(stream_task, timeout=7)
    finally:
        if not stream_task.done():
            stream_task.cancel()
            with suppress(asyncio.CancelledError):
                await stream_task
        await redis_client.aclose()

    assert response.status_code == 200
    events = _parse_sse(response.text)
    assert events[0] == ("log", "historical line")
    assert events[-1][0] == "status"
    assert json.loads(events[-1][1]) == {
        "plan_id": str(plan.id),
        "status": "FAILED",
    }
