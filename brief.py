#!/usr/bin/env python3
"""grok-x-brief: turn the day's hot X topics into a short trading brief.

Takes a few hot X topics (topic + one line of background + a source
note), sends them to Grok via the xAI API, and prints a short,
hook-first Chinese brief in the style of @Karl4456.

Usage:
    export XAI_API_KEY="your-xai-api-key"
    python3 brief.py --topics topics.json
    python3 brief.py --demo          # no key needed, templated example only
    python3 brief.py --live          # experimental: Grok searches X itself

How the topics get here (honest version):
- Default: --topics topics.json. You (or Muse) copy a few hot topics
  off X each day and fill the file in. There is no official "X
  Trending API" for this tool to call, and it does not scrape X
  behind a login wall.
- --live (experimental, NOT verified against the live API — no key
  was available while writing this): one call to the xAI Responses
  API (https://api.x.ai/v1/responses) with the x_search tool, which
  is where xAI actually puts X search. The old Chat Completions
  `search_parameters` field is deprecated, and x_search is a
  Responses API tool only — see README.md. Billed $5 per 1k posts
  fetched, on top of token costs.
- Manual alternative: the Grok Build CLI's x_search
  (kgmkm/muse-grok-x-search) can fetch the topics, then paste them
  into topics.json and run the normal --topics path.

No key is ever stored in this repo. See .env.example and README.md.
"""

import argparse
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import requests

# grok-4.7: the model used in the official xAI docs examples
# (docs.x.ai chat guide and x-search guide, checked 2026-12-05).
# Override with GROK_MODEL if xAI ships a newer name.
DEFAULT_MODEL = "grok-4.7"
CHAT_URL = "https://api.x.ai/v1/chat/completions"
RESPONSES_URL = "https://api.x.ai/v1/responses"
BASE_DIR = Path(__file__).resolve().parent
PROMPT_FILE = BASE_DIR / "prompts" / "brief_prompt.md"

# Built-in sample topics for --demo. Numbers are the real topics from
# 2026-12-05 (see topics.json); the demo brief itself is a template,
# NOT a live Grok response.
DEMO_TOPICS = {
    "date": "2026-12-05",
    "topics": [
        {
            "topic": "BTC 一夜跳水后反弹",
            "background": "12 月 5 日早一度跌到 41,541 美元，随后反弹到约 44,262 美元。",
            "source": "2026-12-05 早上角度已核对的行情数字",
        },
        {
            "topic": "NVDA 大跌",
            "background": "12 月 4 日跌 7.81% 到 138.81 美元，美国 11 月非农新增 -6 千，远低于预期的 9 万。",
            "source": "2026-12-05 早上角度已核对的行情数字",
        },
        {
            "topic": "下周三凌晨美联储决议",
            "background": "12 月议息会议结果将出，市场等降息信号。",
            "source": "2026-12-05 当天市场日程",
        },
        {
            "topic": "周四中美 CPI 同一天",
            "background": "美国和中国 CPI 同一天公布，通胀数据直接影响降息预期。",
            "source": "2026-12-05 当天市场日程",
        },
    ],
}


def load_dotenv() -> None:
    """Load a local .env file (KEY=VALUE lines) without any dependency.

    Only fills variables that are not already set in the environment,
    so an exported key always wins. A missing .env is fine.
    """
    env_file = BASE_DIR / ".env"
    if not env_file.is_file():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def load_system_prompt() -> str:
    """Read the system prompt shipped in prompts/brief_prompt.md."""
    try:
        return PROMPT_FILE.read_text(encoding="utf-8").strip()
    except OSError as exc:
        print(f"error: cannot read system prompt {PROMPT_FILE}: {exc}",
              file=sys.stderr)
        sys.exit(1)


def load_topics(path: str) -> dict:
    """Load a topics file: {"date": ..., "topics": [{topic, ...}]}.

    A bare JSON list of topic objects is also accepted.
    """
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read topics {path}: {exc}", file=sys.stderr)
        sys.exit(1)
    if isinstance(data, list):
        data = {"date": str(date.today()), "topics": data}
    if not isinstance(data, dict) or not isinstance(
            data.get("topics"), list) or not data["topics"]:
        print(f"error: topics {path} must be an object with a non-empty "
              f'"topics" list (or a bare list of topics)', file=sys.stderr)
        sys.exit(1)
    return data


def format_topics(topics_data: dict) -> str:
    """Turn the topics into the user message sent to Grok."""
    lines = [f"Hot X topics for {topics_data.get('date', '')}:"]
    for t in topics_data["topics"]:
        lines.append(f"- {t.get('topic', '')}: "
                     f"{t.get('background', '')}"
                     f" (source: {t.get('source', 'unknown')})")
    return "\n".join(lines)


def demo_brief(topics_data: dict) -> str:
    """Templated example brief. Clearly NOT from Grok — see the label."""
    d = topics_data.get("date", "2026-12-05")
    return (
        f"[EXAMPLE — templated format sample, not generated by Grok]\n"
        f"{d}：BTC 一夜先砸到 41541，又爬回 44262 附近。\n"
        f"NVDA 跟着非农挨了一刀，138.81（-7.81%）；下周三凌晨美联储决议，"
        f"周四中美 CPI 同一天，波动还没完。\n"
        f"一句话：决议和 CPI 落地前别重仓赌方向，先看 BTC 能不能站稳 4.4 万。\n"
        f"Not investment advice."
    )


def call_grok(system_prompt: str, user_message: str, model: str,
              api_key: str) -> str:
    """Call the Grok chat-completions endpoint and return the brief text."""
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        "temperature": 0.7,
        "max_tokens": 500,
    }
    try:
        resp = requests.post(
            CHAT_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=60,
        )
    except requests.RequestException as exc:
        print(f"error: could not reach the Grok API: {exc}", file=sys.stderr)
        sys.exit(1)
    if resp.status_code != 200:
        print(f"error: Grok API returned HTTP {resp.status_code}: "
              f"{resp.text[:500]}", file=sys.stderr)
        sys.exit(1)
    try:
        return resp.json()["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, ValueError) as exc:
        print(f"error: unexpected Grok API response: {exc}", file=sys.stderr)
        sys.exit(1)


def call_grok_live(system_prompt: str, model: str, api_key: str) -> str:
    """EXPERIMENTAL, unverified against the live API (no key available).

    One call to the xAI Responses API with the x_search tool, so Grok
    searches X itself for today's hot topics (BTC, US stocks,
    A-shares) and then writes the brief directly.

    This follows the official docs at
    https://docs.x.ai/developers/tools/x-search (checked 2026-12-05):
    x_search is a Responses API tool; the old Chat Completions
    `search_parameters` field is deprecated. Billed $5 per 1k posts
    fetched, on top of token costs; the fetched count is printed to
    stderr after the call.
    """
    today = date.today()
    tomorrow = today + timedelta(days=1)
    payload = {
        "model": model,
        "input": [
            {"role": "system", "content": system_prompt},
            {"role": "user",
             "content": "今天是 " + today.isoformat() + "。先在 X 上搜今天"
                        "关于 BTC、美股、A 股的热点讨论，然后按要求只写一段"
                        "中文交易简报正文。"},
        ],
        "tools": [{
            "type": "x_search",
            "from_date": today.isoformat(),
            "to_date": tomorrow.isoformat(),
        }],
        "max_output_tokens": 1500,
        "store": False,
    }
    try:
        resp = requests.post(
            RESPONSES_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=120,
        )
    except requests.RequestException as exc:
        print(f"error: could not reach the Grok API: {exc}", file=sys.stderr)
        sys.exit(1)
    if resp.status_code != 200:
        print(f"error: Grok API returned HTTP {resp.status_code}: "
              f"{resp.text[:500]}", file=sys.stderr)
        sys.exit(1)
    try:
        data = resp.json()
    except ValueError as exc:
        print(f"error: unexpected Grok API response: {exc}", file=sys.stderr)
        sys.exit(1)
    details = (data.get("usage", {})
               .get("server_side_tool_usage_details", {}))
    if details:
        print(f"note: x_search fetched {details.get('x_posts_fetched', '?')} "
              f"posts in {details.get('x_search_calls', '?')} call(s) "
              f"(billed $5 per 1k posts fetched).", file=sys.stderr)
    # Responses API shape: output[].content[].text, or a top-level
    # output_text convenience field.
    text = (data.get("output_text") or "").strip()
    if not text:
        parts = []
        for item in data.get("output", []) or []:
            if item.get("type") != "message":
                continue
            for chunk in item.get("content", []) or []:
                if chunk.get("type") == "output_text" and chunk.get("text"):
                    parts.append(chunk["text"])
        text = "\n".join(parts).strip()
    if not text:
        print("error: could not find brief text in the Responses API "
              f"reply: {str(data)[:500]}", file=sys.stderr)
        sys.exit(1)
    return text


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Turn the day's hot X topics into a short trading "
                    "brief using the Grok API.")
    parser.add_argument("--topics", metavar="FILE",
                        help="JSON file with hot X topics "
                             "(see topics.json for the format)")
    parser.add_argument("--demo", action="store_true",
                        help="print a templated example brief with built-in "
                             "sample topics; no API key needed and no API "
                             "call is made")
    parser.add_argument("--live", action="store_true",
                        help="EXPERIMENTAL: let Grok search X itself via "
                             "the Responses API x_search tool (billed per "
                             "post fetched); ignores --topics")
    parser.add_argument("--model", default=None,
                        help="Grok model to use (default: $GROK_MODEL or "
                             f"{DEFAULT_MODEL})")
    args = parser.parse_args(argv)

    load_dotenv()

    if args.demo:
        # Demo never calls the API and never pretends to be Grok.
        print(demo_brief(DEMO_TOPICS))
        return 0

    api_key = os.environ.get("XAI_API_KEY", "").strip()
    if not api_key:
        print("error: XAI_API_KEY is not set.\n"
              "Get a key at https://console.x.ai, then run:\n"
              "  export XAI_API_KEY=\"your-xai-api-key\"\n"
              "  python3 brief.py --topics topics.json\n"
              "Or try the offline format sample with no key:\n"
              "  python3 brief.py --demo",
              file=sys.stderr)
        return 1

    model = args.model or os.environ.get("GROK_MODEL", DEFAULT_MODEL)

    if args.live:
        print("warning: --live is experimental and was written from the "
              "official docs without a live test (no key was available); "
              "it bills x_search per post fetched.", file=sys.stderr)
        print(call_grok_live(load_system_prompt(), model, api_key))
        return 0

    topics_data = (load_topics(args.topics) if args.topics
                   else DEMO_TOPICS)
    if not args.topics:
        print("note: no --topics given, using the built-in 2026-12-05 "
              "sample topics; pass --topics FILE for today's topics.",
              file=sys.stderr)
    print(call_grok(load_system_prompt(), format_topics(topics_data),
                    model, api_key))
    return 0


if __name__ == "__main__":
    sys.exit(main())
