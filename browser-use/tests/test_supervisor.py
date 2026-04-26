from datetime import datetime, timedelta, timezone
from pathlib import Path
import asyncio


def test_select_next_action_prefers_stale_high_value_source():
    from supervisor import select_next_action

    state = {
        "approved_preparations": [],
        "stale_sources": [
            {"source": "fastweb", "yield_score": 90},
            {"source": "niche", "yield_score": 20},
        ],
        "pending_preparations": [],
        "blocked_preparations": [],
        "qualified_scholarships": [],
    }

    action = select_next_action(state)

    assert action["type"] == "discover_source"
    assert action["source"] == "fastweb"


def test_select_next_action_prefers_preparation_when_discovery_is_fresh():
    from supervisor import select_next_action

    state = {
        "approved_preparations": [],
        "stale_sources": [],
        "pending_preparations": [{"preparation_id": "prep-1", "priority_score": 88, "essay_quality_score": 70, "scholarship": {}}],
        "blocked_preparations": [],
        "qualified_scholarships": [],
    }

    action = select_next_action(state)

    assert action["type"] == "prepare_application"
    assert action["preparation_id"] == "prep-1"


def test_select_next_action_retries_auth_unblocked_preparations_before_discovery():
    from supervisor import select_next_action

    state = {
        "approved_preparations": [],
        "stale_sources": [{"source": "scholarships360", "yield_score": 90}],
        "auth_retry_preparations": [{"preparation_id": "prep-auth-1", "priority_score": 99}],
        "pending_preparations": [{"preparation_id": "prep-1", "priority_score": 88, "essay_quality_score": 70, "scholarship": {}}],
        "blocked_preparations": [],
        "qualified_scholarships": [],
    }

    action = select_next_action(state)

    assert action["type"] == "prepare_application"
    assert action["preparation_id"] == "prep-auth-1"


def test_select_next_action_does_not_retry_blocked_items_first():
    from supervisor import select_next_action

    state = {
        "approved_preparations": [],
        "stale_sources": [],
        "pending_preparations": [],
        "blocked_preparations": [{"preparation_id": "blocked-1", "blocker": "email_verification"}],
        "qualified_scholarships": [],
    }

    action = select_next_action(state)

    assert action["type"] == "idle"


def test_select_next_action_prefers_available_work_even_when_a_source_needs_login():
    from supervisor import select_next_action

    state = {
        "approved_preparations": [],
        "auth_blocked_sources": [{"source": "fastweb"}],
        "stale_sources": [{"source": "scholarships360", "yield_score": 90}],
        "pending_preparations": [{"preparation_id": "prep-1", "priority_score": 88, "essay_quality_score": 70, "scholarship": {}}],
        "blocked_preparations": [],
        "qualified_scholarships": [],
    }

    action = select_next_action(state)

    assert action["type"] == "discover_source"
    assert action["source"] == "scholarships360"


def test_daily_sources_become_stale_within_continuous_runtime_window():
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=Path("."),
        profile_path=Path("."),
        essay_dir=Path("."),
        data_dir=Path("."),
    )
    now = datetime(2026, 3, 27, 23, 0, tzinfo=timezone.utc)

    recent_run = {"last_scraped_at": now - timedelta(minutes=20)}
    old_run = {"last_scraped_at": now - timedelta(minutes=50)}

    assert service._source_is_stale({"schedule": "daily", "scrape_method": "http"}, recent_run, now) is False
    assert service._source_is_stale({"schedule": "daily", "scrape_method": "http"}, old_run, now) is True


def test_login_required_weekly_sources_are_rechecked_within_two_hours():
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=Path("."),
        profile_path=Path("."),
        essay_dir=Path("."),
        data_dir=Path("."),
    )
    now = datetime(2026, 3, 27, 23, 0, tzinfo=timezone.utc)

    recent_run = {"last_scraped_at": now - timedelta(minutes=90)}
    old_run = {"last_scraped_at": now - timedelta(hours=3)}

    assert service._source_is_stale({"schedule": "weekly", "scrape_method": "browser_use", "login_required": True}, recent_run, now) is False
    assert service._source_is_stale({"schedule": "weekly", "scrape_method": "browser_use", "login_required": True}, old_run, now) is True


def test_inspect_state_skips_login_blocked_source_without_stopping_public_sources(monkeypatch, tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path,
        essay_dir=tmp_path,
        data_dir=tmp_path,
    )

    monkeypatch.setattr(
        "supervisor.list_source_connection_status",
        lambda source_dir: [{"source_name": "fastweb", "status": "never_connected"}],
    )
    monkeypatch.setattr(
        "supervisor.list_source_configs",
        lambda source_dir: [
            {"name": "fastweb", "enabled": True, "login_required": True, "scrape_method": "browser_use"},
            {"name": "scholarships360", "enabled": True, "login_required": False, "scrape_method": "http"},
        ],
    )
    monkeypatch.setattr("supervisor.source_last_run", lambda source_name: None)
    monkeypatch.setattr("supervisor.list_pending_preparations", lambda: [])
    monkeypatch.setattr("supervisor.list_approved_preparations", lambda: [])
    monkeypatch.setattr("supervisor.list_retryable_auth_preparations", lambda connected_sources, limit=25: [])
    monkeypatch.setattr("supervisor.list_blocked_preparations", lambda: [])
    monkeypatch.setattr("supervisor.list_scholarships_for_processing", lambda limit=10: [])

    state = service.inspect_state()

    assert state["auth_blocked_sources"] == [{"source": "fastweb", "status": "never_connected"}]
    assert state["stale_sources"] == [{"source": "scholarships360", "yield_score": 90}]


def test_inspect_state_requeues_auth_blocked_preparations_when_source_is_connected(monkeypatch, tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path,
        essay_dir=tmp_path,
        data_dir=tmp_path,
    )

    monkeypatch.setattr(
        "supervisor.list_source_connection_status",
        lambda source_dir: [{"source_name": "scholarships360", "status": "connected"}],
    )
    monkeypatch.setattr(
        "supervisor.list_source_configs",
        lambda source_dir: [
            {"name": "scholarships360", "enabled": True, "login_required": False, "scrape_method": "http"},
        ],
    )
    monkeypatch.setattr("supervisor.source_last_run", lambda source_name: {"last_scraped_at": datetime.now(timezone.utc)})
    monkeypatch.setattr("supervisor.list_pending_preparations", lambda: [])
    monkeypatch.setattr("supervisor.list_approved_preparations", lambda: [])
    monkeypatch.setattr(
        "supervisor.list_retryable_auth_preparations",
        lambda connected_sources, limit=25: [{"preparation_id": "prep-auth", "priority_score": 77}] if connected_sources == ["scholarships360"] else [],
    )
    monkeypatch.setattr("supervisor.list_blocked_preparations", lambda: [])
    monkeypatch.setattr("supervisor.list_scholarships_for_processing", lambda limit=10: [])

    state = service.inspect_state()

    assert state["auth_retry_preparations"] == [{"preparation_id": "prep-auth", "priority_score": 77}]


def test_mark_source_session_verified_updates_connection(monkeypatch, tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path,
        essay_dir=tmp_path,
        data_dir=tmp_path,
    )

    captured: dict[str, object] = {}
    monkeypatch.setattr("supervisor.upsert_source_connection", lambda source_name, **kwargs: captured.update({"source_name": source_name, **kwargs}))

    service._mark_source_session_verified("bold_org")

    assert captured["source_name"] == "bold_org"
    assert captured["status"] == "connected"
    assert captured["last_error"] is None
    assert captured["last_verified_at"]


def test_mark_source_session_failed_marks_reauth_required(monkeypatch, tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path,
        essay_dir=tmp_path,
        data_dir=tmp_path,
    )

    captured: dict[str, object] = {}
    monkeypatch.setattr("supervisor.upsert_source_connection", lambda source_name, **kwargs: captured.update({"source_name": source_name, **kwargs}))

    service._mark_source_session_failed("scholarships360", "session expired")

    assert captured == {
        "source_name": "scholarships360",
        "status": "reauth_required",
        "last_error": "session expired",
    }


def test_run_tick_continues_public_work_while_fastweb_needs_login(monkeypatch, tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path,
        essay_dir=tmp_path,
        data_dir=tmp_path,
    )
    observed: list[int] = []

    monkeypatch.setattr(
        service,
        "inspect_state",
        lambda: {
            "auth_blocked_sources": [{"source": "fastweb", "status": "never_connected"}],
            "approved_preparations": [],
            "stale_sources": [{"source": "scholarships360", "yield_score": 90}],
            "pending_preparations": [],
            "blocked_preparations": [],
            "qualified_scholarships": [],
        },
    )

    observed_sources: list[str] = []

    async def fake_discover(source_name: str) -> None:
        observed_sources.append(source_name)

    async def fake_process(*, limit: int) -> None:
        observed.append(limit)

    monkeypatch.setattr(service, "discover_source", fake_discover)
    monkeypatch.setattr(service, "process_scholarships", fake_process)
    monkeypatch.setattr("supervisor.log_system_event", lambda *a, **kw: None)

    action = asyncio.run(service.run_tick())

    assert action["type"] == "discover_source"
    assert observed_sources == ["scholarships360"]
    assert observed == [3]


def test_run_tick_logs_source_auth_wait_once_per_blocked_state(monkeypatch, tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path,
        essay_dir=tmp_path,
        data_dir=tmp_path,
    )
    events: list[tuple[str, str, dict[str, object]]] = []

    monkeypatch.setattr(
        service,
        "inspect_state",
        lambda: {
            "auth_blocked_sources": [{"source": "fastweb", "status": "never_connected"}],
            "approved_preparations": [],
            "stale_sources": [],
            "pending_preparations": [],
            "blocked_preparations": [],
            "qualified_scholarships": [],
        },
    )
    monkeypatch.setattr(service, "process_scholarships", lambda *, limit: None)
    monkeypatch.setattr(
        "supervisor.log_system_event",
        lambda event_type, message, metadata=None: events.append((event_type, message, metadata or {})),
    )
    async def fake_process(*, limit: int) -> None:
        return None

    monkeypatch.setattr(service, "process_scholarships", fake_process)
    asyncio.run(service.run_tick())
    asyncio.run(service.run_tick())

    assert [event[0] for event in events] == ["source_auth_waiting"]


def test_verify_application_url_does_not_mark_generic_listing_page_as_verified(monkeypatch, tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path,
        essay_dir=tmp_path,
        data_dir=tmp_path,
    )

    captured: dict[str, object] = {}

    class _Response:
        def __init__(self, url: str, text: str, status_code: int = 200):
            self.url = url
            self.text = text
            self.status_code = status_code

    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url: str, headers=None):
            return _Response(
                url,
                """
                <html>
                  <body>
                    <h1>Computer Science Scholarships</h1>
                    <a href="/scholarships/foo">Scholarship A</a>
                    <a href="/scholarships/bar">Scholarship B</a>
                    <a href="/scholarships/baz">Scholarship C</a>
                  </body>
                </html>
                """,
            )

    monkeypatch.setattr("supervisor.httpx.AsyncClient", lambda *args, **kwargs: _Client())
    monkeypatch.setattr(
        "supervisor.update_scholarship_urls",
        lambda scholarship_id, **kwargs: captured.update({"scholarship_id": scholarship_id, **kwargs}),
    )

    result = asyncio.run(
        service.verify_application_url(
            scholarship_id="sch-1",
            listing_url="https://scholarships360.org/scholarships/computer-science-scholarships/",
            detail_url="https://scholarships360.org/scholarships/computer-science-scholarships/",
            application_url="https://scholarships360.org/scholarships/computer-science-scholarships/",
            source_name="scholarships360",
        )
    )

    assert result["url_status"] == "research_needed"
    assert result["verified_live_url"] is None
    assert captured["url_status"] == "research_needed"
    assert captured["verified_live_url"] is None


def test_verify_application_url_ignores_header_login_links_on_listing_pages(monkeypatch, tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path,
        essay_dir=tmp_path,
        data_dir=tmp_path,
    )

    captured: dict[str, object] = {}

    class _Response:
        def __init__(self, url: str, text: str, status_code: int = 200):
            self.url = url
            self.text = text
            self.status_code = status_code

    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url: str, headers=None):
            return _Response(
                url,
                """
                <html>
                  <body>
                    <header>
                      <a href="https://app.scholarships360.org/login">Log in</a>
                    </header>
                    <main>
                      <h1>Computer Science Scholarships</h1>
                      <p>Browse our scholarship list.</p>
                      <a href="/scholarships/foo">Scholarship A</a>
                      <a href="/scholarships/bar">Scholarship B</a>
                      <a href="/scholarships/baz">Scholarship C</a>
                    </main>
                  </body>
                </html>
                """,
            )

    monkeypatch.setattr("supervisor.httpx.AsyncClient", lambda *args, **kwargs: _Client())
    monkeypatch.setattr(
        "supervisor.update_scholarship_urls",
        lambda scholarship_id, **kwargs: captured.update(kwargs),
    )

    result = asyncio.run(
        service.verify_application_url(
            scholarship_id="sch-1",
            listing_url="https://scholarships360.org/scholarships/computer-science-scholarships/",
            detail_url="https://scholarships360.org/scholarships/computer-science-scholarships/",
            application_url="https://scholarships360.org/scholarships/computer-science-scholarships/",
            source_name="scholarships360",
        )
    )

    assert result["url_status"] == "research_needed"
    assert result["verified_live_url"] is None
    assert captured["url_status"] == "research_needed"


def test_verify_application_url_follows_scholarships360_quick_apply_link(monkeypatch, tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path,
        essay_dir=tmp_path,
        data_dir=tmp_path,
    )

    captured: dict[str, object] = {}

    class _Response:
        def __init__(self, url: str, text: str, status_code: int = 200):
            self.url = url
            self.text = text
            self.status_code = status_code

    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url: str, headers=None):
            if "search/dan-herbatschek-scholarship" in url:
                return _Response(
                    url,
                    """
                    <html>
                      <body>
                        <a href="https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship">Quick Apply</a>
                      </body>
                    </html>
                    """,
                )
            return _Response(
                "https://app.scholarships360.org/login",
                """
                <html>
                  <body>
                    <h1>Log in to continue your application</h1>
                    <form action="/login">
                      <input type="email" name="email" />
                      <input type="password" name="password" />
                      <button type="submit">Log in</button>
                    </form>
                  </body>
                </html>
                """,
            )

    monkeypatch.setattr("supervisor.httpx.AsyncClient", lambda *args, **kwargs: _Client())
    monkeypatch.setattr(
        "supervisor.update_scholarship_urls",
        lambda scholarship_id, **kwargs: captured.update(kwargs),
    )

    result = asyncio.run(
        service.verify_application_url(
            scholarship_id="sch-1",
            listing_url="https://scholarships360.org/scholarships/computer-science-scholarships/",
            detail_url="https://scholarships360.org/scholarships/search/dan-herbatschek-scholarship/",
            application_url="https://scholarships360.org/scholarships/search/dan-herbatschek-scholarship/",
            source_name="scholarships360",
        )
    )

    assert result["url_status"] == "login_required"
    assert result["application_url"] == "https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship"
    assert captured["application_url"] == "https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship"


def test_verify_application_url_treats_bold_detail_page_as_login_required(monkeypatch, tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path,
        essay_dir=tmp_path,
        data_dir=tmp_path,
    )

    captured: dict[str, object] = {}

    class _Response:
        def __init__(self, url: str, text: str, status_code: int = 200):
            self.url = url
            self.text = text
            self.status_code = status_code

    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url: str, headers=None):
            return _Response(
                url,
                """
                <html>
                  <head>
                    <title>Justin Moeller Memorial Scholarship | Bold.org</title>
                  </head>
                  <body>
                    <a href="https://app.bold.org/login">Login</a>
                    <a href="/apply/">Join Bold.org</a>
                    <h1>Justin Moeller Memorial Scholarship</h1>
                    <p>This scholarship aims to support underrepresented students.</p>
                  </body>
                </html>
                """,
            )

    monkeypatch.setattr("supervisor.httpx.AsyncClient", lambda *args, **kwargs: _Client())
    monkeypatch.setattr(
        "supervisor.update_scholarship_urls",
        lambda scholarship_id, **kwargs: captured.update(kwargs),
    )

    result = asyncio.run(
        service.verify_application_url(
            scholarship_id="sch-1",
            listing_url="https://bold.org/scholarships/by-major/computer-science-scholarships/",
            detail_url="https://bold.org/scholarships/justin-moeller-memorial-scholarship/",
            application_url="https://bold.org/scholarships/justin-moeller-memorial-scholarship/",
            source_name="bold_org",
        )
    )

    assert result["url_status"] == "login_required"
    assert result["verified_live_url"] is None
    assert result["application_url"] == "https://bold.org/scholarships/justin-moeller-memorial-scholarship/"
    assert captured["url_status"] == "login_required"


def test_verify_application_url_uses_authenticated_browser_when_session_exists(monkeypatch, tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path,
        essay_dir=tmp_path,
        data_dir=tmp_path,
    )

    captured: dict[str, object] = {}

    class _Response:
        def __init__(self, url: str, text: str, status_code: int = 200):
            self.url = url
            self.text = text
            self.status_code = status_code

    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url: str, headers=None):
            return _Response(
                url,
                """
                <html>
                  <head><title>Scholarships360</title></head>
                  <body>
                    <div id="__next"></div>
                  </body>
                </html>
                """,
            )

    async def fake_fetch_with_session(url: str, source_name: str):
        return {
            "url": "https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship",
            "html": """
                <html>
                  <body>
                    <form action="/submit">
                      <label>Full name</label>
                      <input name="full_name" />
                      <label>Email</label>
                      <input name="email" />
                      <button type="submit">Submit application</button>
                    </form>
                  </body>
                </html>
            """,
        }

    monkeypatch.setattr("supervisor.httpx.AsyncClient", lambda *args, **kwargs: _Client())
    monkeypatch.setattr(service, "_load_session_state", lambda source_name: {"cookies": [{"name": "session", "value": "abc"}]})
    monkeypatch.setattr(service, "_fetch_page_with_session", fake_fetch_with_session)
    monkeypatch.setattr(
        "supervisor.update_scholarship_urls",
        lambda scholarship_id, **kwargs: captured.update(kwargs),
    )

    result = asyncio.run(
        service.verify_application_url(
            scholarship_id="sch-1",
            listing_url="https://scholarships360.org/scholarships/computer-science-scholarships/",
            detail_url="https://scholarships360.org/scholarships/search/dan-herbatschek-scholarship/",
            application_url="https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship",
            source_name="scholarships360",
        )
    )

    assert result["url_status"] == "verified"
    assert result["verified_live_url"] == "https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship"
    assert captured["url_status"] == "verified"


def test_verify_application_url_marks_authenticated_review_step_as_verified(monkeypatch, tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path,
        essay_dir=tmp_path,
        data_dir=tmp_path,
    )

    captured: dict[str, object] = {}

    class _Response:
        def __init__(self, url: str, text: str, status_code: int = 200):
            self.url = url
            self.text = text
            self.status_code = status_code

    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url: str, headers=None):
            return _Response(
                url,
                """
                <html>
                  <body>
                    <div id="__next"></div>
                  </body>
                </html>
                """,
            )

    async def fake_fetch_with_session(url: str, source_name: str):
        return {
            "url": "https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship/review",
            "html": """
                <html>
                  <body>
                    <h1>Review your application</h1>
                    <button type="submit">Submit application</button>
                  </body>
                </html>
            """,
        }

    monkeypatch.setattr("supervisor.httpx.AsyncClient", lambda *args, **kwargs: _Client())
    monkeypatch.setattr(service, "_load_session_state", lambda source_name: {"cookies": [{"name": "session", "value": "abc"}]})
    monkeypatch.setattr(service, "_fetch_page_with_session", fake_fetch_with_session)
    monkeypatch.setattr(
        "supervisor.update_scholarship_urls",
        lambda scholarship_id, **kwargs: captured.update(kwargs),
    )

    result = asyncio.run(
        service.verify_application_url(
            scholarship_id="sch-1",
            listing_url="https://scholarships360.org/scholarships/computer-science-scholarships/",
            detail_url="https://scholarships360.org/scholarships/search/dan-herbatschek-scholarship/",
            application_url="https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship/review",
            source_name="scholarships360",
        )
    )

    assert result["url_status"] == "verified"
    assert result["verified_live_url"] == "https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship/review"
    assert captured["verified_live_url"] == "https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship/review"


def test_verify_application_url_promotes_scholarships360_external_sponsor_link_to_login_required(monkeypatch, tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path,
        essay_dir=tmp_path,
        data_dir=tmp_path,
    )

    captured: dict[str, object] = {}

    class _Response:
        def __init__(self, url: str, text: str, status_code: int = 200):
            self.url = url
            self.text = text
            self.status_code = status_code

    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url: str, headers=None):
            if "afceahawaii.org" in url:
                return _Response(
                    url,
                    """
                    <html>
                      <body>
                        <h1>AFCEA Hawaii Chapter</h1>
                        <p>Contact us for scholarship questions.</p>
                      </body>
                    </html>
                    """,
                )

            return _Response(
                url,
                """
                <html>
                  <body>
                    <h1>Hawaii Chapter AFCEA STEM Scholarships</h1>
                    <a href="https://app.scholarships360.org/dashboard/scholarships/hawaii-chapter-afcea-stem-scholarships">Save for Later</a>
                    <p>Learn more and apply through the scholarship program’s website <a href="https://www.afceahawaii.org/education-programs">here</a></p>
                  </body>
                </html>
                """,
            )

    monkeypatch.setattr("supervisor.httpx.AsyncClient", lambda *args, **kwargs: _Client())
    monkeypatch.setattr(
        "supervisor.update_scholarship_urls",
        lambda scholarship_id, **kwargs: captured.update(kwargs),
    )

    result = asyncio.run(
        service.verify_application_url(
            scholarship_id="sch-1",
            listing_url="https://scholarships360.org/scholarships/computer-science-scholarships/",
            detail_url="https://scholarships360.org/scholarships/search/hawaii-chapter-afcea-stem-scholarships/",
            application_url="https://scholarships360.org/scholarships/search/hawaii-chapter-afcea-stem-scholarships/",
            source_name="scholarships360",
        )
    )

    assert result["url_status"] == "login_required"
    assert result["application_url"] == "https://www.afceahawaii.org/education-programs"
    assert result["verified_live_url"] is None
    assert captured["url_status"] == "login_required"


def test_verify_application_url_resolves_fastweb_provider_link(monkeypatch, tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path,
        essay_dir=tmp_path,
        data_dir=tmp_path,
    )

    captured: dict[str, object] = {}

    class _Response:
        def __init__(self, url: str, text: str, status_code: int = 200):
            self.url = url
            self.text = text
            self.status_code = status_code

    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url: str, headers=None):
            if "publicpower.org" in url:
                return _Response(
                    url,
                    """
                    <html>
                      <body>
                        <form action="/apply">
                          <label>Full name</label>
                          <input name="full_name" />
                          <label>Email</label>
                          <input name="email" />
                          <button type="submit">Submit application</button>
                        </form>
                      </body>
                    </html>
                    """,
                )

            return _Response(
                url,
                """
                <html>
                  <body>
                    <h1>American Public Power Association DEED Scholarship</h1>
                    <h2>Ready to apply?</h2>
                    <p>Visit the provider's website to get more information and apply:</p>
                    <a href="https://www.publicpower.org/deed-scholarship">Provider website</a>
                  </body>
                </html>
                """,
            )

    monkeypatch.setattr("supervisor.httpx.AsyncClient", lambda *args, **kwargs: _Client())
    monkeypatch.setattr(
        "supervisor.update_scholarship_urls",
        lambda scholarship_id, **kwargs: captured.update(kwargs),
    )

    result = asyncio.run(
        service.verify_application_url(
            scholarship_id="sch-1",
            listing_url="https://www.fastweb.com/directory/scholarships-for-computer-science-majors",
            detail_url="https://www.fastweb.com/college-scholarships/scholarships/179893-american-public-power-association-deed-scholarship",
            application_url="https://www.fastweb.com/college-scholarships/scholarships/179893-american-public-power-association-deed-scholarship",
            source_name="fastweb",
        )
    )

    assert result["url_status"] == "verified"
    assert result["application_url"] == "https://www.publicpower.org/deed-scholarship"
    assert result["verified_live_url"] == "https://www.publicpower.org/deed-scholarship"
    assert captured["application_url"] == "https://www.publicpower.org/deed-scholarship"


def test_verify_application_url_marks_manual_handoff_for_external_provider(monkeypatch, tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path,
        essay_dir=tmp_path,
        data_dir=tmp_path,
    )

    class _Response:
        def __init__(self, url: str, text: str, status_code: int = 200):
            self.url = url
            self.text = text
            self.status_code = status_code

    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url: str, headers=None):
            if "provider.example.org" in url:
                return _Response(
                    "https://www.publicpower.org/deed-scholarship",
                    """
                    <html>
                      <body>
                        <form action="/apply">
                          <label>Full name</label>
                          <input name="full_name" />
                          <label>Email</label>
                          <input name="email" />
                          <button type="submit">Submit application</button>
                        </form>
                      </body>
                    </html>
                    """,
                )

            return _Response(
                url,
                """
                <html>
                  <body>
                    <h1>American Public Power Association DEED Scholarship</h1>
                    <h2>Ready to apply?</h2>
                    <p>Visit the provider's website to get more information and apply:</p>
                    <a href="https://provider.example.org/start-application">Provider website</a>
                  </body>
                </html>
                """,
            )

    monkeypatch.setattr("supervisor.httpx.AsyncClient", lambda *args, **kwargs: _Client())
    monkeypatch.setattr("supervisor.update_scholarship_urls", lambda scholarship_id, **kwargs: None)

    result = asyncio.run(
        service.verify_application_url(
            scholarship_id="sch-1",
            listing_url="https://www.fastweb.com/directory/scholarships-for-computer-science-majors",
            detail_url="https://www.fastweb.com/college-scholarships/scholarships/123",
            application_url="https://www.fastweb.com/college-scholarships/scholarships/123",
            source_name="fastweb",
        )
    )

    assert result["url_status"] == "verified"
    assert result["platform_step"] == "manual_handoff"


def test_verify_application_url_fetches_outbound_target_before_client_closes(monkeypatch, tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path,
        essay_dir=tmp_path,
        data_dir=tmp_path,
    )

    class _Response:
        def __init__(self, url: str, text: str, status_code: int = 200):
            self.url = url
            self.text = text
            self.status_code = status_code

    class _Client:
        def __init__(self):
            self.closed = False

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            self.closed = True
            return False

        async def get(self, url: str, headers=None):
            if self.closed:
                raise RuntimeError("client closed")
            if "search/dan-herbatschek-scholarship" in url:
                return _Response(
                    url,
                    """
                    <html>
                      <body>
                        <a href="https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship">Quick Apply</a>
                      </body>
                    </html>
                    """,
                )
            return _Response(
                url,
                """
                <html>
                  <body>
                    <h1>Log in to continue your application</h1>
                    <form action="/login">
                      <input type="email" name="email" />
                      <input type="password" name="password" />
                      <button type="submit">Log in</button>
                    </form>
                  </body>
                </html>
                """,
            )

    monkeypatch.setattr("supervisor.httpx.AsyncClient", lambda *args, **kwargs: _Client())
    monkeypatch.setattr("supervisor.update_scholarship_urls", lambda scholarship_id, **kwargs: None)

    result = asyncio.run(
        service.verify_application_url(
            scholarship_id="sch-1",
            listing_url="https://scholarships360.org/scholarships/computer-science-scholarships/",
            detail_url="https://scholarships360.org/scholarships/search/dan-herbatschek-scholarship/",
            application_url="https://scholarships360.org/scholarships/search/dan-herbatschek-scholarship/",
            source_name="scholarships360",
        )
    )

    assert result["url_status"] == "login_required"


def test_prepare_scholarship_uses_resolved_application_url_for_current_url(monkeypatch, tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path,
        essay_dir=tmp_path,
        data_dir=tmp_path,
    )

    captured: dict[str, object] = {}

    monkeypatch.setattr("supervisor.qualify_scholarship", lambda scholarship, facts, source_success_rates=None: {
        "eligible": True,
        "needs_review": False,
        "reasons": [],
        "priority_score": 75.0,
        "tier": "tier_a",
    })
    monkeypatch.setattr("supervisor.update_scholarship_evaluation", lambda *args, **kwargs: None)
    monkeypatch.setattr("supervisor.build_canonical_fields", lambda facts: [
        {"field_name": "full_name", "value": "Test User", "source_type": "fact_ledger"},
        {"field_name": "email", "value": "test@example.com", "source_type": "fact_ledger"},
        {"field_name": "school", "value": "UCSC", "source_type": "fact_ledger"},
        {"field_name": "major", "value": "Computer Science", "source_type": "fact_ledger"},
    ])
    monkeypatch.setattr("supervisor.summarize_preparation", lambda **kwargs: {
        "status": "blocked_action_needed",
        "missing_requirements": [],
        "ready_except_for": [],
        "approval_mode": None,
    })
    async def fake_verify(**kwargs):
        return {
            "listing_url": kwargs["listing_url"],
            "detail_url": kwargs["detail_url"],
            "application_url": "https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship",
            "verified_live_url": None,
            "url_status": "login_required",
            "url_http_status": 200,
            "url_error": "Authenticated navigation required",
        }
    monkeypatch.setattr(service, "verify_application_url", fake_verify)
    monkeypatch.setattr("supervisor.replace_preparation_fields", lambda preparation_id, fields: None)
    monkeypatch.setattr("supervisor.attach_draft_to_preparation", lambda preparation_id, draft_id: None)
    monkeypatch.setattr("supervisor.log_system_event", lambda *args, **kwargs: None)
    monkeypatch.setattr("supervisor.record_browser_run", lambda **kwargs: "run-1")
    monkeypatch.setattr(
        "supervisor.upsert_preparation",
        lambda scholarship_id, **kwargs: captured.update(kwargs) or "prep-1",
    )

    asyncio.run(
        service.prepare_scholarship(
            {
                "id": "sch-1",
                "title": "Dan Herbatschek Scholarship",
                "source": "scholarships360",
                "source_url": "https://scholarships360.org/scholarships/search/dan-herbatschek-scholarship/",
                "listing_url": "https://scholarships360.org/scholarships/computer-science-scholarships/",
                "detail_url": "https://scholarships360.org/scholarships/search/dan-herbatschek-scholarship/",
                "application_url": "https://scholarships360.org/scholarships/search/dan-herbatschek-scholarship/",
                "amount": 1000,
                "deadline": None,
                "essay_prompt": None,
                "eligibility": "Undergraduate students",
            },
            {"full_name": "Test User", "email": "test@example.com", "school": "UCSC", "major": "Computer Science"},
            [],
        )
    )

    assert captured["current_url"] == "https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship"


def test_fetch_fact_map_is_imported():
    import supervisor
    from repositories import fetch_fact_map
    assert fetch_fact_map is not None


def test_prepare_scholarship_preserves_non_auth_blocker_category(tmp_path: Path):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path / "profile.md",
        essay_dir=tmp_path,
        data_dir=tmp_path,
        tick_seconds=30,
    )

    summary = {"blocker_category": "auth_required"}
    blocker_reason = "Eligibility mismatch: women only"

    normalized = service._resolve_blocker_category(
        blocker_reason=blocker_reason,
        review_summary=summary,
        url_status="verified",
    )

    assert normalized == "eligibility"


def test_select_next_action_prioritizes_submit_over_discovery():
    from supervisor import select_next_action

    scholarship = {"id": "sch-1", "title": "Test Scholarship", "source": "fastweb"}
    state = {
        "approved_preparations": [
            {"preparation_id": "prep-approved-1", "priority_score": 92, "scholarship": scholarship},
        ],
        "stale_sources": [{"source": "scholarships360", "yield_score": 90}],
        "pending_preparations": [{"preparation_id": "prep-1", "priority_score": 88, "essay_quality_score": 70, "scholarship": {}}],
        "blocked_preparations": [],
        "qualified_scholarships": [],
    }

    action = select_next_action(state)

    assert action["type"] == "submit"
    assert action["preparation_id"] == "prep-approved-1"
    assert action["scholarship"] == scholarship


def test_select_next_action_submit_highest_priority_approved():
    from supervisor import select_next_action

    scholarship_high = {"id": "sch-high", "title": "High Priority", "source": "bold_org"}
    scholarship_low = {"id": "sch-low", "title": "Low Priority", "source": "fastweb"}
    state = {
        "approved_preparations": [
            {"preparation_id": "prep-low", "priority_score": 70, "scholarship": scholarship_low},
            {"preparation_id": "prep-high", "priority_score": 95, "scholarship": scholarship_high},
        ],
        "stale_sources": [],
        "pending_preparations": [],
        "blocked_preparations": [],
        "qualified_scholarships": [],
    }

    action = select_next_action(state)

    assert action["type"] == "submit"
    assert action["preparation_id"] == "prep-high"


def test_select_next_action_auto_approves_high_priority_preparation(monkeypatch):
    from supervisor import select_next_action

    approved_ids = []
    monkeypatch.setattr("supervisor.mark_preparation_approved", lambda pid, comment=None: approved_ids.append(pid))

    scholarship = {"id": "sch-auto", "title": "Auto-Approve Scholarship", "source": "fastweb"}
    state = {
        "approved_preparations": [],
        "stale_sources": [],
        "pending_preparations": [
            {"preparation_id": "prep-auto-1", "priority_score": 95, "essay_quality_score": 85, "scholarship": scholarship},
        ],
        "blocked_preparations": [],
        "qualified_scholarships": [],
    }

    action = select_next_action(state)

    assert action["type"] == "submit"
    assert action["preparation_id"] == "prep-auto-1"
    assert approved_ids == ["prep-auto-1"]


def test_select_next_action_does_not_auto_approve_below_threshold():
    from supervisor import select_next_action

    scholarship = {"id": "sch-no-auto", "title": "No Auto", "source": "fastweb"}
    state = {
        "approved_preparations": [],
        "stale_sources": [],
        "pending_preparations": [
            {"preparation_id": "prep-no-auto", "priority_score": 88, "essay_quality_score": 85, "scholarship": scholarship},
        ],
        "blocked_preparations": [],
        "qualified_scholarships": [],
    }

    action = select_next_action(state)

    assert action["type"] == "prepare_application"
    assert action["preparation_id"] == "prep-no-auto"


def test_select_next_action_does_not_auto_approve_low_essay_quality():
    from supervisor import select_next_action

    scholarship = {"id": "sch-low-essay", "title": "Low Essay", "source": "fastweb"}
    state = {
        "approved_preparations": [],
        "stale_sources": [],
        "pending_preparations": [
            {"preparation_id": "prep-low-essay", "priority_score": 95, "essay_quality_score": 75, "scholarship": scholarship},
        ],
        "blocked_preparations": [],
        "qualified_scholarships": [],
    }

    action = select_next_action(state)

    assert action["type"] == "prepare_application"


def test_run_scheduled_max_ticks(monkeypatch):
    """Verify scheduler stops after max_ticks."""
    monkeypatch.setenv("SCOUTSCHOLAR_TICK_INTERVAL", "0")
    monkeypatch.setenv("SCOUTSCHOLAR_MAX_TICKS", "2")
    monkeypatch.setenv("SCOUTSCHOLAR_SCRAPE_INTERVAL", "1")

    from supervisor import run_scheduled, SupervisorService

    tick_results = []

    async def fake_run_tick(self, *, force_scrape=False):
        tick_results.append(force_scrape)

    monkeypatch.setattr(SupervisorService, "run_tick", fake_run_tick)

    run_scheduled()

    assert len(tick_results) == 2


def test_run_tick_accepts_force_scrape():
    """Verify run_tick accepts force_scrape parameter."""
    from supervisor import SupervisorService
    import inspect

    sig = inspect.signature(SupervisorService.run_tick)
    assert "force_scrape" in sig.parameters
