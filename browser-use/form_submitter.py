import os
import logging
import json
from pathlib import Path

logger = logging.getLogger(__name__)


async def browser_use_submit(preparation_id: str, scholarship: dict) -> dict:
    """Submit an application using browser-use automation.

    This loads the scholarship URL, fills in the application form using
    the preparation data, and submits it.

    Returns:
        {"success": bool, "details": str, "screenshot_path": str|None}
    """
    url = scholarship.get("application_url") or scholarship.get("url") or scholarship.get("verified_live_url")
    if not url:
        return {"success": False, "details": "No application URL found", "screenshot_path": None}

    from db import get_conn

    try:
        with get_conn() as conn:
            prep = _load_preparation(conn, preparation_id)

            essay_text = prep.get("essay_text", "")
            personal_info = prep.get("personal_info_json", {})
            if isinstance(personal_info, str):
                personal_info = json.loads(personal_info)

            prompt = _build_submission_prompt(url, scholarship, prep, personal_info, essay_text)

            try:
                from submitter import _get_submitter_llm, _build_browser_kwargs
            except ImportError:
                from submitter import _get_submitter_llm, _build_browser_kwargs

            try:
                llm = _get_submitter_llm()
            except RuntimeError as e:
                return {"success": False, "details": str(e), "screenshot_path": None}

            from browser_use import Agent, Browser
            from model_router import env_truthy

            headless = env_truthy("BROWSER_USE_HEADLESS", default=True)
            browser = Browser(**_build_browser_kwargs(headless=headless))
            agent = Agent(task=prompt, llm=llm, browser=browser, max_actions_per_step=10)

            try:
                result = await agent.run(max_steps=30)
            except Exception as e:
                logger.error("Agent run failed for preparation %s: %s", preparation_id, e, exc_info=True)
                try:
                    await browser.close()
                except Exception:
                    logger.warning("Failed to close browser after submission error for %s", preparation_id, exc_info=True)
                return {"success": False, "details": str(e), "screenshot_path": None}

            screenshot_dir = os.environ.get("SCREENSHOT_DIR", "screenshots")
            os.makedirs(screenshot_dir, exist_ok=True)
            screenshot_path = os.path.join(screenshot_dir, f"submit_{preparation_id}.png")

            try:
                await browser.close()
            except Exception:
                logger.warning("Failed to close browser after submission for %s", preparation_id, exc_info=True)

            return {
                "success": True,
                "details": f"Submitted application at {url}",
                "screenshot_path": screenshot_path,
            }
    except Exception as e:
        logger.error(f"Submission failed for {preparation_id}: {e}")
        return {"success": False, "details": str(e), "screenshot_path": None}


def _load_preparation(conn, preparation_id: str) -> dict:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM application_preparations WHERE id = %s",
            (preparation_id,),
        )
        row = cur.fetchone()
        if not row:
            raise ValueError(f"Preparation {preparation_id} not found")
        cols = [desc[0] for desc in cur.description]
        return dict(zip(cols, row))


def _build_submission_prompt(url: str, scholarship: dict, prep: dict, personal_info: dict, essay_text: str) -> str:
    title = scholarship.get("title", "Unknown Scholarship")
    return f"""You are submitting a scholarship application.

Go to {url} and fill out the application form with the following information:

PERSONAL INFORMATION:
{personal_info}

ESSAY:
{essay_text}

SCHOLARSHIP: {title}

Instructions:
1. Navigate to the application form
2. Fill in all required fields using the personal information provided
3. Paste the essay into any essay/personal statement fields
4. Review all fields for accuracy
5. Submit the application
6. Take a screenshot of the confirmation page

If you encounter any issues or the form requires information not provided, stop and report what's missing."""
