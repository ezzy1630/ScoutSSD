from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Optional

import discord
from discord import app_commands
from discord.ext import commands

if TYPE_CHECKING:
    from repositories import (
        fetch_preparation as _fetch_preparation,
        fetch_supervisor_counts as _fetch_supervisor_counts,
        list_pending_preparations as _list_pending_preparations,
        list_source_connection_status as _list_source_connection_status,
        mark_preparation_approved as _mark_preparation_approved,
        mark_preparation_denied as _mark_preparation_denied,
    )

log = logging.getLogger("discord_bot")
log.setLevel(logging.INFO)

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = Path("/app/source_configs") if Path("/app/source_configs").exists() else REPO_ROOT / "source_configs"

REVIEW_CHANNEL_ENV = "DISCORD_REVIEW_CHANNEL_ID"
ERROR_CHANNEL_ENV = "DISCORD_ERROR_CHANNEL_ID"
DIGEST_CHANNEL_ENV = "DISCORD_DIGEST_CHANNEL_ID"
BOT_TOKEN_ENV = "DISCORD_BOT_TOKEN"

_channel_cache: Dict[str, Optional[int]] = {}


def _get_repo(module_name: str, func_name: str):
    import importlib
    mod = importlib.import_module(module_name)
    return getattr(mod, func_name)


def is_discord_configured() -> bool:
    return bool(os.getenv(BOT_TOKEN_ENV)) and bool(os.getenv(REVIEW_CHANNEL_ENV))


def _load_channel_ids() -> Dict[str, Optional[int]]:
    if _channel_cache:
        return _channel_cache
    _channel_cache["review"] = _parse_int(os.getenv(REVIEW_CHANNEL_ENV))
    _channel_cache["errors"] = _parse_int(os.getenv(ERROR_CHANNEL_ENV))
    _channel_cache["digest"] = _parse_int(os.getenv(DIGEST_CHANNEL_ENV))
    return _channel_cache


def _parse_int(value: Optional[str]) -> Optional[int]:
    if not value:
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def _get_channel(channel_id: Optional[int]) -> Optional[discord.TextChannel]:
    if channel_id is None:
        return None
    if not _bot_internal.guilds:
        return None
    for guild in _bot_internal.guilds:
        channel = guild.get_channel(channel_id)
        if isinstance(channel, discord.TextChannel):
            return channel
    return None


def _build_review_embed(prep: Dict[str, object]) -> discord.Embed:
    title = str(prep.get("title") or "Unknown Scholarship")
    source = str(prep.get("source") or "unknown")
    amount = prep.get("amount")
    deadline = prep.get("deadline")
    priority_score = prep.get("priority_score", 0)
    status = str(prep.get("status") or "unknown")
    essay_status = str(prep.get("essay_status") or "unknown")
    blocker = prep.get("blocker_reason")

    embed = discord.Embed(
        title=title,
        color=discord.Color.blue(),
    )
    embed.add_field(name="Source", value=source, inline=True)
    embed.add_field(name="Status", value=status, inline=True)
    embed.add_field(name="Priority", value=f"{priority_score:.1f}", inline=True)

    if amount is not None:
        embed.add_field(name="Amount", value=f"${amount:,}" if isinstance(amount, (int, float)) else str(amount), inline=True)
    if deadline is not None:
        embed.add_field(name="Deadline", value=str(deadline), inline=True)
    embed.add_field(name="Essay", value=essay_status, inline=True)

    if blocker:
        embed.add_field(name="Blocker", value=str(blocker)[:1024], inline=False)

    scholarship_id = prep.get("scholarship_id")
    if scholarship_id:
        embed.add_field(name="Scholarship ID", value=str(scholarship_id), inline=False)

    embed.set_footer(text=f"Preparation ID: {prep.get('id', prep.get('preparation_id', 'unknown'))}")
    return embed


class ReviewView(discord.ui.View):
    def __init__(self, preparation_id: str):
        super().__init__(timeout=None)
        self.preparation_id = preparation_id

    @discord.ui.button(label="Approve", style=discord.ButtonStyle.green, custom_id="approve_btn")
    async def approve(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(thinking=True)
        try:
            _get_repo("repositories", "mark_preparation_approved")(
                self.preparation_id, comment=f"Approved via Discord by {interaction.user}"
            )
            await interaction.followup.send(f"Approved preparation `{self.preparation_id}` for submission.", ephemeral=False)
            log.info("Preparation %s approved by %s via Discord", self.preparation_id, interaction.user)
        except Exception:
            log.exception("Error approving preparation %s", self.preparation_id)
            await interaction.followup.send("Error approving preparation. Check logs.", ephemeral=True)
        self.stop()

    @discord.ui.button(label="Deny", style=discord.ButtonStyle.red, custom_id="deny_btn")
    async def deny(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(thinking=True)
        try:
            _get_repo("repositories", "mark_preparation_denied")(
                self.preparation_id, comment=f"Denied via Discord by {interaction.user}"
            )
            await interaction.followup.send(f"Denied preparation `{self.preparation_id}`.", ephemeral=False)
            log.info("Preparation %s denied by %s via Discord", self.preparation_id, interaction.user)
        except Exception:
            log.exception("Error denying preparation %s", self.preparation_id)
            await interaction.followup.send("Error denying preparation. Check logs.", ephemeral=True)
        self.stop()

    @discord.ui.button(label="Skip", style=discord.ButtonStyle.grey, custom_id="skip_btn")
    async def skip(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(thinking=True)
        await interaction.followup.send(f"Skipped preparation `{self.preparation_id}`.", ephemeral=True)
        log.info("Preparation %s skipped by %s via Discord", self.preparation_id, interaction.user)
        self.stop()


intents = discord.Intents.default()
intents.guilds = True
intents.message_content = True

_bot_internal = commands.Bot(command_prefix="/", intents=intents)


@_bot_internal.event
async def on_ready():
    log.info("Discord bot logged in as %s (id=%s)", _bot_internal.user, _bot_internal.user.id)
    _load_channel_ids()
    try:
        synced = await _bot_internal.tree.sync()
        log.info("Synced %d slash commands", len(synced))
    except Exception:
        log.exception("Failed to sync slash commands")


@_bot_internal.tree.command(name="status", description="Show pipeline status overview")
async def cmd_status(interaction: discord.Interaction):
    await interaction.response.defer(thinking=True)
    try:
        counts = _get_repo("repositories", "fetch_supervisor_counts")()
        embed = discord.Embed(title="Pipeline Status", color=discord.Color.green())
        embed.add_field(name="Scholarships", value=str(counts.get("scholarship_count", 0)), inline=True)
        for key, value in counts.items():
            if key == "scholarship_count":
                continue
            embed.add_field(name=key.replace("_", " ").title(), value=str(value), inline=True)
        await interaction.followup.send(embed=embed)
    except Exception:
        log.exception("Error in /status")
        await interaction.followup.send("Error fetching status.", ephemeral=True)


@_bot_internal.tree.command(name="sources", description="Show source connection status")
async def cmd_sources(interaction: discord.Interaction):
    await interaction.response.defer(thinking=True)
    try:
        statuses = _get_repo("repositories", "list_source_connection_status")(SOURCE_DIR)
        if not statuses:
            await interaction.followup.send("No sources configured.")
            return
        embed = discord.Embed(title="Source Connections", color=discord.Color.blurple())
        lines: List[str] = []
        for s in statuses:
            name = s.get("source_name", "unknown")
            status = s.get("status", "unknown")
            emoji = "\u2705" if status == "connected" else "\u274c" if status == "disconnected" else "\u26a0\ufe0f"
            lines.append(f"{emoji} **{name}** — {status}")
        embed.description = "\n".join(lines)
        await interaction.followup.send(embed=embed)
    except Exception:
        log.exception("Error in /sources")
        await interaction.followup.send("Error fetching sources.", ephemeral=True)


@_bot_internal.tree.command(name="queue", description="Show pending preparations in the queue")
async def cmd_queue(interaction: discord.Interaction):
    await interaction.response.defer(thinking=True)
    try:
        preps = _get_repo("repositories", "list_pending_preparations")(limit=10)
        if not preps:
            await interaction.followup.send("No pending preparations.")
            return
        embed = discord.Embed(title="Pending Queue", color=discord.Color.orange())
        lines: List[str] = []
        for i, p in enumerate(preps, 1):
            pid = p.get("preparation_id", "?")[:8]
            score = p.get("priority_score", 0)
            status = p.get("status", "unknown")
            lines.append(f"{i}. `{pid}` — score {score:.1f} — {status}")
        embed.description = "\n".join(lines)
        await interaction.followup.send(embed=embed)
    except Exception:
        log.exception("Error in /queue")
        await interaction.followup.send("Error fetching queue.", ephemeral=True)


@_bot_internal.tree.command(name="approve", description="Approve a preparation for submission")
@app_commands.describe(preparation_id="The preparation ID to approve")
async def cmd_approve(interaction: discord.Interaction, preparation_id: str):
    await interaction.response.defer(thinking=True)
    try:
        prep = _get_repo("repositories", "fetch_preparation")(preparation_id)
        if not prep:
            await interaction.followup.send(f"Preparation `{preparation_id}` not found.", ephemeral=True)
            return
        _get_repo("repositories", "mark_preparation_approved")(
            preparation_id, comment=f"Approved via Discord /approve by {interaction.user}"
        )
        await interaction.followup.send(f"Approved preparation `{preparation_id}` for submission.")
        log.info("Preparation %s approved via /approve by %s", preparation_id, interaction.user)
    except Exception:
        log.exception("Error in /approve")
        await interaction.followup.send("Error approving preparation.", ephemeral=True)


@_bot_internal.tree.command(name="deny", description="Deny a preparation")
@app_commands.describe(preparation_id="The preparation ID to deny", comment="Reason for denial")
async def cmd_deny(interaction: discord.Interaction, preparation_id: str, comment: Optional[str] = None):
    await interaction.response.defer(thinking=True)
    try:
        prep = _get_repo("repositories", "fetch_preparation")(preparation_id)
        if not prep:
            await interaction.followup.send(f"Preparation `{preparation_id}` not found.", ephemeral=True)
            return
        _get_repo("repositories", "mark_preparation_denied")(
            preparation_id, comment=comment or f"Denied via Discord /deny by {interaction.user}"
        )
        await interaction.followup.send(f"Denied preparation `{preparation_id}`.")
        log.info("Preparation %s denied via /deny by %s", preparation_id, interaction.user)
    except Exception:
        log.exception("Error in /deny")
        await interaction.followup.send("Error denying preparation.", ephemeral=True)


async def send_review_notification(preparation_id: str) -> bool:
    if not is_discord_configured():
        log.warning("Discord not configured; skipping review notification for %s", preparation_id)
        return False

    prep = _get_repo("repositories", "fetch_preparation")(preparation_id)
    if not prep:
        log.warning("Preparation %s not found; cannot send review notification", preparation_id)
        return False

    channels = _load_channel_ids()
    channel_id = channels.get("review")
    channel = _get_channel(channel_id)
    if not channel:
        log.error("Review channel (id=%s) not found", channel_id)
        return False

    embed = _build_review_embed(prep)
    view = ReviewView(preparation_id)
    try:
        await channel.send(embed=embed, view=view)
        log.info("Sent review notification for preparation %s to channel %s", preparation_id, channel_id)
        return True
    except Exception:
        log.exception("Failed to send review notification for %s", preparation_id)
        return False


async def send_simple_message(text: str, channel: str = "errors") -> bool:
    channels = _load_channel_ids()
    channel_id = channels.get(channel)
    if not channel_id:
        log.warning("No channel ID for channel type '%s'", channel)
        return False

    ch = _get_channel(channel_id)
    if not ch:
        log.error("Channel '%s' (id=%s) not found", channel, channel_id)
        return False

    try:
        await ch.send(text[:2000])
        return True
    except Exception:
        log.exception("Failed to send message to channel '%s'", channel)
        return False


async def send_submission_result(preparation_id: str, success: bool, details: str) -> bool:
    emoji = "\u2705" if success else "\u274c"
    status_text = "succeeded" if success else "failed"
    text = f"{emoji} Submission {status_text} for preparation `{preparation_id}`\n{details[:1500]}"
    return await send_simple_message(text, channel="review")


def run_bot():
    token = os.getenv(BOT_TOKEN_ENV)
    if not token:
        log.error("DISCORD_BOT_TOKEN not set; cannot start bot")
        raise SystemExit("DISCORD_BOT_TOKEN environment variable is required")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    )

    log.info("Starting Discord bot...")
    asyncio.run(_bot_internal.start(token))


if __name__ == "__main__":
    run_bot()
