"""Run the BoloFlow demo by VOICE through ADK's live path (Runner.run_live), like `adk web`'s mic.

Each user turn is synthesised with the Live model itself (a different voice from the agent),
streamed in real time as 16 kHz PCM, followed by silence like an open microphone. Prints the
transcripts, tool calls and the response latency: time from the end of the user's speech to
the agent's first audio. Needs the backend on BACKEND_URL and Google Cloud ADC.

    python agent/tests/run_demo_live.py --reset              # uses GEMINI_LIVE_MODEL
    python agent/tests/run_demo_live.py --save-audio out/    # also write agent replies as WAV
"""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import statistics
import sys
import time
import wave
from array import array
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "agent"))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(REPO / ".env")
os.environ["BOLOFLOW_MODEL"] = os.getenv("BOLOFLOW_MODEL") or os.environ["GEMINI_LIVE_MODEL"]

import httpx  # noqa: E402
from google import genai  # noqa: E402
from google.adk.agents.live_request_queue import LiveRequestQueue  # noqa: E402
from google.adk.agents.run_config import RunConfig  # noqa: E402
from google.adk.runners import InMemoryRunner  # noqa: E402
from google.genai import types  # noqa: E402

from boloflow_agent.agent import MODEL, VOICE, root_agent  # noqa: E402
from run_demo_text import DEMO_TURNS, FOLLOW_UP_AFTER_APPROVAL  # noqa: E402

APP, USER = "boloflow_agent", "rep_arjun"
BACKEND = os.getenv("BACKEND_URL", "http://localhost:8080").rstrip("/")
# After the manager approves: approval questions (each must trigger check_approval_updates)
# and small talk (must be answered in the same style).
NEXT_WHILE_PENDING = "Next kya hai?"  # asked while the approval is still pending
AFTER_APPROVAL = [FOLLOW_UP_AFTER_APPROVAL, "Are you sure? Ek baar check karo.", "Thank you"]
HINDI_NUMBER_WORDS = re.compile(
    r"\b(paanch|panch|chhe|chhah|saat|aath|gyarah|barah|terah|chaudah|pandrah|solah|satrah|"
    r"atharah|unnis|bees|tees|chalis|pachaas|pachas|hazaar|hazar|pratishat|teen|chaar)\b")
NOTHING_PENDING = re.compile(r"(koi|kuch bhi) pending.{0,25}nahi|nothing (is )?pending|no pending")
PROMISE = re.compile(r"bata (d|doo|du)nga|bata dungi|notify|inform you|let you know")
USER_VOICE = "Charon"         # the simulated rep's voice (different from the agent's)
IN_RATE, OUT_RATE = 16000, 24000
CHUNK_S = 0.1                 # 100 ms mic chunks
QUIET_AFTER_TURN_S = 2.5      # turn is over after turn_complete + this much quiet
TURN_TIMEOUT_S = 90
FIRST_AUDIO_TIMEOUT_S = 20


def resample_24k_to_16k(pcm: bytes) -> bytes:
    src = array("h", pcm)
    n = len(src) * 2 // 3
    out = array("h", bytes(2 * n))
    for i in range(n):
        pos = i * 1.5
        j = int(pos)
        frac = pos - j
        nxt = src[j + 1] if j + 1 < len(src) else src[j]
        out[i] = int(src[j] * (1 - frac) + nxt * frac)
    return out.tobytes()


async def synthesise(client: genai.Client, text: str) -> bytes:
    """Speak `text` with the Live model; return 16 kHz PCM16 mono."""
    cfg = types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=USER_VOICE))))
    audio = bytearray()
    async with client.aio.live.connect(model=os.environ["GEMINI_LIVE_MODEL"], config=cfg) as s:
        prompt = f"Say exactly this, naturally, in an Indian accent, and nothing else: {text}"
        await s.send_client_content(turns=types.Content(role="user", parts=[types.Part(text=prompt)]),
                                    turn_complete=True)
        async for msg in s.receive():
            sc = msg.server_content
            if sc and sc.model_turn:
                for p in sc.model_turn.parts:
                    if p.inline_data and p.inline_data.data:
                        audio += p.inline_data.data
            if sc and sc.turn_complete:
                break
    return resample_24k_to_16k(bytes(audio))


class Mic:
    """Streams queued speech in real time, and silence whenever there is nothing to say."""

    def __init__(self, queue: LiveRequestQueue):
        self.queue = queue
        self.pending = bytearray()
        self.speech_ended_at: float | None = None
        self.stopped = False

    def say(self, pcm: bytes) -> None:
        self.speech_ended_at = None
        self.pending += pcm

    async def run(self) -> None:
        chunk = int(IN_RATE * CHUNK_S) * 2
        silence = bytes(chunk)
        while not self.stopped:
            if self.pending:
                data, self.pending = bytes(self.pending[:chunk]), self.pending[chunk:]
                if not self.pending:
                    self.speech_ended_at = time.perf_counter()
            else:
                data = silence
            self.queue.send_realtime(types.Blob(data=data, mime_type=f"audio/pcm;rate={IN_RATE}"))
            await asyncio.sleep(CHUNK_S)


class Listener:
    """Consumes run_live events and tracks the current turn."""

    def __init__(self, trace: bool = False):
        self.reset_turn()
        self.all_tools: list[str] = []
        self.calls: list[tuple[str, dict]] = []
        self.error: str | None = None
        self.trace = trace
        self.t0 = time.perf_counter()

    def reset_turn(self):
        self.first_audio_at: float | None = None
        self.last_event_at = time.perf_counter()
        self.turn_complete = False
        self.user_text, self.agent_text, self.tools = [], [], []
        self.audio = bytearray()

    async def run(self, events) -> None:
        try:
            async for ev in events:
                now = time.perf_counter()
                self.last_event_at = now
                if self.trace:
                    self._trace(ev, now)
                add_transcript(self.user_text, ev.input_transcription)
                add_transcript(self.agent_text, ev.output_transcription)
                for call in ev.get_function_calls():
                    self.tools.append(f"{call.name}({dict(call.args or {})})")
                    self.calls.append((call.name, dict(call.args or {})))
                    self.all_tools.append(call.name)
                for resp in ev.get_function_responses():
                    r = resp.response or {}
                    self.tools.append(f"  ↩ {resp.name} → {r.get('status', '')} {r.get('reason', '')}".rstrip())
                if ev.content and ev.content.parts:
                    for p in ev.content.parts:
                        if p.inline_data and p.inline_data.data and "audio" in (p.inline_data.mime_type or ""):
                            if self.first_audio_at is None:
                                self.first_audio_at = now
                            self.audio += p.inline_data.data
                if ev.turn_complete:
                    self.turn_complete = True
                if ev.error_code or ev.error_message:
                    self.error = f"{ev.error_code}: {ev.error_message}"
        except Exception as exc:  # surface live-session failures instead of hanging
            self.error = f"{type(exc).__name__}: {exc}"


    def _trace(self, ev, now: float) -> None:
        bits = []
        if ev.input_transcription and ev.input_transcription.text:
            bits.append(f"in{'*' if ev.input_transcription.finished else ''}={ev.input_transcription.text!r}")
        if ev.output_transcription and ev.output_transcription.text:
            bits.append(f"out{'*' if ev.output_transcription.finished else ''}={ev.output_transcription.text!r}")
        bits += [f"CALL {c.name}" for c in ev.get_function_calls()]
        bits += [f"RESP {r.name}" for r in ev.get_function_responses()]
        if ev.content and ev.content.parts and any(p.inline_data for p in ev.content.parts):
            bits.append("audio")
        if ev.turn_complete:
            bits.append("TURN_COMPLETE")
        if ev.interrupted:
            bits.append("INTERRUPTED")
        if bits and bits != ["audio"]:
            print(f"      [{now - self.t0:6.2f}] {ev.author}: {' '.join(bits)}")


def add_transcript(parts: list[str], tr) -> None:
    """Transcripts stream as partial chunks, then once more as the finished text."""
    if not tr or not tr.text:
        return
    if tr.finished:
        parts.append("\0" + tr.text)  # marks a finished segment
    else:
        parts.append(tr.text)


def join(parts: list[str]) -> str:
    finished = [p[1:] for p in parts if p.startswith("\0")]
    text = " ".join(finished) if finished else "".join(parts)
    for junk in ("<no speech>", "{pause}"):
        text = text.replace(junk, " ")
    return " ".join(text.split())


async def one_turn(mic: Mic, lis: Listener, pcm: bytes, label: str, save_dir: Path | None, n: int):
    lis.reset_turn()
    mic.say(pcm)
    start = time.perf_counter()
    while mic.speech_ended_at is None:
        await asyncio.sleep(0.02)
    spoken_s = len(pcm) / 2 / IN_RATE
    lis.reset_turn()  # ignore anything before the user finished speaking
    end = mic.speech_ended_at
    while lis.first_audio_at is None and time.perf_counter() - end < FIRST_AUDIO_TIMEOUT_S and not lis.error:
        await asyncio.sleep(0.02)
    latency = (lis.first_audio_at - end) if lis.first_audio_at else None
    while not lis.error and time.perf_counter() - start < TURN_TIMEOUT_S:
        if lis.turn_complete and time.perf_counter() - lis.last_event_at > QUIET_AFTER_TURN_S:
            break
        await asyncio.sleep(0.05)

    print(f"\n👤 USER ({label}, {spoken_s:.1f} s audio) heard as: {join(lis.user_text) or '—'}")
    for t in lis.tools:
        print(f"   🔧 {t}")
    lat = f"{latency:.2f} s" if latency is not None else "no audio"
    print(f"🤖 AGENT (first audio after {lat}): {join(lis.agent_text) or '—'}")
    if lis.error:
        print(f"   ⚠️  {lis.error}")
    if save_dir and lis.audio:
        with wave.open(str(save_dir / f"turn{n}_agent.wav"), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(OUT_RATE), w.writeframes(bytes(lis.audio))
    return latency


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--no-approve", action="store_true")
    ap.add_argument("--save-audio", type=Path)
    ap.add_argument("--trace", action="store_true", help="print every live event as it arrives")
    args = ap.parse_args()

    http = httpx.Client(base_url=BACKEND, timeout=10)
    http.get("/health").raise_for_status()
    if args.reset:
        http.post("/admin/reset", headers={"X-Admin-Key": os.getenv("ADMIN_KEY", "")}).raise_for_status()
    if args.save_audio:
        args.save_audio.mkdir(parents=True, exist_ok=True)

    client = genai.Client()
    print(f"Agent model: {MODEL} · agent voice: {VOICE} · user voice: {USER_VOICE}")
    print("Synthesising user turns…")
    turns = DEMO_TURNS + ["haan", "haan"]
    extra = [NEXT_WHILE_PENDING] + AFTER_APPROVAL
    audio = await asyncio.gather(*(synthesise(client, t) for t in turns + extra))
    speech = dict(zip(turns + extra, audio))

    runner = InMemoryRunner(agent=root_agent, app_name=APP)
    session = await runner.session_service.create_session(app_name=APP, user_id=USER)
    queue = LiveRequestQueue()
    run_config = RunConfig(response_modalities=["AUDIO"])  # what `adk web` sends for the mic
    lis, mic = Listener(trace=args.trace), Mic(queue)
    events = runner.run_live(user_id=USER, session_id=session.id, live_request_queue=queue,
                             run_config=run_config)
    listen_task = asyncio.create_task(lis.run(events))
    mic_task = asyncio.create_task(mic.run())

    latencies: list[float] = []
    final_summary = ""
    spoken: list[str] = []            # everything the agent said, per turn
    approval_turn_checks: list[bool] = []
    small_talk_reply = ""
    next_reply, next_checked = "", False
    n = 0
    try:
        for i, text in enumerate(turns):
            if "finish_task" in lis.all_tools or lis.error:
                break
            if i >= len(DEMO_TURNS) and "finish_task" in lis.all_tools:
                break
            n += 1
            lat = await one_turn(mic, lis, speech[text], text[:40], args.save_audio, n)
            if lat is not None:
                latencies.append(lat)
            spoken.append(join(lis.agent_text))
            if any(t.startswith("finish_task(") for t in lis.tools):
                final_summary = join(lis.agent_text)

        if not lis.error and "finish_task" in lis.all_tools:
            n += 1
            lat = await one_turn(mic, lis, speech[NEXT_WHILE_PENDING], NEXT_WHILE_PENDING, args.save_audio, n)
            if lat is not None:
                latencies.append(lat)
            next_reply = join(lis.agent_text)
            spoken.append(next_reply)
            next_checked = any(t.startswith("check_approval_updates(") for t in lis.tools)

        if not args.no_approve and not lis.error:
            for a in http.get("/approvals", params={"status": "pending", "manager_id": "mgr_ravi"}).json():
                http.post(f"/approvals/{a['approval_id']}/decision", json={
                    "decision": "approved", "comment": "OK", "actor_id": "mgr_ravi"}).raise_for_status()
                print(f"\n🧑‍💼 MANAGER approved {a['approval_id']}")
            for text in AFTER_APPROVAL:
                if lis.error:
                    break
                n += 1
                lat = await one_turn(mic, lis, speech[text], text, args.save_audio, n)
                if lat is not None:
                    latencies.append(lat)
                spoken.append(join(lis.agent_text))
                if text == "Thank you":
                    small_talk_reply = join(lis.agent_text)
                else:
                    approval_turn_checks.append(any(t.startswith("check_approval_updates(") for t in lis.tools))
    finally:
        mic.stopped = True
        queue.close()
        await asyncio.sleep(0.5)
        listen_task.cancel()
        mic_task.cancel()

    print("\n==== RESULT ====")
    state = (await runner.session_service.get_session(app_name=APP, user_id=USER,
                                                      session_id=session.id)).state
    print("State filled by callback:", {k: state.get(k) for k in ("actor_id", "actor_name", "manager_name", "current_date")})
    audit = http.get("/audit", params={"session_id": state.get("session_id")}).json()
    print("Writes:", [(e["endpoint"], e["response_status"]) for e in audit])
    if latencies:
        print(f"Response latency (end of speech → first agent audio): "
              f"median {statistics.median(latencies):.2f} s, min {min(latencies):.2f} s, "
              f"max {max(latencies):.2f} s over {len(latencies)} turns")
    expected = ["log_visit", "create_order", "set_payment_due", "schedule_visit", "finish_task"]
    missing = [t for t in expected if t not in lis.all_tools]
    print("All demo tools called ✅" if not missing else f"Missing tool calls ❌ {missing}")
    if lis.error:
        print(f"Live session error ❌ {lis.error}")
    s = final_summary.lower()
    checks = {
        "summary: visit logged": "visit" in s and "log" in s,
        "summary: order + status": "order" in s and ("approval" in s or "place" in s),
        "summary: payment date (fifteen December)": "fifteen december" in s or "15 december" in s,
        "summary: next visit (Monday / fourteen December)": "monday" in s or "fourteen december" in s,
        "summary: reason with names (Arjun, Ravi, limit)": all(w in s for w in ("arjun", "ravi", "limit")),
        "summary: max 3 sentences": 0 < len([x for x in final_summary.replace("?", ".").split(".") if x.strip()]) <= 3,
    }
    everything = " ".join(spoken)
    digits = re.findall(r"\S*\d\S*", everything)
    hindi = HINDI_NUMBER_WORDS.findall(everything.lower())
    orders = [a for name, a in lis.calls if name == "create_order"]
    checks.update({
        f"spoken numbers: no digits {digits[:6] if digits else ''}": not digits,
        f"spoken numbers: no Hindi number words {hindi[:6] if hindi else ''}": not hindi,
        "create_order called once, allow_backorder=true first time":
            len(orders) == 1 and orders[0].get("allow_backorder") is True,
        "every approval question called check_approval_updates":
            args.no_approve or (len(approval_turn_checks) == 2 and all(approval_turn_checks)),
        "no promise to notify": not PROMISE.search(everything.lower()),
        "'Next kya hai?' called check_approval_updates": next_checked,
        "'Next kya hai?' mentions the pending approval and Ravi":
            "pending" in next_reply.lower() and "ravi" in next_reply.lower(),
        "never says nothing is pending while pending": not NOTHING_PENDING.search(next_reply.lower()),
        "small talk answered in Hinglish": args.no_approve or bool(re.search(
            r"\b(hai|ho|kuch|aur|batana|batayein|bataiye|ji|koi|toh|kya)\b", small_talk_reply.lower())),
    })
    for name, ok in checks.items():
        print(f"{'✅' if ok else '❌'} {name}")
    return 0 if not missing and not lis.error and all(checks.values()) else 2


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
