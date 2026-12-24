#!/usr/bin/env python3
"""Meeting Notes Agent v2 — structured summary + creative AI layer.

Base layer (always works, no key, stdlib only): transparent marker rules
classify decisions / actions / questions / notes, then add a meeting
health score, risk flags, action priorities, owner workload and a
ready-to-send follow-up email draft.

AI layer (optional, --ai): sends the notes to any OpenAI-compatible
chat model — a local model such as Inkling 2 Mini through Ollama
(http://localhost:11434/v1, model "inkling-2-mini"), or a hosted API
via AI_API_KEY / AI_BASE_URL / AI_MODEL environment variables. The AI
adds a creative executive summary, hidden risks, and a suggested next
agenda. If no model is reachable, it falls back to the base layer and
says so — it never invents decisions that are not in the notes.
"""
import argparse
import json
import os
import re
import sys
import urllib.request
from collections import Counter
from datetime import date
from pathlib import Path

ACTION_MARKERS = ("action:", "todo:", "to-do:", "task:", "follow up:", "follow-up:")
DECISION_MARKERS = ("decision:", "decided:", "agreed:", "approved:")
QUESTION_MARKERS = ("question:", "open question:", "q:")
DUE_RE = re.compile(r"\bby\s+(\d{4}-\d{2}-\d{2})\b", re.I)
OWNER_RE = re.compile(r"@([A-Za-z][\w.-]*)")
WILL_RE = re.compile(r"^([A-Z][a-z]+)\s+will\s+(.+)$")
RISK_WORDS = ("blocked", "blocker", "delay", "delayed", "risk", "budget",
              "overdue", "waiting", "stuck", "urgent", "asap", "problem")
URGENT_WORDS = ("urgent", "asap", "immediately", "today", "critical")


def clean(line):
    return line.strip().lstrip("-*•0123456789. ").strip()


def strip_marker(text, markers):
    low = text.lower()
    for m in markers:
        if low.startswith(m):
            return text[len(m):].strip()
    return text


def parse_notes(text):
    result = {"title": None, "decisions": [], "actions": [], "questions": [], "notes": []}
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#") and result["title"] is None:
            result["title"] = line.lstrip("#").strip()
            continue
        item = clean(line)
        low = item.lower()
        if low.startswith(DECISION_MARKERS):
            result["decisions"].append(strip_marker(item, DECISION_MARKERS))
        elif low.startswith(ACTION_MARKERS) or WILL_RE.match(item):
            body = strip_marker(item, ACTION_MARKERS)
            owner_m = OWNER_RE.search(body)
            owner = owner_m.group(1) if owner_m else None
            if owner is None:
                will_m = WILL_RE.match(body)
                if will_m:
                    owner = will_m.group(1)
            due_m = DUE_RE.search(body)
            result["actions"].append({
                "task": body,
                "owner": owner,
                "due": due_m.group(1) if due_m else None,
            })
        elif low.startswith(QUESTION_MARKERS) or item.endswith("?"):
            result["questions"].append(strip_marker(item, QUESTION_MARKERS))
        else:
            result["notes"].append(item)
    return result


def action_priority(action, today=None):
    """High / Medium / Low from urgency words and due-date distance."""
    today = today or date.today()
    text = action["task"].lower()
    if any(w in text for w in URGENT_WORDS):
        return "High"
    if action["due"]:
        try:
            days = (date.fromisoformat(action["due"]) - today).days
        except ValueError:
            days = None
        if days is not None:
            if days <= 3:
                return "High"
            if days <= 14:
                return "Medium"
    return "Low" if action["owner"] else "Medium"


def risk_flags(parsed):
    flags = []
    everything = (parsed["decisions"] + parsed["questions"] + parsed["notes"]
                  + [a["task"] for a in parsed["actions"]])
    for item in everything:
        hits = [w for w in RISK_WORDS if w in item.lower()]
        if hits:
            flags.append(f"{item}  (signal: {', '.join(sorted(set(hits)))})")
    for a in parsed["actions"]:
        if not a["owner"]:
            flags.append(f"No owner assigned: {a['task']}")
        if not a["due"]:
            flags.append(f"No due date: {a['task']}")
    return flags


def health_score(parsed):
    """0-100: decisions made, actions owned+dated, questions not piling up."""
    score = 0
    if parsed["decisions"]:
        score += 30
    if parsed["actions"]:
        owned = sum(1 for a in parsed["actions"] if a["owner"])
        dated = sum(1 for a in parsed["actions"] if a["due"])
        score += round(25 * owned / len(parsed["actions"]))
        score += round(25 * dated / len(parsed["actions"]))
    if len(parsed["questions"]) <= len(parsed["decisions"]) + 1:
        score += 20
    return min(score, 100)


def follow_up_email(parsed):
    title = parsed["title"] or "our meeting"
    lines = [f"Subject: Follow-up — {title}", "",
             "Hi team,", "", "Quick recap of what we agreed:"]
    lines += [f"- Decision: {d}" for d in parsed["decisions"]] or ["- No decisions recorded"]
    lines += ["", "Action items:"]
    if parsed["actions"]:
        for a in parsed["actions"]:
            who = a["owner"] or "unassigned"
            when = a["due"] or "no date set"
            lines.append(f"- {a['task']} ({who}, due {when})")
    else:
        lines.append("- None recorded")
    if parsed["questions"]:
        lines += ["", "Still open:"]
        lines += [f"- {q}" for q in parsed["questions"]]
    lines += ["", "Please reply if anything above is wrong.", "Thanks!"]
    return "\n".join(lines)


def ai_enhance(text, model=None, base_url=None, api_key=None, timeout=60):
    """Ask an OpenAI-compatible model for a creative layer. Returns dict or None."""
    base_url = (base_url or os.environ.get("AI_BASE_URL")
                or "http://localhost:11434/v1").rstrip("/")
    model = model or os.environ.get("AI_MODEL") or "inkling-2-mini"
    api_key = api_key or os.environ.get("AI_API_KEY") or os.environ.get("OPENAI_API_KEY") or "local"
    prompt = (
        "You are a sharp chief-of-staff. Read these meeting notes and reply "
        "with ONLY a JSON object with keys: executive_summary (2 creative "
        "sentences), hidden_risks (list of strings), next_agenda (list of "
        "strings), energy_read (one line on team mood). Use only facts in "
        "the notes; do not invent decisions, names or dates.\n\nNOTES:\n" + text)
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.4,
    }).encode()
    req = urllib.request.Request(
        base_url + "/chat/completions", data=payload,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {api_key}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode())
        content = data["choices"][0]["message"]["content"]
        start, end = content.find("{"), content.rfind("}")
        return json.loads(content[start:end + 1])
    except Exception:
        return None


def render(parsed, ai=None, ai_requested=False):
    score = health_score(parsed)
    lines = [f"# {parsed['title'] or 'Meeting summary'}", "",
             f"**Meeting health score: {score}/100**", ""]
    if ai:
        lines += ["## AI executive summary", ai.get("executive_summary", ""), ""]
        if ai.get("energy_read"):
            lines += [f"*Team energy: {ai['energy_read']}*", ""]
    elif ai_requested:
        lines += ["## AI executive summary",
                  "_AI model not reachable — showing rule-based summary only. "
                  "Start Ollama with inkling-2-mini or set AI_API_KEY._", ""]
    lines.append("## Decisions")
    lines += [f"- {d}" for d in parsed["decisions"]] or ["- None recorded"]
    lines += ["", "## Action items"]
    if parsed["actions"]:
        for a in parsed["actions"]:
            suffix = f" [priority: {action_priority(a)}]"
            if a["owner"]:
                suffix += f" (owner: {a['owner']})"
            if a["due"]:
                suffix += f" (due: {a['due']})"
            lines.append(f"- [ ] {a['task']}{suffix}")
    else:
        lines.append("- None recorded")
    owners = Counter(a["owner"] for a in parsed["actions"] if a["owner"])
    if owners:
        lines += ["", "## Owner workload"]
        lines += [f"- {name}: {n} action(s)" for name, n in owners.most_common()]
    lines += ["", "## Open questions"]
    lines += [f"- {q}" for q in parsed["questions"]] or ["- None recorded"]
    flags = risk_flags(parsed)
    if ai and ai.get("hidden_risks"):
        flags += [f"AI spotted: {r}" for r in ai["hidden_risks"]]
    lines += ["", "## Risk flags"]
    lines += [f"- {f}" for f in flags] or ["- None spotted"]
    if ai and ai.get("next_agenda"):
        lines += ["", "## Suggested next agenda (AI)"]
        lines += [f"- {item}" for item in ai["next_agenda"]]
    lines += ["", "## Notes"]
    lines += [f"- {n}" for n in parsed["notes"]] or ["- None recorded"]
    lines += ["", "## Follow-up email draft", "```", follow_up_email(parsed), "```"]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("notes", help="plain-text / markdown meeting notes file")
    ap.add_argument("--out", help="write summary to this file instead of stdout")
    ap.add_argument("--ai", action="store_true",
                    help="add AI creative layer (local Ollama inkling-2-mini by default)")
    ap.add_argument("--model", help="AI model name (default: $AI_MODEL or inkling-2-mini)")
    args = ap.parse_args(argv)
    text = Path(args.notes).read_text(encoding="utf-8")
    ai = ai_enhance(text, model=args.model) if args.ai else None
    summary = render(parse_notes(text), ai=ai, ai_requested=args.ai)
    if args.out:
        Path(args.out).write_text(summary, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        sys.stdout.write(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
