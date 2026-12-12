"""BoloFlow field-sales agent (ADK). `adk web` discovers `root_agent` from this module.

Model: env BOLOFLOW_MODEL, defaulting to GEMINI_TEXT_MODEL, so the same agent runs with the
text model for testing and with the Live model (e.g. gemini-3.8-live) for voice.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")  # never overrides variables already set in the environment

from google.adk.agents import Agent  # noqa: E402
from google.adk.agents.callback_context import CallbackContext  # noqa: E402
from google.genai import types  # noqa: E402

from .clock import now_ist  # noqa: E402
from .prompts import INSTRUCTION  # noqa: E402
from .tools import ALL_TOOLS  # noqa: E402

MODEL = os.getenv("BOLOFLOW_MODEL") or os.getenv("GEMINI_TEXT_MODEL") or "gemini-3.5-flash"

DEFAULT_STATE = {
    "actor_id": "rep_arjun",
    "actor_name": "Arjun",
    "role": "field sales rep",
    "manager_name": "Ravi",
}


def fill_session_state(callback_context: CallbackContext) -> None:
    """Fill any missing session state the tools and the instruction need.

    A gateway (or test) can pre-set these to pick another user; we only fill gaps.
    """
    state = callback_context.state
    for key, value in DEFAULT_STATE.items():
        if not state.get(key):
            state[key] = value
    if not state.get("session_id"):
        state["session_id"] = callback_context.session.id
    if not state.get("session_start"):
        state["session_start"] = datetime.now(timezone.utc).isoformat()
    # Refresh every turn so a session that crosses midnight still converts dates correctly.
    state["current_date"] = now_ist().strftime("%A, %d %B %Y (%Y-%m-%d)")
    return None


root_agent = Agent(
    name="boloflow_agent",
    model=MODEL,
    description="BoloFlow field-sales voice agent: visits, orders, payment dates, next visits, approvals.",
    instruction=INSTRUCTION,
    tools=ALL_TOOLS,
    before_agent_callback=fill_session_state,
    generate_content_config=types.GenerateContentConfig(temperature=0.2),
)
