"""BoloFlow manager agent (text, ADK) for Ravi. `adk web` lists it as `manager_agent`.

Model: env MANAGER_MODEL (default gemini-3.5-flash). Location: env MANAGER_LOCATION, else
GOOGLE_CLOUD_LOCATION. It has its own location so it can use a model served elsewhere (e.g.
gemini-3.8-flash at global) while the voice agent stays in asia-south1 in the same process.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")

from google.adk.agents import Agent  # noqa: E402
from google.adk.agents.callback_context import CallbackContext  # noqa: E402
from google.adk.models import Gemini  # noqa: E402
from google.genai import types  # noqa: E402

from .prompts import INSTRUCTION  # noqa: E402
from .tools import ALL_TOOLS  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30), "IST")
MODEL = os.getenv("MANAGER_MODEL") or "gemini-3.5-flash"
LOCATION = os.getenv("MANAGER_LOCATION") or os.getenv("GOOGLE_CLOUD_LOCATION") or "asia-south1"

DEFAULT_STATE = {"manager_id": "mgr_ravi", "manager_name": "Ravi"}


def fill_session_state(callback_context: CallbackContext) -> None:
    state = callback_context.state
    for key, value in DEFAULT_STATE.items():
        if not state.get(key):
            state[key] = value
    if not state.get("session_id"):
        state["session_id"] = callback_context.session.id
    state["current_date"] = datetime.now(IST).strftime("%A, %d %B %Y (%Y-%m-%d)")
    return None


root_agent = Agent(
    name="manager_agent",
    model=Gemini(model=MODEL, client_kwargs={"location": LOCATION}),
    description="BoloFlow manager assistant: pending approvals, approve/reject with confirmation, team summary.",
    instruction=INSTRUCTION,
    tools=ALL_TOOLS,
    before_agent_callback=fill_session_state,
    generate_content_config=types.GenerateContentConfig(temperature=0.2),
)
