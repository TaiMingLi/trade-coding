# Claude Trading Prompt Library
### Adapted from SMB Capital's workflow, tuned for Bursa Malaysia + US, Moomoo, momentum/breakout trading

> **Read this first.** These prompts make your *preparation and review* faster and more disciplined. They do **not** predict price and are **not** buy/sell signals. Treat every output as organized research you still verify on your own charts and tape. Position sizing and risk are yours to own.

**Two timezone notes baked into these prompts (MYT = UTC+8):**
- **US session** runs 9:30 PM–4:00 AM MYT (US summer) or 10:30 PM–5:00 AM MYT (US winter). So your US pre-market prep happens in your *evening*.
- **Bursa Malaysia** runs 9:00 AM–12:30 PM and 2:30–5:00 PM MYT (pre-open auction 8:30–9:00 AM). So your Bursa prep is *early morning*.

---

# PART A — Pre-Market Research Automation

A 4-step chain. Run A1 **once** to lock your format. Then run A2 → A3 every session day. A4 covers real automation options.

## A1 — Define your Daily Rundown structure (run once)

```
I want to build a Daily Market Rundown workflow for an active trader who trades
BOTH Bursa Malaysia (KLSE) names and US large/mid-caps, focused on momentum,
breakouts, and tape reading.

The workflow should:
- take in pre-market news, gappers, and price/volume data I paste
- extract only what matters for intraday trading
- organize it into a structured briefing I can scan in under 3 minutes

The briefing should be split into TWO market blocks (Bursa and US) and prioritize:
- macro / overnight context (US indices, USD/MYR, oil, key Asia headlines)
- economic calendar for the day (flag MYT times)
- earnings / results in play
- top movers WITH catalysts (gap %, relative volume, why it's moving)
- secondary names with fresh news (watch-but-don't-force)
- setups to watch (ORB, VWAP reclaim, momentum continuation, breakout from range)
- key events later in the week

Output the ideal structure as a clean markdown outline I will reuse every day.
Keep it scannable: short bullets, no fluff, clear section headers.
```

## A2 — Generate today's rundown (run every session)

```
Using the structure we defined, generate today's Daily Market Rundown as a clean
markdown briefing. Use ONLY the source material I paste below — do not invent
numbers, prices, or catalysts, and do not reference previous rundowns.

Rules:
- summarize, don't quote sources
- for each "stock in play": one line on the catalyst, one line on why it could
  move intraday, and the key levels I gave you
- rank stocks-in-play High / Medium / Low by (catalyst strength + clean setup)
- separate Bursa block and US block
- flag anything that is just noise so I can ignore it
- end with 2-3 sentences of overall market context

SOURCE MATERIAL:
[Paste overnight headlines / broker morning notes here]

PRE-MARKET / GAPPER DATA:
[Paste your table: Symbol | Price | % Change | RVOL | Key Levels]

ECONOMIC CALENDAR (today, MYT):
[Paste events]
```

## A3 — Turn it into a dashboard

```
Using the Daily Market Rundown we just generated, build a single self-contained
HTML dashboard I can open in a browser before the open.

Requirements:
- dark theme, clean, fast to scan on both desktop and phone
- separate Bursa and US sections, collapsible
- a sortable "stocks in play" table (Symbol, %Chg, RVOL, Catalyst, Levels, Priority)
- color-code priority (High = red/orange accent, Medium = amber, Low = muted)
- macro overview pinned at the top, week-ahead events at the bottom
- everything inline in one .html file, no external dependencies
```

## A4 — Real automation (the honest version)

SMB's video shows Claude *reading their email inbox on a schedule*. That specific trick needs an assistant with an email connector plus scheduled tasks (e.g. Claude Cowork / desktop with a Gmail connector and a scheduled task), not the plain chat window. Two realistic paths for you:

1. **Manual-but-fast (today):** paste your broker morning note + a gapper screenshot into A2 every session. ~2 minutes.
2. **Actually automated:** use the Python tool (`premarket_brief.py`) in this folder. It pulls the price/volume/gap data itself, optionally asks Claude for the narrative, and writes the markdown + HTML dashboard. Schedule it with `cron` (Mac/Linux) or Task Scheduler (Windows) to run twice: ~8:00 AM MYT (Bursa) and ~8:30 PM MYT (US pre-market).

---

# PART B — The "Day Trading Edge" Prompts

Five tools. Each follows the same pattern that makes them work: **clear objective → explicit rules → structured input → defined output format.**

## B1 — Custom breakout alert (TradingView Pine Script v5)

Note: Pine Script runs on **TradingView**, not Moomoo. Use TradingView for alerts, then execute on Moomoo. Adjust the session window to the market you're alerting on.

```
Build a TradingView Pine Script v5 indicator + alert that fires when ALL are true:

1. Price breaks above the opening-range high
   - Opening range = first 30 minutes of the session
   - Make the session start time an INPUT so I can switch between US (09:30)
     and Bursa (09:00) without editing code
   - Breakout = candle CLOSE above the OR high

2. Breakout bar volume >= 1.5x the average volume of the opening-range bars

3. Price is above VWAP

4. Within the first 2 hours of the session

5. Breakout bar closes in the top 50% of its range (confirms buying pressure)

VISUALS:
- horizontal line at OR high
- green triangle on the breakout bar
- light-green background when all conditions are met

ALERT:
- fire once per bar when conditions met
- message must include: Symbol, Price, Time

Clean, well-commented code.
```

## B2 — Pre-market game plan (single-shot table)

```
Analyze this watchlist for today's session. I trade momentum and breakouts.

WATCHLIST: [e.g. NVDA, TSLA, AMD, + Bursa: PENTA, NATGATE]

OVERNIGHT NEWS / CATALYSTS:
[Paste headlines per symbol; write "none" where there's nothing]

PRE-MARKET DATA (paste what you have):
Symbol | Price | % Change | RVOL | Key Levels (R / S)

For EACH stock give me:
1. Catalyst / driver (or "none")
2. Pre-market read: strength/weakness + is volume confirming?
3. Key levels to watch (use the ones I gave you)
4. Most likely setup IF it triggers (ORB, VWAP reclaim, momentum continuation,
   range breakout) — describe the trigger, not a prediction
5. Priority: High / Medium / Low (catalyst strength + setup cleanliness)

OUTPUT: one table, sorted High priority first, then 2-3 sentences of market context.
Do not tell me to buy or sell — describe conditions and triggers only.
```

## B3 — Trade journal / performance analysis (Python, Moomoo export)

```
Build me a Python script that analyzes my trading performance from a Moomoo
order-history CSV export.

INPUT:
- Moomoo CSV. Columns vary by export, so first PRINT the detected columns and let
  me map them to: Symbol, Entry Date/Time, Entry Price, Exit Date/Time, Exit Price,
  Quantity, P&L (in RM). I'll also add a "Setup" column (ORB, VWAP, Momentum, etc.)
- Handle both US and Bursa (.KL) symbols.

ANALYSIS:
1. Overall: total trades, win rate, avg win, avg loss, expectancy, largest win/loss,
   total P&L (RM), avg P&L per trade
2. By setup type: win rate, avg win/loss, total P&L, # trades
3. By time-of-day block (use MYT; let me define US vs Bursa blocks)
4. By day of week
5. Pattern detection: best/worst hour, best/worst setup, flag any block where I
   consistently lose

OUTPUT:
- clean formatted tables in the terminal
- a written summary of the top 3 patterns
- specific, behavior-focused recommendations (not trade tips)
- export the summary to an .xlsx file

TECH: pandas + openpyxl, runnable as `python journal.py path/to/export.csv`,
error handling for missing/renamed columns, well commented.
```

## B4 — Trailing-stop logic (TradingView Pine Script v5)

```
Write a TradingView Pine Script v5 strategy implementing a 2-bar trailing stop for
long positions, suitable for backtesting.

ENTRY: simple MA crossover as a placeholder (make both MA lengths inputs) so I can
swap my own entry logic in later.

STOP LOGIC:
- initial stop = lowest low of the past 2 bars at entry
- when price makes a new 2-bar high, move stop up to the lowest low of past 2 bars
- stop only moves UP, never down
- exit via strategy.exit() when hit

VISUALS:
- plot the stop line; red when first set, green once it has trailed up at least once
- triangle on entries, square on exits

SETTINGS: lookback (default 2) as input; toggle to show/hide stop line.
Clean, commented code.
```

## B5 — Trade autopsy (attach your chart screenshot)

```
Analyze this trade. I'm attaching the chart screenshot.

SETUP:
- Setup type: [e.g. Opening Range Breakout]
- Symbol / Date: [...]
- Entry: [price + reason it triggered]
- Planned exit: [...]
- Planned stop: [...]
- Actual exit: [price + what actually happened]

MY PLAYBOOK RULES:
- Entry rules: [list them]
- Exit rules: [list them]

CONTEXT:
- [trade # of the day, how prior trades went, what you were feeling, etc.]

ANSWER:
1. Did my entry meet my rules? Was it clean?
2. Did I follow my exit plan? If not, exactly what did I violate?
3. From the chart, what pattern/behavior am I actually showing?
4. What is the ONE thing to improve next session?
5. Coach me on this trade in 3-4 blunt sentences. Focus on my process and
   discipline, not on whether the trade "should" have worked.
```

---

# The pattern behind all of these

Every prompt above = **objective + explicit rules + structured input + defined output format + constraints.** When you write your own, copy that skeleton. The more precisely you describe what you want, the better the result — and the less room for the model to make something up.

**Final reminder:** AI removes prep and review bottlenecks. It does not give you an edge in *predicting* the market, and nothing here is financial advice. Your edge is still your process, your risk control, and your screen time.
