"""Run the BoloFlow demo conversation through the ADK Runner in text mode.

Needs the backend on BACKEND_URL (default http://localhost:8080) and Google Cloud ADC.
Prints every user turn, tool call, tool result and agent reply.

    python agent/tests/run_demo_text.py --reset --approve   # full demo incl. manager approval
    python agent/tests/run_demo_text.py -i                  # type your own turns
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # agent/

from boloflow_agent.agent import MODEL, root_agent  # noqa: E402  (also loads the repo .env)

import httpx  # noqa: E402
from google.adk.runners import InMemoryRunner  # noqa: E402
from google.genai import types  # noqa: E402

APP = "boloflow_agent"
USER = "rep_arjun"

DEMO_TURNS = [
    "Sharma Traders visit ho gaya. 20 cartons Masala Oats, 5% discount chahiye. "
    "Payment 15 tareekh tak. Next visit Monday ko rakh do.",
    "1kg",
    "haan, 14 abhi bhej do, baaki 6 backorder kar do",
    "haan",
]
FOLLOW_UP_AFTER_APPROVAL = "approval ka kya hua?"
MAX_EXTRA_YES = 2  # if the agent asks for confirmation again, answer "haan" at most this often

BACKEND = os.getenv("BACKEND_URL", "http://localhost:8080").rstrip("/")


def short(obj, limit=400) -> str:
    text = json.dumps(obj, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[:limit] + "…"


async def send(runner, session_id: str, text: str) -> tuple[str, list[str]]:
    """Send one user turn; print tool calls/results and the agent's reply."""
    print(f"\n👤 USER: {text}")
    reply, tools = [], []
    msg = types.Content(role="user", parts=[types.Part(text=text)])
    t0 = time.perf_counter()
    async for event in runner.run_async(user_id=USER, session_id=session_id, new_message=msg):
        for call in event.get_function_calls():
            tools.append(call.name)
            print(f"   🔧 {call.name}({short(call.args)})")
        for resp in event.get_function_responses():
            print(f"   ↩  {resp.name} → {short(resp.response)}")
        if event.content and event.content.parts and event.author != "user":
            texts = [p.text.strip() for p in event.content.parts if p.text and not p.thought]
            if any(texts):
                reply.append(" ".join(t for t in texts if t))
                print(f"🤖 AGENT ({time.perf_counter() - t0:.1f} s): {reply[-1]}")
    return reply, tools


def backend(method: str, path: str, **kw):
    r = httpx.request(method, BACKEND + path, timeout=10, **kw)
    r.raise_for_status()
    return r.json()


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="POST /admin/reset first (uses ADMIN_KEY)")
    ap.add_argument("--approve", action="store_true",
                    help="after the demo, approve mgr_ravi's pending approvals and ask the agent")
    ap.add_argument("-i", "--interactive", action="store_true", help="type your own turns")
    args = ap.parse_args()

    try:
        backend("GET", "/health")
    except httpx.HTTPError as exc:
        print(f"Backend not reachable at {BACKEND}: {exc}")
        return 1
    if args.reset:
        backend("POST", "/admin/reset", headers={"X-Admin-Key": os.getenv("ADMIN_KEY", "")})
        print("Backend reset to demo seed.")

    runner = InMemoryRunner(agent=root_agent, app_name=APP)
    session = await runner.session_service.create_session(app_name=APP, user_id=USER)
    print(f"Model: {MODEL} · backend: {BACKEND} · session: {session.id}")

    if args.interactive:
        while True:
            try:
                text = input("\nyou> ").strip()
            except (EOFError, KeyboardInterrupt):
                return 0
            if text:
                await send(runner, session.id, text)

    all_tools: list[str] = []
    final_reply: list[str] = []
    turns = DEMO_TURNS + ["haan"] * MAX_EXTRA_YES  # extra "haan" only if the agent asks again
    for turn in turns:
        if "finish_task" in all_tools:
            break
        reply, tools = await send(runner, session.id, turn)
        all_tools += tools
        final_reply = reply

    if args.approve:
        pending = backend("GET", "/approvals", params={"status": "pending", "manager_id": "mgr_ravi"})
        for a in pending:
            backend("POST", f"/approvals/{a['approval_id']}/decision",
                    json={"decision": "approved", "comment": "OK for this festive order",
                          "actor_id": "mgr_ravi", "session_id": "demo-script-manager"})
            print(f"\n🧑‍💼 MANAGER approved {a['approval_id']}: {a['summary']}")
        await send(runner, session.id, FOLLOW_UP_AFTER_APPROVAL)

    # ---- outcome check against the backend ----
    print("\n==== RESULT ====")
    state = (await runner.session_service.get_session(app_name=APP, user_id=USER,
                                                      session_id=session.id)).state
    audit = backend("GET", "/audit", params={"session_id": state.get("session_id")})
    print("Writes:", [(e["endpoint"], e["response_status"]) for e in audit])
    print("Metrics:", short(backend("GET", "/metrics/summary")))
    expected = ["log_visit", "create_order", "set_payment_due", "schedule_visit", "finish_task"]
    missing = [t for t in expected if t not in all_tools]
    print("All demo tools called ✅" if not missing else f"Missing tool calls ❌ {missing}")
    final = " ".join(final_reply).lower()
    checks = {
        "final summary said exactly once": len(final_reply) == 1,
        "approver named (Ravi)": "ravi" in final,
        "no 'aapki limit' / 'your limit'": "aapki limit" not in final and "your limit" not in final,
    }
    for name, ok in checks.items():
        print(f"{'✅' if ok else '❌'} {name}")
    return 0 if not missing and all(checks.values()) else 2


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
