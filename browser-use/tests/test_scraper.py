import asyncio
import pytest


def test_choose_budget_qwen_route_prefers_flash_and_escalates_to_plus(monkeypatch):
    from model_router import choose_model_route

    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    for var in ["BROWSER_USE_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "MODELSTUDIO_API_KEY", "MINIMAX_API_KEY", "GEMINI_FLASH_LITE_MODEL", "GEMINI_FLASH_MODEL", "OPENROUTER_MODEL"]:
        monkeypatch.delenv(var, raising=False)

    route = choose_model_route(task="agent", budget_tier="cheap")

    assert route.primary == "google/gemini-2.5-flash"
    assert route.fallbacks == ["google/gemini-2.5-flash-lite"]


def test_browser_use_scrape_falls_back_to_http_when_agent_times_out(monkeypatch):
    pytest.importorskip("browser_use", reason="browser_use package not installed")
    import scraper

    async def fake_browser_agent(*args, **kwargs):
        raise asyncio.TimeoutError

    async def fake_http_scrape(config: dict, max_items: int):
        return [{"title": "Fallback scholarship"}]

    monkeypatch.setattr(scraper, "_build_browser_llm", lambda: object())
    monkeypatch.setattr(scraper, "_run_browser_agent", fake_browser_agent)
    monkeypatch.setattr(scraper, "_http_scrape", fake_http_scrape)

    items = asyncio.run(
        scraper._browser_use_scrape(
            {
                "name": "bold_org",
                "url": "https://example.com",
                "scrape_instructions": "Extract scholarships",
            },
            5,
        )
    )

    assert items == [
        {
            "title": "Fallback scholarship",
            "source": "bold_org",
            "listing_url": "https://example.com",
            "detail_url": "https://example.com",
            "application_url": "https://example.com",
            "source_url": "https://example.com",
            "url_status": "candidate",
        }
    ]


def test_run_scraper_uses_http_mode_when_background_browser_is_disabled(monkeypatch):
    import scraper

    observed = {"http": 0, "playwright": 0, "browser_use": 0}

    async def fake_http_scrape(config: dict, max_items: int, session_state=None):
        observed["http"] += 1
        observed["session_state"] = session_state
        return [{"title": "HTTP scholarship", "source": config["name"]}]

    async def fake_playwright_scrape(*args, **kwargs):
        observed["playwright"] += 1
        return [{"title": "Playwright scholarship"}]

    async def fake_browser_use_scrape(*args, **kwargs):
        observed["browser_use"] += 1
        return [{"title": "Browser scholarship"}]

    monkeypatch.delenv("SCOUTSCHOLAR_ALLOW_BACKGROUND_BROWSER", raising=False)
    monkeypatch.setattr(scraper, "_http_scrape", fake_http_scrape)
    monkeypatch.setattr(scraper, "_playwright_scrape", fake_playwright_scrape)
    monkeypatch.setattr(scraper, "_browser_use_scrape", fake_browser_use_scrape)

    items = asyncio.run(
        scraper.run_scraper(
            {
                "name": "bold_org",
                "url": "https://example.com",
                "scrape_method": "browser_use",
            },
            5,
        )
    )

    assert items == [{"title": "HTTP scholarship", "source": "bold_org"}]
    assert observed == {"http": 1, "playwright": 0, "browser_use": 0, "session_state": None}


def test_run_scraper_passes_saved_session_to_http_mode(monkeypatch):
    import scraper

    observed = {"session_state": None}

    async def fake_http_scrape(config: dict, max_items: int, session_state=None):
        observed["session_state"] = session_state
        return [{"title": "HTTP scholarship", "source": config["name"]}]

    monkeypatch.delenv("SCOUTSCHOLAR_ALLOW_BACKGROUND_BROWSER", raising=False)
    monkeypatch.setattr(scraper, "_http_scrape", fake_http_scrape)
    monkeypatch.setattr(scraper, "_load_session_state", lambda source_name: {"cookies": [{"name": "session", "value": "abc"}]})

    items = asyncio.run(
        scraper.run_scraper(
            {
                "name": "fastweb",
                "url": "https://example.com",
                "scrape_method": "browser_use",
                "login_required": True,
            },
            5,
        )
    )

    assert items == [{"title": "HTTP scholarship", "source": "fastweb"}]
    assert observed["session_state"] == {"cookies": [{"name": "session", "value": "abc"}]}


def test_normalize_item_urls_discards_generic_scholarships360_app_root():
    import scraper

    item = scraper._normalize_item_urls(
        {
            "title": "$10,000 No-Essay Scholarship",
            "listing_url": "https://scholarships360.org/scholarships/computer-science-scholarships/",
            "detail_url": "https://scholarships360.org/scholarships/no-essay-scholarships/",
            "application_url": "https://app.scholarships360.org",
            "source_url": "https://app.scholarships360.org",
        },
        {
            "name": "scholarships360",
            "url": "https://scholarships360.org/scholarships/computer-science-scholarships/",
        },
    )

    assert item["application_url"] == "https://scholarships360.org/scholarships/no-essay-scholarships/"
    assert item["source_url"] == "https://scholarships360.org/scholarships/no-essay-scholarships/"


def test_normalize_item_urls_discards_generic_login_pages():
    import scraper

    item = scraper._normalize_item_urls(
        {
            "title": "Scholarships360 $10,000 No-Essay Scholarship",
            "listing_url": "https://scholarships360.org/scholarships/computer-science-scholarships/",
            "detail_url": "https://scholarships360.org/scholarships/computer-science-scholarships/",
            "application_url": "https://app.scholarships360.org/login",
            "source_url": "https://app.scholarships360.org/login",
        },
        {
            "name": "scholarships360",
            "url": "https://scholarships360.org/scholarships/computer-science-scholarships/",
        },
    )

    assert item["application_url"] == "https://scholarships360.org/scholarships/computer-science-scholarships/"
    assert item["source_url"] == "https://scholarships360.org/scholarships/computer-science-scholarships/"


def test_normalize_item_urls_discards_generic_bold_login_pages():
    import scraper

    item = scraper._normalize_item_urls(
        {
            "title": "Justin Moeller Memorial Scholarship",
            "listing_url": "https://bold.org/scholarships/by-major/computer-science-scholarships/",
            "detail_url": "https://bold.org/scholarships/justin-moeller-memorial-scholarship/",
            "application_url": "https://app.bold.org/login",
            "source_url": "https://app.bold.org/login",
        },
        {
            "name": "bold_org",
            "url": "https://bold.org/scholarships/by-major/computer-science-scholarships/",
        },
    )

    assert item["application_url"] == "https://bold.org/scholarships/justin-moeller-memorial-scholarship/"
    assert item["source_url"] == "https://bold.org/scholarships/justin-moeller-memorial-scholarship/"


def test_normalize_item_urls_discards_bold_join_and_onboarding_routes():
    import scraper

    item = scraper._normalize_item_urls(
        {
            "title": "Justin Moeller Memorial Scholarship",
            "listing_url": "https://bold.org/scholarships/by-major/computer-science-scholarships/",
            "detail_url": "https://bold.org/scholarships/justin-moeller-memorial-scholarship/",
            "application_url": "https://app.bold.org/join",
            "source_url": "https://app.bold.org/onboarding/profile",
        },
        {
            "name": "bold_org",
            "url": "https://bold.org/scholarships/by-major/computer-science-scholarships/",
        },
    )

    assert item["application_url"] == "https://bold.org/scholarships/justin-moeller-memorial-scholarship/"
    assert item["source_url"] == "https://bold.org/scholarships/justin-moeller-memorial-scholarship/"


def test_normalize_item_urls_discards_generic_fastweb_login_variants():
    import scraper

    item = scraper._normalize_item_urls(
        {
            "title": "American Public Power Association DEED Scholarship",
            "listing_url": "https://www.fastweb.com/directory/scholarships-for-computer-science-majors",
            "detail_url": "https://www.fastweb.com/college-scholarships/scholarships/179893-american-public-power-association-deed-scholarship",
            "application_url": "https://www.fastweb.com/login",
            "source_url": "https://www.fastweb.com/signup",
        },
        {
            "name": "fastweb",
            "url": "https://www.fastweb.com/directory/scholarships-for-computer-science-majors",
        },
    )

    assert item["application_url"] == "https://www.fastweb.com/college-scholarships/scholarships/179893-american-public-power-association-deed-scholarship"
    assert item["source_url"] == "https://www.fastweb.com/college-scholarships/scholarships/179893-american-public-power-association-deed-scholarship"


def test_extract_scholarships360_items_prefers_real_search_detail_pages():
    import scraper

    items = scraper._extract_source_specific_items(
        {
            "name": "scholarships360",
            "url": "https://scholarships360.org/scholarships/computer-science-scholarships/",
        },
        """
        <html>
          <body>
            <a href="https://scholarships360.org/scholarships/search/dan-herbatschek-scholarship/">
              Dan Herbatschek Scholarship This scholarship has been verified by the scholarship providing organization.
            </a>
            <a href="https://scholarships360.org/scholarships/search/dan-herbatschek-scholarship/">Quick Apply</a>
            <a href="https://scholarships360.org/scholarships/search/healtharc-scholarship/">
              HealthArc Scholarship This scholarship has been verified by the scholarship providing organization.
            </a>
          </body>
        </html>
        """,
        max_items=5,
    )

    assert [item["title"] for item in items] == [
        "Dan Herbatschek Scholarship",
        "HealthArc Scholarship",
    ]
    assert items[0]["detail_url"] == "https://scholarships360.org/scholarships/search/dan-herbatschek-scholarship/"
    assert items[0]["application_url"] == "https://scholarships360.org/scholarships/search/dan-herbatschek-scholarship/"
    assert all(item["title"] != "Find Scholarships" for item in items)


def test_extract_bold_items_prefers_real_scholarship_pages():
    import scraper

    items = scraper._extract_source_specific_items(
        {
            "name": "bold_org",
            "url": "https://bold.org/scholarships/by-major/computer-science-scholarships/",
        },
        """
        <html>
          <body>
            <a href="/scholarships/justin-moeller-memorial-scholarship/">
              Justin Moeller Memorial Scholarship Funded by WorkStream Technology This scholarship aims to support students.
            </a>
            <a href="/scholarships/ben-brock-memorial-scholarship/">
              Ben Brock Memorial Scholarship Funded by EpochGeo LLC This scholarship aims to honor the life of Ben Brock.
            </a>
            <a href="/scholarships/by-major/science-scholarships/">Science Scholarships</a>
          </body>
        </html>
        """,
        max_items=5,
    )

    assert [item["title"] for item in items] == [
        "Justin Moeller Memorial Scholarship",
        "Ben Brock Memorial Scholarship",
    ]
    assert items[0]["detail_url"] == "https://bold.org/scholarships/justin-moeller-memorial-scholarship/"
    assert items[0]["application_url"] == "https://bold.org/scholarships/justin-moeller-memorial-scholarship/"


def test_extract_bold_items_can_fall_back_to_slug_title_and_ignore_generic_ctas():
    import scraper

    items = scraper._extract_source_specific_items(
        {
            "name": "bold_org",
            "url": "https://bold.org/scholarships/by-major/computer-science-scholarships/",
        },
        """
        <html>
          <body>
            <a href="/apply/">Apply for 90 scholarships</a>
            <a href="/scholarships/justin-moeller-memorial-scholarship/">View Scholarship</a>
            <a href="/scholarships/by-type/no-essay-scholarships/">No-Essay Scholarships</a>
          </body>
        </html>
        """,
        max_items=5,
    )

    assert [item["title"] for item in items] == ["Justin Moeller Memorial Scholarship"]
    assert items[0]["detail_url"] == "https://bold.org/scholarships/justin-moeller-memorial-scholarship/"


def test_extract_bold_items_can_fall_back_to_detail_page_metadata():
    import scraper

    items = scraper._extract_source_specific_items(
        {
            "name": "bold_org",
            "url": "https://bold.org/scholarships/justin-moeller-memorial-scholarship/",
        },
        """
        <html>
          <head>
            <title>Justin Moeller Memorial Scholarship | Bold.org</title>
            <meta property="og:title" content="Justin Moeller Memorial Scholarship" />
            <meta property="og:description" content="Open to high school seniors only. Applicants must demonstrate leadership and community impact." />
          </head>
          <body>
            <h1>Justin Moeller Memorial Scholarship</h1>
            <p>Open to high school seniors only.</p>
          </body>
        </html>
        """,
        max_items=5,
    )

    assert len(items) == 1
    assert items[0]["title"] == "Justin Moeller Memorial Scholarship"
    assert items[0]["eligibility"] == "Open to high school seniors only. Applicants must demonstrate leadership and community impact."
    assert items[0]["detail_url"] == "https://bold.org/scholarships/justin-moeller-memorial-scholarship/"
    assert items[0]["application_url"] == "https://bold.org/scholarships/justin-moeller-memorial-scholarship/"


def test_run_scraper_uses_browser_use_when_method_is_browser_use(monkeypatch):
    import asyncio
    import scraper

    observed = {"http": 0, "playwright": 0, "browser_use": 0}

    async def fake_http_scrape(config: dict, max_items: int, session_state=None):
        observed["http"] += 1
        return [{"title": "HTTP scholarship", "source": config["name"]}]

    async def fake_playwright_scrape(*args, **kwargs):
        observed["playwright"] += 1
        return []

    async def fake_browser_use_scrape(config: dict, max_items: int):
        observed["browser_use"] += 1
        return [{"title": "Browser scholarship"}]

    monkeypatch.setenv("SCOUTSCHOLAR_ALLOW_BACKGROUND_BROWSER", "1")
    monkeypatch.setattr(scraper, "_http_scrape", fake_http_scrape)
    monkeypatch.setattr(scraper, "_playwright_scrape", fake_playwright_scrape)
    monkeypatch.setattr(scraper, "_browser_use_scrape", fake_browser_use_scrape)
    monkeypatch.setattr(scraper, "_load_session_state", lambda name: None)

    items = asyncio.run(
        scraper.run_scraper(
            {
                "name": "bold_org",
                "url": "https://example.com",
                "scrape_method": "browser_use",
            },
            5,
        )
    )

    assert items == [{"title": "Browser scholarship"}]
    assert observed["browser_use"] == 1, "_browser_use_scrape should be called when method=browser_use"
    assert observed["playwright"] <= 1, "_playwright_scrape should not be called twice"


def test_extract_structured_items_reads_json_ld_scholarship_metadata():
    import asyncio
    import scraper

    html = """
    <html>
      <head>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@type": "Scholarship",
          "name": "Hidden STEM Scholarship",
          "description": "Support for first-generation students pursuing STEM.",
          "url": "https://example.org/scholarships/hidden-stem",
          "applicationDeadline": "2026-05-01",
          "offers": {"price": "2500"}
        }
        </script>
      </head>
    </html>
    """

    items = asyncio.run(
        scraper._extract_structured_items(
            {"name": "example", "url": "https://example.org/scholarships"},
            html,
            max_items=5,
        )
    )

    assert len(items) == 1
    assert items[0]["title"] == "Hidden STEM Scholarship"
    assert items[0]["detail_url"] == "https://example.org/scholarships/hidden-stem"
    assert str(items[0]["amount"]) == "2500"
