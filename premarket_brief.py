#!/usr/bin/env python3
"""
premarket_brief.py
==================
Automated pre-market research brief for a mixed Bursa Malaysia (KLSE) + US watchlist.

What it does:
  1. Pulls price / volume / gap data for every ticker in your watchlist (yfinance, free).
  2. Computes "in play" metrics: gap %, relative volume (RVOL), prior-day high/low,
     50/200-day moving averages, distance from those levels.
  3. Ranks names so the ones actually moving float to the top.
  4. (Optional) Sends the computed table + your pasted news to Claude, which writes a
     scannable narrative briefing -- this is the "Claude in the loop" part.
  5. Writes a markdown brief AND a self-contained dark-theme HTML dashboard.

This tool organizes RESEARCH. It does not predict price and gives no buy/sell signals.

------------------------------------------------------------------------------------
SETUP (run in your own terminal, not in the chat):
    pip install yfinance pandas openpyxl anthropic

USAGE:
    # data-only brief (no AI), US + Bursa names:
    python premarket_brief.py --block us  --tickers NVDA TSLA AMD META
    python premarket_brief.py --block bursa --tickers 7160.KL 0270.KL 5347.KL

    # with a Claude-written narrative (needs an API key):
    export ANTHROPIC_API_KEY=sk-ant-...        # Windows cmd: set ANTHROPIC_API_KEY=...
    #                                          # Windows PowerShell: $env:ANTHROPIC_API_KEY="..."
    python premarket_brief.py --block us --tickers NVDA TSLA --ai --news news.txt

    # everything from a watchlist file (one ticker per line):
    python premarket_brief.py --block us --watchlist us_list.txt --ai --xlsx

TICKER FORMAT:
    US      -> plain symbol: NVDA, TSLA, AMD
    Bursa   -> Bursa code + ".KL":  Pentamaster = 7160.KL,  Nationgate = 0270.KL
               (double-check codes on Yahoo Finance; .KL is the suffix yfinance uses)

SCHEDULING (so it runs itself):
    Bursa prep  ~08:00 MYT  |  US pre-market prep  ~20:30 MYT
    Mac/Linux (crontab -e):
        0 8  * * 1-5  cd /path && /usr/bin/python3 premarket_brief.py --block bursa --watchlist kl.txt --ai
        30 20 * * 1-5 cd /path && /usr/bin/python3 premarket_brief.py --block us    --watchlist us.txt --ai
    Windows: Task Scheduler -> Create Task -> trigger weekdays -> action: python premarket_brief.py ...
------------------------------------------------------------------------------------
"""

import argparse
import os
import sys
import math
import datetime as dt
from zoneinfo import ZoneInfo

MYT = ZoneInfo("Asia/Kuala_Lumpur")
ET = ZoneInfo("America/New_York")

OUTDIR = "briefs"


# --------------------------------------------------------------------------- data
def fetch_one(symbol):
    """Return a dict of metrics for one ticker, or an 'error' dict on failure."""
    import yfinance as yf

    row = {"symbol": symbol}
    try:
        t = yf.Ticker(symbol)

        # Daily history for baselines (prev close, avg vol, ranges, MAs).
        daily = t.history(period="8mo", interval="1d", auto_adjust=False)
        if daily.empty:
            return {"symbol": symbol, "error": "no daily data"}

        prev_close = float(daily["Close"].iloc[-1])
        avg_vol20 = float(daily["Volume"].tail(20).mean())
        pdh = float(daily["High"].iloc[-1])      # prior day high
        pdl = float(daily["Low"].iloc[-1])       # prior day low
        ma50 = float(daily["Close"].tail(50).mean()) if len(daily) >= 50 else math.nan
        ma200 = float(daily["Close"].tail(200).mean()) if len(daily) >= 200 else math.nan
        hi_5d = float(daily["High"].tail(5).max())
        lo_5d = float(daily["Low"].tail(5).min())

        # Latest / pre-market price via 1-min bars including pre/post session.
        last_price = math.nan
        cur_vol = 0.0
        try:
            intr = t.history(period="1d", interval="1m", prepost=True)
            if not intr.empty:
                last_price = float(intr["Close"].dropna().iloc[-1])
                cur_vol = float(intr["Volume"].sum())
        except Exception:
            pass
        if math.isnan(last_price):
            # fallback to fast_info
            try:
                last_price = float(t.fast_info["last_price"])
            except Exception:
                last_price = prev_close

        gap_pct = (last_price / prev_close - 1.0) * 100.0 if prev_close else math.nan
        rvol = (cur_vol / avg_vol20) if avg_vol20 else math.nan

        row.update(
            dict(
                price=last_price,
                prev_close=prev_close,
                gap_pct=gap_pct,
                rvol=rvol,
                pdh=pdh,
                pdl=pdl,
                hi_5d=hi_5d,
                lo_5d=lo_5d,
                ma50=ma50,
                ma200=ma200,
                above_vwap_proxy=last_price > ma50 if not math.isnan(ma50) else None,
            )
        )
        return row
    except Exception as e:  # keep one bad ticker from killing the run
        return {"symbol": symbol, "error": str(e)}


def in_play_score(r):
    """Rough 'how interesting is this today' score: gap magnitude weighted by RVOL."""
    if "error" in r:
        return -1
    gap = abs(r.get("gap_pct") or 0)
    rvol = r.get("rvol") or 0
    if math.isnan(rvol):
        rvol = 0
    return gap * (1 + min(rvol, 5))  # cap rvol influence so one spike doesn't dominate


def priority(r):
    s = in_play_score(r)
    if s >= 6:
        return "High"
    if s >= 2.5:
        return "Medium"
    return "Low"


# ----------------------------------------------------------------------- rendering
def fmt(x, nd=2):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "-"
    return f"{x:,.{nd}f}"


def build_markdown(rows, block, news_text):
    now_myt = dt.datetime.now(MYT)
    rows = sorted(rows, key=in_play_score, reverse=True)

    lines = []
    lines.append(f"# Pre-Market Brief — {block.upper()} block")
    lines.append(f"_Generated {now_myt:%Y-%m-%d %H:%M} MYT "
                 f"({dt.datetime.now(ET):%H:%M} ET)_\n")
    lines.append("> Research only. Not a prediction or a buy/sell signal. "
                 "Verify on your own charts.\n")

    lines.append("## Stocks in play (sorted by activity)\n")
    lines.append("| Symbol | Price | Gap % | RVOL | Prior D H/L | 5d H/L | MA50 | Priority |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for r in rows:
        if "error" in r:
            lines.append(f"| {r['symbol']} | _error: {r['error']}_ |||||||")
            continue
        lines.append(
            f"| **{r['symbol']}** | {fmt(r['price'])} | {fmt(r['gap_pct'])}% | "
            f"{fmt(r['rvol'])}x | {fmt(r['pdh'])}/{fmt(r['pdl'])} | "
            f"{fmt(r['hi_5d'])}/{fmt(r['lo_5d'])} | {fmt(r['ma50'])} | {priority(r)} |"
        )
    lines.append("")

    if news_text:
        lines.append("## Pasted news / catalysts\n")
        lines.append(news_text.strip() + "\n")

    lines.append("## How to read this\n")
    lines.append("- **Gap %** = move from prior close to current/pre-market price.")
    lines.append("- **RVOL** = current volume vs 20-day average. >1.5x = unusual interest. "
                 "(Pre-market RVOL is partial — treat as a hint, not gospel.)")
    lines.append("- **MA50 proxy** stands in for trend bias when VWAP isn't available offline.")
    lines.append("- Levels are reference points to build setups around, not entries.\n")
    return "\n".join(lines)


def build_html(markdown_text, ai_text, block):
    """Self-contained dark dashboard. Renders the markdown brief + optional AI narrative."""
    now_myt = dt.datetime.now(MYT)
    # very small markdown->html (tables + headers + bold); good enough for a dashboard
    import html as _html
    import re

    def md_to_html(md):
        out = []
        in_table = False
        for raw in md.splitlines():
            line = raw.rstrip()
            if line.startswith("|") and "---" in line:
                continue  # table separator
            if line.startswith("|"):
                cells = [c.strip() for c in line.strip("|").split("|")]
                if not in_table:
                    out.append("<table>")
                    in_table = True
                    out.append("<tr>" + "".join(f"<th>{render_inline(c)}</th>" for c in cells) + "</tr>")
                else:
                    out.append("<tr>" + "".join(f"<td>{render_inline(c)}</td>" for c in cells) + "</tr>")
                continue
            if in_table:
                out.append("</table>")
                in_table = False
            if line.startswith("# "):
                out.append(f"<h1>{render_inline(line[2:])}</h1>")
            elif line.startswith("## "):
                out.append(f"<h2>{render_inline(line[3:])}</h2>")
            elif line.startswith("> "):
                out.append(f"<blockquote>{render_inline(line[2:])}</blockquote>")
            elif line.startswith("- "):
                out.append(f"<li>{render_inline(line[2:])}</li>")
            elif line.strip() == "":
                out.append("")
            else:
                out.append(f"<p>{render_inline(line)}</p>")
        if in_table:
            out.append("</table>")
        return "\n".join(out)

    def render_inline(s):
        s = _html.escape(s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"_(.+?)_", r"<em>\1</em>", s)
        return s

    body = md_to_html(markdown_text)
    ai_block = ""
    if ai_text:
        ai_block = ('<div class="ai"><h2>Claude\'s rundown</h2>'
                    + md_to_html(ai_text) + "</div>")

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pre-Market Brief — {block.upper()} — {now_myt:%Y-%m-%d}</title>
<style>
  :root {{ --bg:#0d1117; --panel:#161b22; --line:#30363d; --text:#e6edf3;
           --muted:#8b949e; --hi:#f85149; --med:#d29922; --acc:#58a6ff; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--text);
          font:15px/1.6 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif; }}
  .wrap {{ max-width:1000px; margin:0 auto; padding:24px 16px 64px; }}
  h1 {{ font-size:22px; margin:8px 0; }}
  h2 {{ font-size:16px; color:var(--acc); margin:24px 0 8px; border-bottom:1px solid var(--line); padding-bottom:6px; }}
  blockquote {{ color:var(--muted); border-left:3px solid var(--line); margin:12px 0; padding:4px 12px; font-size:13px; }}
  table {{ width:100%; border-collapse:collapse; margin:8px 0 16px; font-size:13px; }}
  th,td {{ border:1px solid var(--line); padding:7px 9px; text-align:left; }}
  th {{ background:var(--panel); color:var(--muted); font-weight:600; }}
  tr:nth-child(even) td {{ background:#11161d; }}
  td:last-child:not(:empty) {{ font-weight:700; }}
  li {{ margin:2px 0 2px 18px; }}
  .ai {{ background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:4px 18px 14px; margin-top:8px; }}
  .foot {{ color:var(--muted); font-size:12px; margin-top:32px; }}
</style></head>
<body><div class="wrap">
{body}
{ai_block}
<p class="foot">Research aid only — no buy/sell signals. RVOL/gap from delayed data; confirm live before trading.</p>
</div></body></html>"""


# ----------------------------------------------------------------------------- AI
def claude_narrative(rows, block, news_text, model):
    """Ask Claude to write the scannable rundown from the computed data. Optional."""
    try:
        import anthropic
    except ImportError:
        print("  [ai] 'anthropic' not installed -> skipping narrative "
              "(pip install anthropic)")
        return None
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("  [ai] ANTHROPIC_API_KEY not set -> skipping narrative")
        return None

    table = "\n".join(
        f"{r['symbol']}: price={fmt(r.get('price'))}, gap={fmt(r.get('gap_pct'))}%, "
        f"rvol={fmt(r.get('rvol'))}x, pdh/pdl={fmt(r.get('pdh'))}/{fmt(r.get('pdl'))}, "
        f"ma50={fmt(r.get('ma50'))}"
        for r in rows if "error" not in r
    )
    prompt = f"""You are helping an active momentum/breakout trader prep for the
{block.upper()} session. Below is computed pre-market data and any pasted news.

Write a SCANNABLE markdown rundown:
- 2-3 sentence macro/overall read
- a 'Stocks in play' section: for each notable name, one line on the read
  (strength/weakness + is volume confirming) and which setup COULD trigger
  (ORB, VWAP reclaim, momentum continuation, range breakout) -- describe the
  trigger, never predict direction or say buy/sell
- a short 'lower priority / watch' list
Rules: use ONLY the data and news given. Do not invent prices or catalysts.
No financial advice, no buy/sell calls.

DATA:
{table}

NEWS:
{news_text or "(none provided)"}"""

    client = anthropic.Anthropic()
    try:
        msg = client.messages.create(
            model=model,
            max_tokens=1500,
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    except Exception as e:
        print(f"  [ai] API call failed: {e}")
        return None


# ---------------------------------------------------------------------------- main
def load_tickers(args):
    tickers = list(args.tickers or [])
    if args.watchlist:
        with open(args.watchlist) as f:
            tickers += [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
    # de-dup, preserve order
    seen, out = set(), []
    for t in tickers:
        if t.upper() not in seen:
            seen.add(t.upper())
            out.append(t)
    return out


def main():
    p = argparse.ArgumentParser(description="Automated pre-market research brief.")
    p.add_argument("--block", choices=["us", "bursa"], default="us",
                   help="Which market this run is for (labels + scheduling).")
    p.add_argument("--tickers", nargs="*", help="Tickers (US: NVDA ; Bursa: 7160.KL).")
    p.add_argument("--watchlist", help="File with one ticker per line.")
    p.add_argument("--news", help="Text file of overnight headlines to include.")
    p.add_argument("--ai", action="store_true", help="Use Claude to write the narrative.")
    p.add_argument("--model", default="claude-sonnet-4-6",
                   help="Claude model for the narrative.")
    p.add_argument("--xlsx", action="store_true", help="Also export the table to .xlsx.")
    args = p.parse_args()

    tickers = load_tickers(args)
    if not tickers:
        p.error("Give me tickers via --tickers or --watchlist.")

    news_text = ""
    if args.news:
        with open(args.news) as f:
            news_text = f.read()

    print(f"Fetching {len(tickers)} tickers for the {args.block.upper()} block...")
    rows = []
    for sym in tickers:
        r = fetch_one(sym)
        flag = "ERR" if "error" in r else f"{fmt(r.get('gap_pct'))}% / {fmt(r.get('rvol'))}x"
        print(f"  {sym:<10} {flag}")
        rows.append(r)

    md = build_markdown(rows, args.block, news_text)

    ai_text = None
    if args.ai:
        print("Asking Claude for the narrative...")
        ai_text = claude_narrative(rows, args.block, news_text, args.model)
        if ai_text:
            md += "\n\n## Claude's rundown\n\n" + ai_text + "\n"

    os.makedirs(OUTDIR, exist_ok=True)
    stamp = dt.datetime.now(MYT).strftime("%Y%m%d")
    base = f"{OUTDIR}/brief_{args.block}_{stamp}"

    with open(base + ".md", "w") as f:
        f.write(md)
    html = build_html(md, ai_text, args.block)
    with open(base + ".html", "w") as f:
        f.write(html)
    # also keep a stable 'latest' file for quick opening / bookmarking
    with open(f"{OUTDIR}/latest_{args.block}.html", "w") as f:
        f.write(html)

    if args.xlsx:
        try:
            import pandas as pd
            clean = [{k: v for k, v in r.items()} for r in rows]
            pd.DataFrame(clean).to_excel(base + ".xlsx", index=False)
            print(f"  wrote {base}.xlsx")
        except Exception as e:
            print(f"  [xlsx] skipped: {e}")

    print(f"\nDone.\n  {base}.md\n  {base}.html\n  {OUTDIR}/latest_{args.block}.html")


if __name__ == "__main__":
    main()
