# grok-x-brief

A tiny Python CLI that turns the day's hot X topics into a short
Chinese trading brief — written by **Grok**, via the xAI API.

Built by Derrick ([@Karl4456](https://x.com/Karl4456) on X,
`haipingmianderc` on GitHub) as a small, honest demo of building
with Grok. It is not a trading bot, not a signal service, and not
investment advice. It is the third small project next to
[grok-trading-brief](https://github.com/haipingmianderc/grok-trading-brief)
(market snapshot → brief) and
[opensource-radar](https://github.com/haipingmianderc/opensource-radar)
(GitHub project radar).

## What it does

You give it a few hot X topics — a topic, one line of background,
and a source note each — and it asks Grok to write one short,
hook-first note in the style of a trading record: one hook, how the
topics connect to BTC / US stocks / A-shares, one closing reminder.
That's it.

Example input (`topics.json`, 2026-12-05 sample):

```json
{"date": "2026-12-05", "topics": [
  {"topic": "BTC 一夜跳水后反弹",
   "background": "12 月 5 日早一度跌到 41,541 美元，随后反弹到约 44,262 美元。",
   "source": "2026-12-05 早上角度已核对的行情数字"},
  {"topic": "NVDA 大跌",
   "background": "12 月 4 日跌 7.81% 到 138.81 美元，美国 11 月非农新增 -6 千。",
   "source": "2026-12-05 早上角度已核对的行情数字"}
]}
```

## How Grok is used

- Brief writing: one call to the xAI OpenAI-compatible endpoint
  `https://api.x.ai/v1/chat/completions`.
- System prompt: [`prompts/brief_prompt.md`](prompts/brief_prompt.md)
  (short, hook-first, Karl-style note, numbers only as given, with a
  "not investment advice" line).
- Model: `grok-4.7` by default — the model used in the official xAI
  docs examples, checked 2026-12-05. Override with `GROK_MODEL` or
  `--model`.
- No other AI is involved. `--demo` makes **no API call at all** and
  prints a clearly labelled templated format sample instead.

## Where the topics come from

This is the honest part — there is **no official "X Trending API"**
for this tool to call, and it does not scrape X behind a login wall.
Three ways to get topics, in order of reliability:

1. **Hand-filled `topics.json` (default, recommended).** Each day,
   copy a few hot topics off X — topic, one line of background, a
   source note — and run `python3 brief.py --topics topics.json`.
   This is the path that works today with no extra setup.
2. **`--live` (experimental).** One call to the xAI Responses API
   (`https://api.x.ai/v1/responses`) with the `x_search` tool, so
   Grok searches X itself for today's BTC / US-stock / A-share
   discussion and writes the brief. Written from the official docs
   at [docs.x.ai/developers/tools/x-search](https://docs.x.ai/developers/tools/x-search)
   (checked 2026-12-05), but **not verified against the live API** —
   no key was available while writing this. It bills $5 per 1k posts
   fetched, on top of token costs, and the fetched count is printed
   after the call. If it errors, fall back to path 1.
3. **Manual: Grok Build CLI.** The `muse-grok-x-search` skill
   (kgmkm/muse-grok-x-search) calls Grok Build's `x_search` from the
   command line; take what it returns, paste it into `topics.json`,
   and run the normal `--topics` path.

Why `--live` uses the Responses API, not Chat Completions: xAI's
`x_search` is a **Responses API tool only**. The old Chat
Completions `search_parameters` field is deprecated, and Chat
Completions itself is marked as the legacy API in the current docs
(the Responses API is the recommended one). So the topic-fetching
call goes to `/v1/responses`, while the plain brief-writing call
stays on the same `/v1/chat/completions` endpoint as
grok-trading-brief for consistency.

## How to run

```bash
pip install -r requirements.txt
cp .env.example .env   # then put your key in .env, or export it
export XAI_API_KEY="your-xai-api-key"

python3 brief.py --demo                          # no key needed
python3 brief.py --topics topics.json            # live Grok brief
python3 brief.py --topics topics.json --model grok-4.7
python3 brief.py --live                          # experimental, see above
```

Without a key, the tool exits with a clear error telling you how to
set one — it never sends a request, and it never pretends a templated
demo is a Grok response.

## Config

| Variable | Meaning | Default |
|---|---|---|
| `XAI_API_KEY` | xAI API key (from https://console.x.ai) | — (required for live runs) |
| `GROK_MODEL` | Grok model name | `grok-4.7` |

Keys live in the environment or a local `.env` file only. Never
commit a real key — `.env` is not in this repo, and `.env.example`
is a blank template.

## Files

| File | What it is |
|---|---|
| `brief.py` | The CLI: reads topics, calls Grok, prints the brief |
| `topics.json` | Sample hot topics, 2026-12-05 |
| `prompts/brief_prompt.md` | The system prompt sent to Grok |
| `examples/example-output.md` | Labelled example output (format sample, 2026-12-05) |
| `requirements.txt` | `requests` only |
| `.env.example` | Blank config template |

## Disclaimer

Output is a format sample / AI-generated note for illustration.
Not investment advice. Do your own research.
