"""Run the manager demo through the ADK Runner (text) and time each turn.

Sets up Arjun's demo day through the backend (visit, held 5% order, payment date, next visit),
then: "Show pending approvals" → "Approve the Sharma Traders discount" → "yes" →
"Summarise today's visits". Checks the decision happens only after "yes".

    python agent/manager_agent/tests/run_demo_manager.py
    python agent/manager_agent/tests/run_demo_manager.py --model gemini-3.8-flash --location global
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "agent"))

ap = argparse.ArgumentParser()
ap.add_argument("--model")
ap.add_argument("--location")
args = ap.parse_args()
if args.model:
    os.environ["MANAGER_MODEL"] = args.model
if args.location:
    os.environ["MANAGER_LOCATION"] = args.location

from manager_agent.agent import LOCATION, MODEL, root_agent  # noqa: E402  (loads .env)

import httpx  # noqa: E402
from google.adk.runners import InMemoryRunner  # noqa: E402
from google.genai import types  # noqa: E402

APP, USER = "manager_agent", "mgr_ravi"
BACKEND = os.getenv("BACKEND_URL", "http://localhost:8080").rstrip("/")
TURNS = ["Show pending approvals", "Approve the Sharma Traders discount", "yes",
         "Summarise today's visits"]


def seed_demo_day(http: httpx.Client) -> str:
    http.post("/admin/reset", headers={"X-Admin-Key": os.getenv("ADMIN_KEY", "")}).raise_for_status()
    rep = {"session_id": "seed-rep", "actor_id": "rep_arjun"}
    http.post("/visits", json={**rep, "retailer_id": "R001", "notes": ""}).raise_for_status()
    order = http.post("/orders", json={**rep, "retailer_id": "R001", "discount_pct": 5, "allow_backorder": True,
                                       "lines": [{"sku": "P-OATS-1KG", "cartons": 20}]}).json()
    http.post("/ledger/due-dates", json={**rep, "retailer_id": "R001", "order_id": order["order_id"],
                                         "due_date": "2026-12-15"}).raise_for_status()
    http.post("/visits/schedule", json={**rep, "retailer_id": "R001", "date": "2026-12-14"}).raise_for_status()
    return order["approval_id"]


async def main() -> int:
    http = httpx.Client(base_url=BACKEND, timeout=10)
    approval_id = seed_demo_day(http)
    runner = InMemoryRunner(agent=root_agent, app_name=APP)
    session = await runner.session_service.create_session(app_name=APP, user_id=USER)
    print(f"Model: {MODEL} @ {LOCATION} · demo approval {approval_id}")

    times, decided_in_turn = [], None
    for i, text in enumerate(TURNS, 1):
        print(f"\n🧑‍💼 MANAGER: {text}")
        t0 = time.perf_counter()
        msg = types.Content(role="user", parts=[types.Part(text=text)])
        async for ev in runner.run_async(user_id=USER, session_id=session.id, new_message=msg):
            for c in ev.get_function_calls():
                print(f"   🔧 {c.name}({json.dumps(c.args, ensure_ascii=False)})")
            for r in ev.get_function_responses():
                if r.name == "decide_approval" and (r.response or {}).get("status") in ("approved", "rejected"):
                    decided_in_turn = decided_in_turn or i
            if ev.content and ev.content.parts and ev.author != "user":
                txt = " ".join(p.text.strip() for p in ev.content.parts if p.text and not p.thought).strip()
                if txt:
                    print(f"🤖 AGENT: {txt}")
        times.append(time.perf_counter() - t0)
        print(f"   ⏱  {times[-1]:.1f} s")

    status = http.get(f"/approvals/{approval_id}").json()["status"]
    order_status = http.get(f"/approvals/updates", params={"requested_by": "rep_arjun"}).json()
    print("\n==== RESULT ====")
    print(f"Response time per turn: {', '.join(f'{t:.1f}' for t in times)} s "
          f"(median {statistics.median(times):.1f} s, total {sum(times):.1f} s)")
    checks = {
        "approval decided only after 'yes' (turn 3)": decided_in_turn == 3,
        "approval is approved in the backend": status == "approved",
        "rep side sees it as placed": bool(order_status) and order_status[0]["target_status"] == "placed",
    }
    for name, ok in checks.items():
        print(f"{'✅' if ok else '❌'} {name}")
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
