# browser-use/scraper.py
import asyncio
import logging
import os
import json
from pathlib import Path
import re
from urllib.parse import urljoin, urlparse
import httpx

logger = logging.getLogger(__name__)

from browser_runtime import build_browser_kwargs
from model_router import browser_model_candidates, build_llm, env_truthy, model_provider_name, provider_api_key, provider_base_url
from session_store import SessionStore


def _background_browser_enabled() -> bool:
    return env_truthy("SCOUTSCHOLAR_ALLOW_BACKGROUND_BROWSER", default=False)


# ─── AI Cascade (used by HTTP scrape mode) ───────────────────────────────────

async def call_ai_cascade(prompt: str, max_tokens: int = 4096) -> str:
    """Cloud-primary cascade with deterministic provider fallbacks and optional local MLX last."""
    messages = [{"role": "user", "content": prompt}]

    for candidate in browser_model_candidates(task="extract", budget_tier="cheap"):
        provider = model_provider_name(candidate)
        if provider == "browser-use":
            continue
        if provider == "google":
            gemini_key = provider_api_key(provider)
            if not gemini_key:
                continue
        try:
            model = candidate.split("/", 1)[1]
            async with httpx.AsyncClient(timeout=90) as client:
                resp = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}",
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                )
                if resp.status_code == 200:
                    return resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        except Exception:
            logger.warning("Gemini model %s failed in AI cascade", candidate, exc_info=True)
            continue
        else:
            api_key = "not-needed" if provider == "mlx" else provider_api_key(provider)
            if provider != "mlx" and not api_key:
                continue
        try:
            async with httpx.AsyncClient(timeout=120) as client:
                resp = await client.post(
                    provider_base_url(provider).rstrip("/") + "/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}"} if provider != "mlx" else {},
                    json={
                        "model": candidate,
                        "messages": messages,
                        "max_tokens": max_tokens,
                    },
                )
                if resp.status_code == 200:
                    return resp.json()["choices"][0]["message"]["content"]
        except Exception:
            logger.warning("Model %s failed in AI cascade", candidate, exc_info=True)
            continue

    return "[AI_UNAVAILABLE] All model tiers exhausted."


# ─── Shared JSON parser ───────────────────────────────────────────────────────

def _parse_ai_json(raw: str) -> list:
    """Strip markdown fences and parse a JSON array from AI output."""
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        # drop first line (```json or ```) and last line (```)
        inner = lines[1:]
        if inner and inner[-1].strip() == "```":
            inner = inner[:-1]
        cleaned = "\n".join(inner).strip()
    try:
        result = json.loads(cleaned)
        return result if isinstance(result, list) else []
    except Exception:
        logger.warning("Failed to parse AI JSON output", exc_info=True)
        return []


_EXTRACTION_PROMPT = """Extract scholarship listings from this webpage content.
{instructions}

Return ONLY a JSON array. Each element must have:
- title (string, required)
- amount (number in USD, or null)
- deadline (ISO date YYYY-MM-DD, or null)
- description (string, 2-3 sentences)
- eligibility (string, or null)
- essay_prompt (string if essay required, else null)
- word_limit (number if specified, else null)
- category (string, default "general")
- listing_url (string, page where the listing was found)
- detail_url (string, canonical scholarship detail page if available, else null)
- application_url (string, best application destination candidate if available, else null)
- source_url (string, fallback URL if nothing else is available)

Extract up to {max_items} scholarships. Return ONLY the JSON array, no markdown, no explanation.

Webpage content:
{content}"""


def _safe_json_loads(raw: str):
    try:
        return json.loads(raw)
    except Exception:
        logger.warning("Failed to parse JSON from raw input", exc_info=True)
        return None


def _flatten_json_ld(payload):
    if isinstance(payload, list):
        for entry in payload:
            yield from _flatten_json_ld(entry)
        return
    if isinstance(payload, dict):
        graph = payload.get("@graph")
        if graph:
            yield from _flatten_json_ld(graph)
        yield payload


def _title_from_path(path: str) -> str:
    slug = path.rstrip("/").split("/")[-1]
    if not slug or slug in {"", "/"}:
        return ""
    cleaned = slug.replace("-", " ").replace("_", " ").strip()
    if not cleaned:
        return ""
    return cleaned.title()


def _json_ld_to_item(node: dict, config: dict, page_url: str) -> dict | None:
    node_type = node.get("@type")
    type_text = " ".join(node_type) if isinstance(node_type, list) else str(node_type or "")
    lowered_type = type_text.lower()
    if "scholar" not in lowered_type and "grant" not in lowered_type and "fellowship" not in lowered_type and "award" not in lowered_type:
        return None

    title = str(node.get("name") or node.get("title") or "").strip()
    if not title:
        return None

    url_value = node.get("url") or node.get("mainEntityOfPage")
    if isinstance(url_value, dict):
        url_value = url_value.get("@id") or url_value.get("url")
    detail_url = str(url_value or page_url)
    application_url = (
        node.get("applicationUrl")
        or node.get("applicationURL")
        or node.get("application")
        or node.get("entryPoint")
        or detail_url
    )
    if isinstance(application_url, dict):
        application_url = application_url.get("@id") or application_url.get("url")
    eligibility = node.get("eligibility") or node.get("audience")
    if isinstance(eligibility, dict):
        eligibility = eligibility.get("name") or eligibility.get("description")
    offer = node.get("offers") or {}
    if isinstance(offer, list):
        offer = offer[0] if offer else {}
    amount = node.get("amount") or node.get("price")
    if amount is None and isinstance(offer, dict):
        amount = offer.get("price")
        if amount is None and isinstance(offer.get("priceSpecification"), dict):
            amount = offer["priceSpecification"].get("price")

    deadline = node.get("applicationDeadline") or node.get("deadline") or node.get("expires")
    essay_prompt = node.get("essayPrompt") or node.get("essay_prompt")
    word_limit = node.get("wordLimit") or node.get("maximumWords") or node.get("word_count")
    description = str(node.get("description") or "").strip()
    if not description:
        description = title

    return _normalize_item_urls(
        {
            "title": title,
            "amount": amount,
            "deadline": deadline,
            "description": description,
            "eligibility": eligibility,
            "essay_prompt": essay_prompt,
            "word_limit": word_limit,
            "category": str(node.get("category") or "general"),
            "listing_url": str(page_url),
            "detail_url": str(detail_url),
            "application_url": str(application_url or detail_url),
            "source_url": str(node.get("sourceUrl") or detail_url or page_url),
        },
        config,
    )


def _extract_json_ld_items(config: dict, html: str, *, max_items: int) -> list[dict]:
    try:
        from bs4 import BeautifulSoup
    except Exception:
        logger.error("Failed to import BeautifulSoup for JSON-LD extraction", exc_info=True)
        return []

    soup = BeautifulSoup(html, "html.parser")
    items: list[dict] = []
    seen: set[str] = set()
    page_url = str(config.get("url", ""))

    for script in soup.find_all("script", attrs={"type": re.compile(r"ld\+json", re.IGNORECASE)}):
        raw = script.string or script.get_text(" ", strip=True)
        if not raw:
            continue
        payload = _safe_json_loads(raw)
        if payload is None:
            continue
        for node in _flatten_json_ld(payload):
            if not isinstance(node, dict):
                continue
            item = _json_ld_to_item(node, config, page_url)
            if not item:
                continue
            key = str(item.get("source_url") or item.get("detail_url") or item.get("title") or "")
            if key in seen:
                continue
            seen.add(key)
            items.append(item)
            if len(items) >= max_items:
                return items
    return items


def _extract_link_cluster_items(config: dict, html: str, *, max_items: int) -> list[dict]:
    try:
        from bs4 import BeautifulSoup
    except Exception:
        logger.error("Failed to import BeautifulSoup for link cluster extraction", exc_info=True)
        return []

    soup = BeautifulSoup(html, "html.parser")
    items: list[dict] = []
    seen: set[str] = set()
    page_url = str(config.get("url", ""))
    keywords = ("scholarship", "scholarships", "award", "fellowship", "grant", "bursary")
    generic_titles = {"apply", "learn more", "view details", "details", "read more", "next", "previous"}

    for anchor in soup.find_all("a", href=True):
        href = urljoin(page_url, anchor["href"])
        text = " ".join(anchor.get_text(" ", strip=True).split())
        lowered_text = text.lower()
        lowered_href = href.lower()
        if not text or lowered_text in generic_titles:
            continue
        if not any(keyword in lowered_text or keyword in lowered_href for keyword in keywords):
            continue

        title = text.split(" | ", 1)[0].strip(" -")
        if not title:
            title = _title_from_path(urlparse(href).path)
        if not title:
            continue
        if href in seen:
            continue

        seen.add(href)
        items.append(
            _normalize_item_urls(
                {
                    "title": title,
                    "description": text or title,
                    "eligibility": None,
                    "essay_prompt": None,
                    "word_limit": None,
                    "amount": None,
                    "deadline": None,
                    "category": "general",
                    "listing_url": page_url,
                    "detail_url": href,
                    "application_url": href,
                    "source_url": href,
                },
                config,
            )
        )
        if len(items) >= max_items:
            return items

    return items


async def _discover_sitemap_items(config: dict, *, max_items: int) -> list[dict]:
    page_url = str(config.get("url") or "")
    parsed = urlparse(page_url)
    if not parsed.scheme or not parsed.netloc:
        return []

    origin = f"{parsed.scheme}://{parsed.netloc}"
    robots_url = f"{origin}/robots.txt"
    candidate_sitemaps: list[str] = [f"{origin}/sitemap.xml"]

    try:
        async with httpx.AsyncClient(
            timeout=20,
            follow_redirects=True,
            verify=env_truthy("SCOUTSCHOLAR_ALLOW_INSECURE_TLS", default=False),
        ) as client:
            robots = await client.get(robots_url)
            if robots.status_code == 200:
                for line in robots.text.splitlines():
                    if line.lower().startswith("sitemap:"):
                        candidate = line.split(":", 1)[1].strip()
                        if candidate:
                            candidate_sitemaps.append(candidate)

            items: list[dict] = []
            seen: set[str] = set()
            for sitemap_url in candidate_sitemaps[:3]:
                try:
                    response = await client.get(sitemap_url)
                except Exception:
                    logger.warning("Failed to fetch sitemap %s", sitemap_url, exc_info=True)
                    continue
                if response.status_code != 200:
                    continue
                for loc in re.findall(r"<loc>(.*?)</loc>", response.text, flags=re.IGNORECASE | re.DOTALL):
                    loc = loc.strip()
                    if not loc or loc in seen:
                        continue
                    lowered = loc.lower()
                    if parsed.netloc not in urlparse(loc).netloc.lower():
                        continue
                    if not any(keyword in lowered for keyword in ("scholarship", "award", "fellowship", "grant")):
                        continue
                    seen.add(loc)
                    title = _title_from_path(urlparse(loc).path)
                    if not title:
                        continue
                    items.append(
                        _normalize_item_urls(
                            {
                                "title": title,
                                "description": title,
                                "eligibility": None,
                                "essay_prompt": None,
                                "word_limit": None,
                                "amount": None,
                                "deadline": None,
                                "category": "general",
                                "listing_url": page_url,
                                "detail_url": loc,
                                "application_url": loc,
                                "source_url": loc,
                            },
                            config,
                        )
                    )
                    if len(items) >= max_items:
                        return items
            return items
    except Exception:
        logger.error("Failed to discover sitemap items for %s", page_url, exc_info=True)
        return []


async def _extract_structured_items(config: dict, html: str, *, max_items: int) -> list[dict]:
    items: list[dict] = []
    seen: set[str] = set()

    for batch in (
        _extract_json_ld_items(config, html, max_items=max_items),
        _extract_link_cluster_items(config, html, max_items=max_items),
    ):
        for item in batch:
            key = str(item.get("source_url") or item.get("detail_url") or item.get("title") or "")
            if key in seen:
                continue
            seen.add(key)
            items.append(item)
            if len(items) >= max_items:
                return items

    if not items:
        sitemap_items = await _discover_sitemap_items(config, max_items=max_items)
        for item in sitemap_items:
            key = str(item.get("source_url") or item.get("detail_url") or item.get("title") or "")
            if key in seen:
                continue
            seen.add(key)
            items.append(item)
            if len(items) >= max_items:
                break

    return items


# ─── HTTP scrape mode (static HTML sites) ────────────────────────────────────

def _cookies_from_storage_state(session_state: dict | None) -> dict[str, str]:
    if not session_state:
        return {}
    cookies = {}
    for cookie in session_state.get("cookies", []):
        name = cookie.get("name")
        value = cookie.get("value")
        if name and value is not None:
            cookies[str(name)] = str(value)
    return cookies


def _is_generic_application_url(source_name: str, url: str | None) -> bool:
    if not url:
        return True

    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path.rstrip("/") or "/"

    if source_name == "scholarships360" and host == "app.scholarships360.org":
        return path in {"/", "/login", "/signup", "/register"}

    if source_name == "bold_org" and host in {"bold.org", "www.bold.org", "app.bold.org"}:
        return path in {
            "/login",
            "/apply",
            "/apply/",
            "/signup",
            "/register",
            "/join",
            "/onboarding",
            "/onboarding/profile",
            "/profile",
        }

    if source_name == "fastweb" and host in {"fastweb.com", "www.fastweb.com"}:
        return path in {"/", "/login", "/signup", "/register"}

    return False


def _normalize_item_urls(item: dict, config: dict) -> dict:
    normalized = dict(item)
    source_name = str(config.get("name", "unknown"))
    listing_url = normalized.get("listing_url") or normalized.get("source_url") or config.get("url")
    detail_url = normalized.get("detail_url") or listing_url
    application_url = normalized.get("application_url")

    if _is_generic_application_url(source_name, application_url):
        application_url = detail_url

    normalized["source"] = source_name
    normalized["listing_url"] = listing_url
    normalized["detail_url"] = detail_url
    normalized["application_url"] = application_url or detail_url
    normalized["source_url"] = normalized.get("source_url") or normalized["application_url"] or detail_url or listing_url
    if _is_generic_application_url(source_name, normalized["source_url"]):
        normalized["source_url"] = normalized["application_url"] or detail_url or listing_url
    normalized.setdefault("url_status", "candidate")
    return normalized


def _extract_source_specific_items(config: dict, html: str, *, max_items: int) -> list[dict]:
    source_name = str(config.get("name", ""))
    if source_name == "scholarships360":
        return _extract_scholarships360_items(config, html, max_items=max_items)
    if source_name == "bold_org":
        return _extract_bold_items(config, html, max_items=max_items)
    return []


def _extract_scholarships360_items(config: dict, html: str, *, max_items: int) -> list[dict]:
    try:
        from bs4 import BeautifulSoup
    except Exception:
        logger.error("Failed to import BeautifulSoup for Scholarships360 extraction", exc_info=True)
        return []

    soup = BeautifulSoup(html, "html.parser")
    items: list[dict] = []
    seen: set[str] = set()

    for anchor in soup.find_all("a", href=True):
        href = urljoin(str(config.get("url", "")), anchor["href"])
        if "/scholarships/search/" not in href:
            continue
        if href.rstrip("/") == "https://scholarships360.org/scholarships/search":
            continue
        text = " ".join(anchor.get_text(" ", strip=True).split())
        if not text or text.lower() in {"quick apply", "apply", "get started", "find scholarships", "search all scholarships"}:
            continue

        title = re.split(r"\bthis scholarship has been verified\b", text, flags=re.IGNORECASE)[0].strip(" -")
        if not title or href in seen:
            continue
        seen.add(href)
        items.append(
            _normalize_item_urls(
                {
                    "title": title,
                    "description": text,
                    "listing_url": config.get("url"),
                    "detail_url": href,
                    "application_url": href,
                    "source_url": href,
                    "eligibility": None,
                    "essay_prompt": None,
                    "word_limit": None,
                    "amount": None,
                    "deadline": None,
                    "category": "general",
                },
                config,
            )
        )
        if len(items) >= max_items:
            break

    return items


def _extract_bold_items(config: dict, html: str, *, max_items: int) -> list[dict]:
    try:
        from bs4 import BeautifulSoup
    except Exception:
        logger.error("Failed to import BeautifulSoup for Bold.org extraction", exc_info=True)
        return []

    soup = BeautifulSoup(html, "html.parser")
    items: list[dict] = []
    seen: set[str] = set()
    generic_titles = {
        "view scholarship",
        "view details",
        "learn more",
        "read more",
        "details",
        "apply",
        "apply now",
    }

    def title_from_path(path: str) -> str | None:
        slug = path.rstrip("/").split("/")[-1]
        if not slug or slug.endswith("scholarships") or slug in {"apply", "login", "signup", "register"}:
            return None
        if not any(keyword in slug for keyword in ("scholarship", "award", "fellowship", "grant")):
            return None
        return slug.replace("-", " ").title()

    for anchor in soup.find_all("a", href=True):
        href = urljoin(str(config.get("url", "")), anchor["href"])
        parsed = urlparse(href)
        path = parsed.path.rstrip("/") or "/"
        if not path.startswith("/scholarships/") or path == "/scholarships":
            continue
        if path.startswith("/scholarships/by-"):
            continue
        if path.split("/")[-1].endswith("scholarships"):
            continue

        text = " ".join(anchor.get_text(" ", strip=True).split())
        if not text or text.lower() in {"next page", "scholarships", "by major"}:
            continue

        title = text.split(" Funded by ", 1)[0].strip(" -")
        if title.lower() in generic_titles:
            title = title_from_path(path) or ""
        if not title or href in seen:
            continue
        seen.add(href)
        items.append(
            _normalize_item_urls(
                {
                    "title": title,
                    "description": text,
                    "listing_url": config.get("url"),
                    "detail_url": href,
                    "application_url": href,
                    "source_url": href,
                    "eligibility": None,
                    "essay_prompt": None,
                    "word_limit": None,
                    "amount": None,
                    "deadline": None,
                    "category": "general",
                },
                config,
            )
        )
        if len(items) >= max_items:
            break

    if not items:
        page_url = str(config.get("url", ""))
        parsed = urlparse(page_url)
        path = parsed.path.rstrip("/") or "/"
        if path.startswith("/scholarships/") and path not in {"", "/scholarships"} and not path.startswith("/scholarships/by-"):
            title = ""
            for selector in [
                ("meta", {"property": "og:title"}),
                ("meta", {"name": "twitter:title"}),
                ("title", {}),
                ("h1", {}),
            ]:
                tag = soup.find(selector[0], selector[1])
                if not tag:
                    continue
                if selector[0] == "meta":
                    title = str(tag.get("content") or "").strip()
                else:
                    title = " ".join(tag.get_text(" ", strip=True).split())
                if title:
                    break

            description = ""
            for selector in [
                ("meta", {"property": "og:description"}),
                ("meta", {"name": "twitter:description"}),
                ("meta", {"name": "description"}),
            ]:
                tag = soup.find(selector[0], selector[1])
                if not tag:
                    continue
                description = str(tag.get("content") or "").strip()
                if description:
                    break

            if title:
                items.append(
                    _normalize_item_urls(
                        {
                            "title": title,
                            "description": description or title,
                            "listing_url": config.get("url"),
                            "detail_url": page_url,
                            "application_url": page_url,
                            "source_url": page_url,
                            "eligibility": description or None,
                            "essay_prompt": None,
                            "word_limit": None,
                            "amount": None,
                            "deadline": None,
                            "category": "general",
                        },
                        config,
                    )
                )

    return items


async def _http_scrape(config: dict, max_items: int, session_state: dict | None = None) -> list:
    url = config.get("url", "")
    instructions = config.get(
        "scrape_instructions", "Extract all scholarship listings."
    )
    cookies = _cookies_from_storage_state(session_state)

    try:
        async with httpx.AsyncClient(
            timeout=30,
            follow_redirects=True,
            verify=env_truthy("SCOUTSCHOLAR_ALLOW_INSECURE_TLS", default=False),
        ) as client:
            resp = await client.get(
                url,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                        "AppleWebKit/537.36"
                    )
                },
                cookies=cookies,
            )
        if resp.status_code != 200:
            return []
        html = resp.text
    except Exception:
        logger.error("HTTP scrape failed for %s", url, exc_info=True)
        return []

    source_items = _extract_source_specific_items(config, html, max_items=max_items)
    if source_items:
        return source_items[:max_items]

    structured_items = await _extract_structured_items(config, html, max_items=max_items)
    if structured_items:
        return structured_items[:max_items]

    prompt = _EXTRACTION_PROMPT.format(
        instructions=instructions, max_items=max_items, content=html[:40000]
    )
    raw = await call_ai_cascade(prompt, max_tokens=4096)
    if "[AI_UNAVAILABLE]" in raw:
        return []

    items = _parse_ai_json(raw)
    return [_normalize_item_urls(item, config) for item in items[:max_items]]


# ─── Browser-Use scrape mode (JS-heavy / login-walled sites) ─────────────────

def _build_browser_llm():
    """Return a Browser-Use-native LLM wrapper using the configured cloud-primary route."""
    for candidate in browser_model_candidates(task="agent", budget_tier="cheap"):
        try:
            return build_llm(candidate, temperature=0)
        except Exception:
            logger.warning("Failed to build browser LLM from candidate %s", candidate, exc_info=True)
            continue

    return None


async def _browser_use_scrape(config: dict, max_items: int) -> list:
    """Use Browser-Use Agent to scrape a JS-rendered scholarship page."""
    llm = _build_browser_llm()
    if llm is None:
        # No LLM available, degrade gracefully to HTTP
        return await _http_scrape(config, max_items)

    from browser_use import Agent, Browser

    task = (
        f"Go to {config['url']}.\n\n"
        f"{config.get('scrape_instructions', 'Find all scholarship listings on this page.')}\n\n"
        f"For each scholarship collect: title, amount (USD number or null), deadline (YYYY-MM-DD or null), "
        f"description (2-3 sentences), eligibility, essay_prompt (or null), word_limit (number or null), "
        f"listing_url, detail_url, application_url, and source_url.\n\n"
        f"Extract up to {max_items} scholarships. "
        f"Return ONLY a JSON array of objects. No markdown, no explanation — raw JSON only."
    )

    items = []
    try:
        result = await _run_browser_agent(task=task, llm=llm, timeout_seconds=45)

        raw = ""
        if hasattr(result, "final_result") and callable(result.final_result):
            raw = result.final_result() or ""
        elif hasattr(result, "final_result"):
            raw = str(result.final_result) or ""

        items = _parse_ai_json(raw)

        # Fallback: check last history entry if agent didn't produce clean JSON
        if not items and hasattr(result, "history") and result.history:
            last = result.history[-1]
            candidate = getattr(last, "result", None) or getattr(last, "content", None)
            if candidate:
                items = _parse_ai_json(str(candidate))

    except Exception:
        logger.warning("Browser-Use scrape failed for %s, falling back to HTTP", config.get("url"), exc_info=True)
        items = await _http_scrape(config, max_items)

    return [_normalize_item_urls(item, config) for item in items[:max_items]]


def _default_session_store() -> SessionStore:
    repo_root = Path(__file__).resolve().parents[1]
    data_dir = Path("/app/data") if Path("/app/data").exists() else repo_root / "docker-data/browser-use"
    return SessionStore(data_dir / "sessions")


def _load_session_state(source_name: str) -> dict | None:
    store = _default_session_store()
    path = store.session_path(source_name)
    if not path.exists():
        return None
    try:
        return store.load_session(source_name)
    except Exception:
        logger.error("Failed to load session state for %s", source_name, exc_info=True)
        return None


async def _playwright_scrape(config: dict, max_items: int, storage_state: dict | None = None) -> list:
    from playwright.async_api import async_playwright

    instructions = config.get("scrape_instructions", "Extract all scholarship listings.")
    try:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            context = await browser.new_context(storage_state=storage_state) if storage_state else await browser.new_context()
            page = await context.new_page()
            await page.goto(config.get("url", ""), wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(2500)
        html = await page.content()
        await context.close()
        await browser.close()
    except Exception:
        logger.error("Playwright scrape failed for %s", config.get("url"), exc_info=True)
        return []

    source_items = _extract_source_specific_items(config, html, max_items=max_items)
    if source_items:
        return source_items[:max_items]

    prompt = _EXTRACTION_PROMPT.format(
        instructions=instructions,
        max_items=max_items,
        content=html[:40000],
    )
    raw = await call_ai_cascade(prompt, max_tokens=4096)
    if "[AI_UNAVAILABLE]" in raw:
        return []

    items = _parse_ai_json(raw)
    return [_normalize_item_urls(item, config) for item in items[:max_items]]


async def _run_browser_agent(*, task: str, llm, timeout_seconds: int):
    from browser_use import Agent, Browser

    browser = Browser(**build_browser_kwargs(headless=True))
    try:
        agent = Agent(task=task, llm=llm, browser=browser, max_actions_per_step=10)
        return await asyncio.wait_for(agent.run(max_steps=25), timeout=timeout_seconds)
    finally:
        try:
            await browser.close()
        except Exception:
            logger.warning("Failed to close browser in agent runner", exc_info=True)


# ─── Public entry point ───────────────────────────────────────────────────────

async def run_scraper(config: dict, max_items: int = 20) -> list:
    """Route to browser_use or http based on source config scrape_method field."""
    method = config.get("scrape_method", "http")
    session_state = _load_session_state(config.get("name", ""))
    if not _background_browser_enabled():
        if config.get("login_required") and session_state is None:
            return []
        return await _http_scrape(config, max_items, session_state=session_state)
    if config.get("login_required"):
        if session_state is None:
            return []
        rendered_items = await _playwright_scrape(config, max_items, storage_state=session_state)
        if rendered_items:
            return rendered_items
    if method == "browser_use":
        rendered_items = await _browser_use_scrape(config, max_items)
        if rendered_items:
            return rendered_items
        return await _browser_use_scrape(config, max_items)
    return await _http_scrape(config, max_items, session_state=session_state)
