"""Assemble application UI config (models, skills, MCP)."""

from __future__ import annotations

import logging
import os
from typing import Any

try:
    from application import utils
except ImportError:
    import utils

logger = logging.getLogger("config_service")

_APPLICATION_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MODELS = [
    "Claude 5.0 Sonnet",
    "Claude 4.6 Sonnet",
    "Claude 4.7 Opus",
    "Claude 4.6 Opus",
    "Claude 5.5 Haiku",
    "Claude 4.5 Haiku",
    "Claude 4.5 Sonnet",
    "Claude 4.5 Opus",
]

DEFAULT_MODEL = "Claude 5.0 Sonnet"


def load_capability_list(filename: str) -> list[str]:
    path = os.path.join(_APPLICATION_DIR, filename)
    return load_capability_list_from_path(path)


def load_capability_list_from_path(path: str) -> list[str]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return [
                line.strip()
                for line in f
                if line.strip() and not line.strip().startswith("#")
            ]
    except FileNotFoundError:
        logger.warning("Capability list not found: %s", path)
        return []


def _cognito_configured(config: dict[str, Any] | None = None) -> bool:
    cfg = config if config is not None else utils.load_config()
    return bool(
        (cfg.get("cognito_user_pool_id") or "").strip()
        and (cfg.get("cognito_client_id") or "").strip()
    )


def get_public_config() -> dict[str, Any]:
    """Minimal fields required before login (login screen branding)."""
    config = utils.load_config()
    return {
        "projectName": config.get("projectName", "agent"),
        "auth_mode": "cognito" if _cognito_configured(config) else "local",
    }


def get_application_config(user_id: str | None = None) -> dict[str, Any]:
    """Full UI capability catalogs. Call only for authenticated sessions."""
    skills_path = utils.ensure_user_skills_list(user_id) if user_id else os.path.join(
        _APPLICATION_DIR, "skills.list"
    )
    skill_options = load_capability_list_from_path(skills_path)
    logger.info("Loaded skills from %s (%d)", skills_path, len(skill_options))
    mcp_options = load_capability_list("mcp.list")
    # Prefer per-user settings.json; fall back to favorite_tools.json.
    default_skills, default_mcp = utils.get_user_tool_defaults(user_id)
    config = utils.load_config()
    default_skills = [s for s in default_skills if s in skill_options]
    default_mcp = [m for m in default_mcp if m in mcp_options]
    if not default_skills and "skill-creator" in skill_options:
        default_skills = ["skill-creator"]
    if not default_mcp:
        logger.info("No initial MCP defaults matched current capability list")
    # Per-user Settings (model / Guardrail / Memory) shared by all tasks.
    flags = utils.get_user_task_feature_flags(user_id)
    default_model = utils.get_user_preferred_model(user_id) or DEFAULT_MODEL
    if default_model not in MODELS:
        default_model = DEFAULT_MODEL
    notion_status = {"connected": False, "fresh": False}
    if user_id:
        try:
            try:
                from application import notion_auth
            except ImportError:
                import notion_auth
            notion_status = notion_auth.status_for_user(user_id)
        except Exception:
            logger.exception("Failed to load Notion status for config")
    return {
        **get_public_config(),
        "notion_connected": bool(notion_status.get("connected")),
        "notion_fresh": bool(notion_status.get("fresh")),
        "skills": skill_options,
        "mcp_servers": mcp_options,
        "models": MODELS,
        "default_model": default_model,
        "default_skills": default_skills,
        "default_mcp_servers": default_mcp,
        "default_guardrail_enabled": flags["guardrail_enabled"],
        "default_memory_enabled": flags["memory_enabled"],
    }
