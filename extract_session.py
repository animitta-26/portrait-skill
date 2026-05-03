"""Extract full conversation from Claude Code session .jsonl, plus portrait state management.

Usage:
    python extract_session.py                          # auto-detect latest session, dump messages
    python extract_session.py <session_id.jsonl>       # specific session file
    python extract_session.py --since-user-msg N       # only messages after Nth user message
    python extract_session.py --check-state            # output state JSON for Rule 2 decision chain
    python extract_session.py --update-state --added N # update .portrait_state.json after portrait run
    python extract_session.py --freq-stats             # frequency distribution of portrait entries
"""
import json
import os
import re
import sys
import io
from pathlib import Path

# Force UTF-8 output on Windows
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# Truncate assistant replies to ~400 chars (~100 tokens) per message
MAX_ASSISTANT_REPLY = 400
# Cap total output to fit within context window
MAX_TOTAL_CHARS = 5000

SCRIPT_DIR = Path(__file__).resolve().parent
STATE_FILE = SCRIPT_DIR / ".portrait_state.json"
PORTRAIT_FILE = SCRIPT_DIR / "portrait.md"
ARCHIVE_FILE = SCRIPT_DIR / "archive.md"


# ── helpers ──────────────────────────────────────────────

def find_latest_jsonl():
    base = Path(os.path.expanduser("~")) / ".claude" / "projects"
    if not base.exists():
        return None
    jsonl_files = list(base.glob("*.jsonl"))
    for entry in base.iterdir():
        if entry.is_dir():
            jsonl_files.extend(entry.glob("*.jsonl"))
    if not jsonl_files:
        return None
    return max(jsonl_files, key=lambda f: f.stat().st_mtime)


def count_user_messages(jsonl_path):
    """Count total user messages in a session file (fast, no content extraction)."""
    count = 0
    with open(jsonl_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if entry.get("type") == "user":
                msg = entry.get("message", {})
                if msg.get("role") == "user":
                    count += 1
    return count


def count_portrait_entries(path):
    """Count observation entries (lines starting with '- **') in a markdown file."""
    if not path.exists():
        return 0
    count = 0
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip().startswith("- **"):
                count += 1
    return count


def parse_freq_markers(path):
    """Extract frequency markers from a portrait/archive markdown file."""
    freqs = {"首次": 0, "第2次": 0, "第3次": 0, "持续": 0, "消退": 0, "unmarked": 0}
    pattern = re.compile(r'`\[(首次|第\d+次|持续|消退)\]`')
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip().startswith("- **"):
                continue
            m = pattern.search(line)
            if m:
                key = m.group(1)
                if key in freqs:
                    freqs[key] += 1
                elif key.startswith("第"):
                    # [第4次] and beyond → bin as "持续" equivalent
                    freqs["持续"] += 1
                else:
                    freqs["unmarked"] += 1
            else:
                freqs["unmarked"] += 1
    return freqs


# ── extract mode ────────────────────────────────────────

def extract_messages(jsonl_path, since_user_msg=0):
    messages = []
    user_msg_count = 0
    collecting = (since_user_msg == 0)

    with open(jsonl_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue

            entry_type = entry.get("type", "")

            if entry_type == "user":
                user_msg_count += 1
                if user_msg_count > since_user_msg:
                    collecting = True
                msg = entry.get("message", {})
                if msg.get("role") == "user" and collecting:
                    content = msg.get("content", [])
                    texts = []
                    if isinstance(content, str):
                        texts.append(content)
                    elif isinstance(content, list):
                        for block in content:
                            if isinstance(block, dict) and block.get("type") == "text":
                                texts.append(block["text"])
                    if texts:
                        messages.append(("user", "\n".join(texts)))

            elif entry_type == "assistant":
                if not collecting:
                    continue
                msg = entry.get("message", {})
                if msg.get("role") == "assistant":
                    content = msg.get("content", [])
                    texts = []
                    if isinstance(content, list):
                        for block in content:
                            if isinstance(block, dict) and block.get("type") == "text":
                                texts.append(block["text"])
                    if texts:
                        text = "\n".join(texts)
                        truncated = text[:MAX_ASSISTANT_REPLY]
                        messages.append(("assistant", truncated))

    return messages


def format_output(messages):
    lines = []
    total_chars = 0
    for role, text in messages:
        header = "=== User ===" if role == "user" else "=== Assistant ==="
        lines.append(header)
        lines.append(text)
        lines.append("")
        total_chars += len(text)
        if total_chars >= MAX_TOTAL_CHARS:
            lines.append("... (truncated, exceeded length limit)")
            break
    return "\n".join(lines)


# ── check-state mode ────────────────────────────────────

def check_state(session_id=None):
    """Determine portrait run mode and mechanical decisions. Output JSON.

    session_id: unique identifier for the current session. If None, auto-detected
    from the latest .jsonl file (Claude Code).
    """
    jsonl_path = find_latest_jsonl()

    if session_id is None:
        if not jsonl_path:
            print(json.dumps({"error": "no session file found, and no --session-id provided"}, ensure_ascii=False))
            return
        session_id = jsonl_path.name

    # Count user messages from .jsonl if available (for incremental tracking)
    total_user_msgs = count_user_messages(jsonl_path) if jsonl_path else 0
    entries = count_portrait_entries(PORTRAIT_FILE)

    state = {}
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                state = json.load(f)
        except (json.JSONDecodeError, IOError):
            state = {}

    # Backward compat: read session_id first, fall back to old "session" key
    prev_session = state.get("session_id", state.get("session", ""))
    prev_last_msg = state.get("last_user_msg", 0)
    prev_added = state.get("observations_added", 0)
    current_version = state.get("version", 0)

    if prev_session == session_id and prev_last_msg > 0:
        mode = "incremental"
        since = prev_last_msg
    else:
        mode = "full"
        since = 0
        prev_added = 0

    result = {
        "mode": mode,
        "session_id": session_id,
        "since_user_msg": since,
        "total_user_msgs": total_user_msgs,
        "jsonl_available": jsonl_path is not None,
        "entries_in_portrait": entries,
        "archive_needed": entries > 25,
        "archive_count": max(0, (entries - 12) // 2) if entries > 25 else 0,
        "observations_this_session": prev_added,
        "state_version": current_version,
    }
    print(json.dumps(result, ensure_ascii=False))


# ── update-state mode ───────────────────────────────────

def update_state(added, expect_version=None, session_id=None):
    """Update .portrait_state.json after a portrait run.

    session_id: unique identifier for the current session. If None, auto-detected
    from the latest .jsonl file (Claude Code).
    If expect_version is set, checks that the current state version matches.
    Returns conflict status if another session updated state since check-state.
    """
    jsonl_path = find_latest_jsonl()

    if session_id is None:
        if not jsonl_path:
            print(json.dumps({"error": "no session file found, and no --session-id provided"}, ensure_ascii=False))
            return
        session_id = jsonl_path.name

    total_user_msgs = count_user_messages(jsonl_path) if jsonl_path else 0

    existing = {}
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                existing = json.load(f)
        except (json.JSONDecodeError, IOError):
            pass

    current_version = existing.get("version", 0)

    if expect_version is not None and current_version != expect_version:
        print(json.dumps({
            "updated": False,
            "conflict": True,
            "expected_version": expect_version,
            "current_version": current_version,
        }, ensure_ascii=False))
        return

    # Backward compat: check both session_id and old "session" key
    prev_saved = existing.get("session_id", existing.get("session", ""))
    prev_added = existing.get("observations_added", 0) if prev_saved == session_id else 0

    new_state = {
        "session_id": session_id,
        "last_user_msg": total_user_msgs,
        "observations_added": prev_added + added,
        "version": current_version + 1,
    }

    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(new_state, f, ensure_ascii=False, indent=2)

    rewrite = (prev_added + added) >= 5
    print(json.dumps({
        "updated": True,
        "observations_added_this_session": prev_added + added,
        "rewrite_overview": rewrite,
    }, ensure_ascii=False))


# ── freq-stats mode ─────────────────────────────────────

def freq_stats():
    """Output frequency distribution for portrait.md and archive.md."""
    out = []

    for label, path in [("portrait.md", PORTRAIT_FILE), ("archive.md", ARCHIVE_FILE)]:
        if not path.exists():
            out.append(f"{label}: (not found)")
            continue

        freqs = parse_freq_markers(path)
        total = sum(freqs.values())
        out.append(f"{label} ({total} entries):")
        for key in ["首次", "第2次", "第3次", "持续", "消退", "unmarked"]:
            n = freqs.get(key, 0)
            if n > 0:
                pct = n / total * 100 if total else 0
                out.append(f"  [{key}]  {n}  ({pct:.1f}%)")

    print("\n".join(out))


# ── main ────────────────────────────────────────────────

if __name__ == "__main__":
    args = sys.argv[1:]

    # Parse --session-id (shared by both modes)
    session_id = None
    try:
        idx = args.index("--session-id")
        session_id = args[idx + 1]
    except (ValueError, IndexError):
        pass

    if "--check-state" in args:
        check_state(session_id=session_id)
        sys.exit(0)

    if "--update-state" in args:
        added = 0
        expect = None
        try:
            idx = args.index("--added")
            added = int(args[idx + 1])
        except (ValueError, IndexError):
            pass
        try:
            idx = args.index("--expect-version")
            expect = int(args[idx + 1])
        except (ValueError, IndexError):
            pass
        update_state(added, expect_version=expect, session_id=session_id)
        sys.exit(0)

    if "--freq-stats" in args:
        freq_stats()
        sys.exit(0)

    # Default: extract messages
    since = 0
    jsonl_file = None
    i = 0
    while i < len(args):
        if args[i] == "--since-user-msg" and i + 1 < len(args):
            since = int(args[i + 1])
            i += 2
        else:
            jsonl_file = Path(args[i])
            i += 1

    if jsonl_file is None:
        jsonl_file = find_latest_jsonl()

    if not jsonl_file or not jsonl_file.exists():
        sys.exit(1)

    messages = extract_messages(jsonl_file, since_user_msg=since)
    output = format_output(messages)
    print(output)
