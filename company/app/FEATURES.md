data: checklist of every feature of the old Streamlit home app (Part G), ticked off on the new Mac app (Part H).

# Feature checklist (old app → new app): all 33 ticked 2026-12-17 (tests/test_app.py + screenshots)

## Whole app
- [x] F1 Logo and "Swift & Steady Capital" title → new app: sidebar logo + name
- [x] F2 Refresh now button → new app: Refresh button in the top bar
- [x] F3 Auto-refresh every 60 s while the market is open → new app: every 60 s while the window is open (market open or not)
- [x] F4 Downloads the bot's newest results from GitHub (results.csv, paper_state.json, paper.sqlite, config.yaml) → new app: views.repo() → pull_repo (cached 5 min)
- [x] F5 Status line: when results were downloaded and when the paper account was read → new app: Swift desk footer + 'Updated x min ago' in the top bar
- [x] F6 Error banners (account unreadable, GitHub download problems, prices unavailable) → new app: red banners on Swift desk; scoreboard/price problems
- [x] F7 Read-only: no trade buttons, keys never shown; this Mac only → new app: no trade endpoint (tested); keys never in responses (tested); 127.0.0.1 + token (tested)

## HQ
- [x] F8 Scoreboard: Swift desk %, Steady desk % ("no holdings yet"), SPY % over the same dates, "since start" label → new app: HQ tiles
- [x] F9 Line chart: Swift desk, Steady desk, SPY → new app: HQ 'Firm vs SPY' SVG chart
- [x] F10 Lesson of the day (one new lesson a day, saved in learning.json) → new app: HQ lesson card + Steady tile + Learn history
- [x] F11 Today's to-do: products due today, made or not, "after 4:05 PM" → new app: HQ 'Due today' with copy buttons
- [x] F12 5 newest products with Open (view Markdown/CSV, open in Mac app) → new app: HQ 'New from the team' (viewer + open in Mac app)

## Swift desk
- [x] F13 Rosa's big PASS/FAIL + open the risk check → new app: HQ tile + Swift desk Rosa card with every check
- [x] F14 Quinn's ranking summary + open → new app: Swift desk Quinn ranking (all strategies, sortable) + report button
- [x] F15 Theo's report or "waiting for Part D" → new app: Swift desk Theo card
- [x] F16 Today: balance, today $, today %, SPY today → new app: Swift desk → Today tab tiles
- [x] F17 Today: what the account holds now, with which strategies own it → new app: Today tab holdings table
- [x] F18 Today: today's trades table → new app: Today tab trades table
- [x] F19 Strategies: a card per strategy (status, today %, week %, win rate, trades), sort by Today %/Week %/Name → new app: Strategies tab cards, sort Today/Week/Name
- [x] F20 Strategy Details: plain-English rules, today's SPY chart with buys/sells, daily % bars, trades table → new app: Details pop-up: rules, SPY chart with buys/sells, daily bars, trades
- [x] F21 Ask Claude: copies a ready-made question about a strategy → new app: Ask Claude (copies) + new Ask Quinn (opens his chat)
- [x] F22 Ranking: pick a day, ranking table with SPY day and week → new app: day picker in Quinn's ranking card
- [x] F23 Practice: placeholder until Part D → new app: Practice tab

## Steady desk
- [x] F24 Research models list with "Open in Excel" → new app: Steady desk models table + Open in Excel
- [x] F25 Newest Ava and Mia products + open → new app: Steady desk Ava and Mia cards
- [x] F26 Holdings vs SPY: value, cost, % vs SPY same dates; holdings table; SAMPLE row marked and not counted → new app: Steady desk tile + holdings table (sample row tagged, not counted)
- [x] F27 Learning path: 8 weeks as checkboxes saved to learning.json, lessons-seen count → new app: Learn page: clickable weeks saved to learning.json, 'x of 16 seen'

## Message the team
- [x] F28 A card per role: name, title, desk, what they hand you, how often, last product → new app: Team page cards + up to date / late tag
- [x] F29 Copyable slash command per role → new app: code + Copy on each card
- [x] F30 Open HQ chat (claude.ai project link) → new app: Team page + HQ 'Open HQ chat'
- [x] F31 Open bot folder in Terminal → new app: Team page 'Open bot folder in Terminal'

## Library
- [x] F32 Every file in company/reports/, newest first → new app: Library page
- [x] F33 Filters by desk and by role, Open button → new app: Library desk/role filters + search, Open
