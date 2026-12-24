# Nivesh — NSE Equity Research, NL Backtester & Trading Psychology Platform

[![Next.js 14](https://img.shields.io/badge/Frontend-Next.js%2014-000000?style=flat&logo=nextdotjs)](https://nextjs.org/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI%200.109-009688?style=flat&logo=fastapi)](https://fastapi.tiangolo.com/)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat&logo=python)](https://python.org)
[![Gemini 3.6 Flash](https://img.shields.io/badge/LLM-Gemini%203.6%20Flash-4285F4?style=flat&logo=google)](https://ai.google.dev/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Nivesh** is a ₹0-budget, institutional-grade equity research and algorithmic analytics web platform engineered for Indian (NSE/BSE) equity markets. It combines **SimplyWall.st-style 5-axis Snowflake company analysis**, **Tijori Finance-style supply chain graphs & forensic risk scoring**, **Screener.in multi-metric filtering**, **natural-language strategy backtesting**, **trading behavior/psychology diagnostics**, and an **AI-powered Research Digest ("pseudo-brain")**.

---

## 🌟 Key Features & Platform Modules

### 1. SimplyWall.st Parity & Visual Analysis
- **Snowflake with reasons:** Scores Value, Future, Past, Health and Dividend from 0 to 6. Every check shows its figure, what it needed and why. Missing figures are marked as unknown, not failed, and companies are compared with their own sector.
- **Interactive Technical Stock Charting:** Powered by **TradingView Lightweight-Charts** with interactive candle toggles, Volume bars, SMA (20, 50, 200), EMA (20, 50, 200), RSI (14), and MACD (12, 26, 9) indicators.
- **"Why Does This Matter" Hover Glossary:** Site-wide plain-English metric tooltips (P/E, P/B, ROE, ROCE, Debt/Equity, Dividend Yield, RSI, MACD, Snowflake, Promoter Holding).
- **Interactive DCF & Reverse DCF Valuation Models:** 
  - **DCF Model:** Discounted Cash Flow calculator with growth rate, discount rate, and terminal growth sliders estimating intrinsic fair value per share.
  - **Reverse DCF Model:** Calculates the market-implied growth rate currently priced into the stock.
- **Historical Valuation Bands:** Multi-year historical P/E and P/B valuation band charts with median, ±1σ, and ±2σ standard deviation channels.
- **Shareable Report Card Export:** Client-side HTML5 canvas snapshot generator for social media sharing.

### 2. Forensic Accounting & Supply Chain Intelligence (Tijori Parity)
- **Beneish M-Score Earnings Manipulation Detector:** Evaluates 8 financial ratios (DSRI, GMI, AQI, SGI, DEPI, SGAI, LVGI, TATA) to flag potential revenue/earnings manipulation risks.
- **Altman Z-Score Bankruptcy Model:** Calculates credit risk and distress likelihood using the Z'' version for emerging markets. Banks and other financial companies are marked not applicable.
- **Red Flag Breakdown Cards:** Automated qualitative risk badges highlighting governance, auditor qualification, debt strain, or revenue manipulation indicators.
- **Supply chain from the annual report:** AI picks what the company buys, who it sells to and its group companies. An entry is shown only if its quote is really on the page it names.
- **NSE Sector Performance Heatmap:** Treemap/grid visualization displaying all NSE sectors sized by market cap and color-coded by real-time daily percentage change.

### 3. Screener.in Parity & Financial Intelligence
- **Screener:** Filters about 2,500 NSE companies by P/E, P/B, ROE, ROCE, debt, size, growth, dividend and sector, with 7 ready-made screens.
- **Automated Rule-Based Pros & Cons Flags:** Derived strictly from numerical fundamental thresholds with zero LLM involvement.
- **Complete Financial Statements:** Standalone and Consolidated Profit & Loss Statement, Balance Sheet, and Cash Flow Statement tables spanning multi-year historical periods.
- **Quarterly Results Engine:** Last 8 quarters from the results filed with the NSE, with bank and insurer layouts and Yahoo as the fallback. YoY and QoQ sales, net profit, and operating profit margin (OPM) breakdown tables.
- **Financial Ratio Trends:** Multi-year ratio history and trend visualizer for profitability, liquidity, leverage, and efficiency metrics.
- **Shareholding Trend Analyzer:** Promoter, FII, DII and public share for 6 quarters, from the shareholding files submitted to the NSE.
- **Sector Peer Benchmarking Matrix & CSV Export:** Sector peer comparison matrix with 1-click CSV download.

### 4. Natural-Language Strategy Backtester (Headline Feature)
- **Pure Vectorized Python Math Engine:** Deterministic backtest simulation engine (`pandas`/`numpy`) computing equity curves, trade logs, and risk statistics (Total Return %, CAGR, Max Drawdown %, Sharpe Ratio, Win Rate %, Total Trades). Zero licensing risk.
- **Guided Builder UI + Gemini 3.6 Flash NL Sandbox:** Natural language prompt parser parsing strategy rules into structured JSON schemas to pre-fill visible form parameters before deterministic execution.
- **Historical Crisis Scenario Library:**
  - 2000 Tech/Ketan Parekh Bust
  - 2008 Global Financial Crisis (GFC)
  - 2016 Demonetization Shock
  - 2020 COVID-19 Crash
  - 2023 Adani-Hindenburg Episode

### 5. Trading Behavior Analyzer (Differentiator Feature)
- **Broker files:** Reads a tradebook or order history CSV and pairs each sale with the oldest shares bought. Rows with missing values, open holdings and unmatched sales are left out and reported, never filled in.
- **Pure Statistics Psychology Engine:** Computes Disposition Effect Score (days losers are held / days winners are held), Loss Aversion Ratio (`avg_loss / avg_gain`), Revenge Trading Indicator, and Position Sizing Coefficient of Variation (CV).
- **Multi-Broker CSV Parser:** Seamlessly ingests trade logs from Zerodha, Groww, and Generic CSV formats.
- **Behavior Report Card UI:** Interactive report card with metric score gauges, automated behavioral diagnostic flags, and AI-narrated psychological advice.

### 6. Pseudo-Brain: AI Research Digest
- **Filing Triage & Concall Synthesis:** Rule-based corporate filing triage, management tone flags, red flag badges, and direct source document links (`source_url`).
- **Strict Data Honesty Rule:** *Numbers NEVER come from an LLM* — numbers always come strictly from code (`fundamentals_cache`).

### 7. Stock Ideas, Sell Signals, Filings & IPOs
- **Stock ideas (`/ideas`):** Ranks every NSE main-board stock that trades at least ₹5 crore a day by 12-month trend per unit of risk. The page shows the rule's tested record after costs and tax, beside the Nifty 50 and beside holding every eligible stock.
- **Investor calls and documents:** Every call transcript, recording and presentation filed with the NSE, with a summary and the investors' questions and answers on request. Annual reports and credit ratings are listed too.
- **Results calls:** Transcripts filed with the NSE, summarised on each stock page, with last year's targets set beside what management said later. AI picks the statements; code checks each quote, speaker and number. It takes up to three Gemini requests for a company, then the result is saved until the next call.
- **Good business, fair price (`/ideas`):** A second list from return on equity, growth, debt and P/E against the industry, then checked against yearly accounts (`services/fair_ideas.py`). It has no past test, so its picks are saved monthly on `/record`.
- **Big investors and foreign money (`/market`):** Institutions holding over 1%, read from NSE shareholding files (`services/big_investors.py`), and foreign fund flows by industry from NSDL's two-weekly report (`services/foreign_money.py`).
- **Industry tab:** The company beside its industry, its rivals, and dated headlines on policy, outlook and rivals (`services/industry_view.py`). Nothing in it is a prediction.
- **Insider trades:** Open-market trades by promoters, directors and staff, read from NSE filings, on each stock page and as a list on Ideas. `backend/scripts/test_insider_buying.py` holds the past test. It is shown as a small clue and does not change any score.
- **Record (`/record`):** Saves the app's own calls on the day they are made and measures them later against the Nifty 50. It covers the Ideas rule, verdicts, Snowflake and IPO scores, and counts which pages are used. Calls are saved only while the backend runs.
- **Experts (`/experts`):** Dated brokerage calls, stock and IPO stories and market outlooks from public feeds, with links. Each stock and IPO page shows what concerns it. Gemini collects reasons only on request, with sources, saved answers and a limit of 40 requests a day. Check the terms of Google Search grounding and the feeds before making the site public.
- **Portfolio (`/portfolio`):** Sell, near-exit and hold signals for the stocks you own, using the same tested rule. Quantities and buy prices stay in the browser.
- **News & Filings tab:** One timeline per stock, needing no key. It joins NSE filings, company replies to rumours, newspaper feeds and Google News search. Every entry is labelled Official, Reported, Rumour, Company replied, Company called it false, or Other website, and "Load older news" goes back one quarter at a time. Upcoming board meetings, dividends and bonuses are listed beside it. Gemini can explain one filing or summarise the headlines on request.
  - Headlines are saved in `backend/data/news.db`, so a finished period is searched only once.
  - Google allows 100 stories per search and may refuse quick bursts. The page says so when stories may be missing.
  - Stocktwits posts are shown separately as unverified. No news or social post changes a buy or sell signal.
  - Check the terms of Google News, the newspaper feeds and Stocktwits before making the site public.
- **Prices:** Yahoo supplies the history. The NSE's daily price files fill recent days Yahoo missed and check the rest.
- **Balance Sheet tab:** Plain-language findings, checked against the company's own NSE results file and, if a key is set, against the AC financial API on every request. The app works without that API.
- **IPOs (`/ipo`):** Open and upcoming issues, demand, documents, and how the past year's listings turned out.

- **Price and business verdict (stock page and Ideas):** "Looks undervalued / fairly priced / overpriced" and "Strong / average / weak fundamentals", with every check shown. These are fixed rules and have not been tested as a way to pick stocks.

#### Phone alerts
`backend/send_alerts.py` checks your holdings after the market closes on weekdays and sends a Telegram message for a new sell signal, a stock leaving the best 60, or a company warning filed with the NSE. It sends a full summary on the first trading day of each week. It is separate from Daily Brief and uses its own bot.

1. In Telegram, message **@BotFather**, send `/newbot`, and copy the token into `ALERTS_TELEGRAM_BOT_TOKEN` in `backend/.env`.
2. Open your new bot and press **Start**. Then run `python send_alerts.py --find-chat` in `backend` and put the number into `ALERTS_TELEGRAM_CHAT_ID`.
3. On GitHub, open **Settings > Secrets and variables > Actions**. Add the secrets `ALERTS_TELEGRAM_BOT_TOKEN`, `ALERTS_TELEGRAM_CHAT_ID` and `PORTFOLIO_TICKERS` (copy the symbols from the Portfolio page).
4. On the same page, under **Variables**, add `PORTFOLIO_ALERTS_ENABLED` with the value `true`.
5. Under **Actions > Portfolio Alerts**, choose **Run workflow** to send a test message.

The workflow must be on the `main` branch to run on schedule. GitHub can start it late, and pauses schedules in public repositories after 60 days without activity.

Limits: prices come from Yahoo Finance, which has no history for companies that left the exchange, so the tested record is flattering. Signals look at price only and are not personal advice. The first start downloads about 3 minutes of price history into `backend/data`, so the backend needs a normal long-running server with a disk, not a serverless host.

Run the offline checks with `cd backend && python -m unittest discover -s tests`.

---

## 🛠️ Architecture & Technology Stack

```
                        [ User / Browser ]
                               │
            ┌──────────────────┴──────────────────┐
            ▼                                     ▼
[ Next.js 14 Frontend App Router ]      [ FastAPI Python Backend ]
  - Tailwind CSS + Lucide Icons           - Vectorized Backtest Engine
  - TradingView Lightweight-Charts        - Screener & Peer Query Engine
  - Recharts (Snowflake & Ratios)         - Behavior Psychology Engine
  - Interactive Supply Chain & DCF        - Gemini 3.6 Flash Parser
  - Behavior & Research Digest            - Cache Shield & NSE Master
            │                                     │
            └──────────────────┬──────────────────┘
                               ▼
                [ Redis Cache & Supabase Postgres ]
```

| Layer | Choice | Purpose |
|---|---|---|
| **Frontend Framework** | **Next.js 14 (App Router) + TypeScript** | React Server Components, fast client hydration, dark-mode styling |
| **Styling & UI** | **Tailwind CSS + Lucide React Icons** | Sleek institutional dark-theme aesthetics & micro-animations |
| **Technical Charting** | **TradingView Lightweight-Charts** | Smooth canvas-rendered candlestick charts with SMA/EMA/RSI/MACD |
| **Data Visualization** | **Recharts & Custom SVG** | Recharts for Snowflake radar & ratio trends; Custom SVG for Supply Chain |
| **Backend API** | **Python 3.11+ FastAPI** | Asynchronous API server handling calculations, analytics & feeds |
| **Data Engine** | **yfinance + NSE Stock Master** | Real-time NSE/BSE symbol resolution, live quote polling & financial feeds |
| **Math Engine** | **Pure pandas & numpy** | Vectorized financial models, backtesting simulation, and forensic scoring |
| **Cache Shield** | **Upstash Redis (Free Tier)** | 60s intraday TTL & EOD price caching shield |
| **Database** | **SQLite** | Watchlist, alerts, saved strategies and documents already read, in `backend/data` |
| **AI Parsing** | **Gemini 3.6 Flash (Google AI Studio)** | JSON-schema structured output for strategy parsing & qualitative summaries |

---

## 📁 Repository Directory Structure

```
Nivesh/
├── backend/
│   ├── main.py                       # FastAPI application entrypoint & middleware
│   ├── config.py                     # Environment variables & application settings
│   ├── test_backend.py               # Comprehensive 100% core API surface automated test runner
│   ├── routers/
│   │   ├── backtest.py               # Strategy parsing & vectorized backtest endpoints
│   │   ├── behavior.py               # Trade log parser & psychological diagnostic endpoints
│   │   ├── companies.py              # Financials, charts, ratios, forensic & supply chain endpoints
│   │   ├── research.py               # Pseudo-Brain AI research notes & concall digests
│   │   ├── screener.py               # Multi-metric screener query & sector heatmap endpoints
│   │   └── watchlist.py              # User watchlist & alert management endpoints
│   └── services/
│       ├── backtest_engine.py        # Vectorized strategy simulation & crisis scenario math engine
│       ├── behavior_engine.py        # Trading psychology metrics (Disposition, Loss Aversion)
│       ├── cache_manager.py          # Redis & in-memory cache shield for intraday feeds
│       ├── data_fetcher.py           # yfinance market data fetcher & financial statement extractor
│       ├── db_client.py              # Supabase Postgres database client
│       ├── forensic_engine.py        # Beneish M-Score & Altman Z-Score forensic calculations
│       ├── gemini_client.py          # Gemini 3.6 Flash structured schema parser
│       ├── indicators.py             # SMA, EMA, RSI, MACD technical indicator math
│       ├── nse_stock_master.py       # Live symbol resolution & NSE ticker alias mapping
│       ├── pseudo_brain.py           # Regulatory filing triage & research digest synthesizer
│       ├── screener_engine.py        # Dynamic stock filter & pros/cons rule evaluator
│       ├── snowflake.py              # Snowflake scores and the checks behind them
│       ├── supply_chain.py           # Suppliers and customers read from the annual report
│       ├── ipo_research.py           # Prospectus reading, IPO checks and ranking
│       ├── market_trends.py          # Sectors, industries, movers and why a stock moves
│       ├── owner_options.py          # Sell, wait or hold, counted from past cases
│       └── valuation_bands.py        # Historical PE/PB valuation bands & standard deviations
└── frontend/
    ├── src/
    │   ├── app/
    │   │   ├── layout.tsx            # Global layout with header, footer & navigation
    │   │   ├── page.tsx              # Home dashboard with trending stocks & quick tools
    │   │   ├── backtester/           # Natural language & guided backtester UI
    │   │   ├── behavior/             # Broker CSV upload & trading psychology report card
    │   │   ├── leaderboard/          # Your saved backtest strategies
    │   │   ├── market/               # Market overview and sector or industry analysis
    │   │   ├── ipo/                  # Ranked IPOs and a research page for each
    │   │   ├── screener/             # Multi-metric stock screener & sector heatmap
    │   │   ├── stock/[ticker]/       # Institutional stock research workspace
    │   │   └── watchlist/            # Saved stock watchlists & price alerts
    │   ├── components/
    │   │   ├── DCFCalculator.tsx     # Interactive DCF valuation sliders
    │   │   ├── EquityCurveChart.tsx  # Backtest equity curve & drawdown chart
    │   │   ├── FinancialStatements.tsx # P&L, Balance Sheet, Cash Flow tables
    │   │   ├── ForensicRiskCard.tsx  # Beneish M-Score & Altman Z-Score cards
    │   │   ├── GrowthForecastChart.tsx # Financial statement growth projection charts
    │   │   ├── PeerComparison.tsx    # Sector peer matrix & CSV export
    │   │   ├── QuarterlyResults.tsx  # YoY & QoQ sales/profit breakdown
    │   │   ├── RatioTrends.tsx       # Multi-year ratio trend charts
    │   │   ├── ResearchDigestCard.tsx# Pseudo-Brain AI research notes & filing triage
    │   │   ├── ReverseDCFCard.tsx    # Reverse DCF implied growth calculator
    │   │   ├── SectorHeatmap.tsx     # Sector performance treemap/grid
    │   │   ├── ShareholdingChart.tsx # Shareholding pattern & promoter pledge visualizer
    │   │   ├── SnowflakeChart.tsx    # 5-axis fundamental radar chart
    │   │   ├── StockChart.tsx        # TradingView Lightweight-Charts with technical indicators
    │   │   ├── SupplyChainGraph.tsx  # Suppliers, customers and group companies
    │   │   └── ValuationBandsChart.tsx # Historical PE/PB valuation bands chart
    │   └── lib/
    │       └── api.ts                # Frontend API client library
    └── vercel.json                   # Vercel deployment configuration
```

---

## ⚡ Quickstart Local Setup

### Prerequisites
- **Node.js**: v18.0.0 or higher & `npm`
- **Python**: v3.10 or higher & `pip`

### 1. Clone Repository
```bash
git clone https://github.com/DareDevil365/Nivesh.git
cd Nivesh
```

### 2. Environment Configuration
Copy `backend/.env.example` to `backend/.env` and fill in what you have (every value is optional):
```env
# One or more keys, separated by commas
GEMINI_API_KEYS=first_key,second_key
SUPABASE_URL=your_supabase_url_here
SUPABASE_KEY=your_supabase_anon_key_here
UPSTASH_REDIS_URL=your_upstash_redis_url_here
UPSTASH_REDIS_TOKEN=your_upstash_redis_token_here
```

The website forwards every `/api` request to the Python backend. Locally it uses `http://127.0.0.1:8000`. In production, set `BACKEND_URL` to the hosted backend's address in the website's environment; without it, pages report that data is unavailable.

### 3. Backend Setup (FastAPI)
```bash
cd backend
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt

# Launch FastAPI development server on http://localhost:8000
python -m uvicorn main:app --reload --port 8000
```

### 4. Frontend Setup (Next.js 14)
```bash
cd ../frontend
npm install

# Launch Next.js development server on http://localhost:3000
npm run dev
```

Open **http://localhost:3000** in your browser to launch Nivesh!

---

## 🌐 Core API Surface Reference

| Endpoint | Method | Description |
|---|---|---|
| `/api/companies/{ticker}` | `GET` | Company profile and key figures |
| `/api/companies/{ticker}/snowflake` | `GET` | Five scores with every check behind them |
| `/api/companies/search?q=` | `GET` | Stock search by symbol, name, old name or nickname |
| `/api/stocks/{ticker}/profit-analysis` | `GET` | Where sales go and why profit changed, with AC data cross-checked against Yahoo |
| `/api/signals/options/{ticker}?target=` | `GET` | Sell, wait or hold: what happened to similar stocks in the past |
| `/api/market/overview` | `GET` | Indices, themes, fund flows, movers and results due |
| `/api/market/groups?kind=` | `GET` | Growth, value and returns of every `sector`, `industry` or `size` group |
| `/api/market/group?kind=&name=` | `GET` | One group against the market, with its companies |
| `/api/market/why/{ticker}` | `GET` | What may be moving a stock, and companies tied to it |
| `/api/ipos/ranked` | `GET` | Open and upcoming IPOs, strongest on the checks first |
| `/api/ipos/{symbol}/research?series=` | `GET` | Figures, risks and checks read from the prospectus |
| `/api/companies/{ticker}/chart` | `GET` | OHLCV price bars + SMA, EMA, RSI, MACD technical indicators |
| `/api/companies/{ticker}/peers` | `GET` | Sector peer benchmarking matrix & comparison metrics |
| `/api/companies/{ticker}/pros-cons` | `GET` | Rule-based financial pros and cons flags |
| `/api/companies/{ticker}/financials` | `GET` | Complete Standalone/Consolidated P&L, Balance Sheet & Cash Flow |
| `/api/companies/{ticker}/quarterly-results` | `GET` | Quarterly sales, operating margin (OPM) & profit breakdown |
| `/api/companies/{ticker}/ratios` | `GET` | Financial ratio history & multi-year trend visualizer data |
| `/api/companies/{ticker}/shareholding` | `GET` | Shareholding category breakdown over time & promoter pledge status |
| `/api/companies/{ticker}/forensic` | `GET` | Beneish M-Score & Altman Z-Score risk scoring breakdown |
| `/api/companies/{ticker}/supply-chain` | `GET` | Suppliers, customers and group companies named in the annual report |
| `/api/companies/{ticker}/valuation-bands` | `GET` | Historical P/E and P/B valuation band channels & standard deviations |
| `/api/companies/{ticker}/insider-activity` | `GET` | Link to the NSE list of insider trades |
| `/api/companies/{ticker}/documents` | `GET` | Corporate filings, announcements & annual report links |
| `/api/companies/{ticker}/research-notes` | `GET` | Pseudo-Brain AI Research Digest & filing triage notes |
| `/api/stocks/{ticker}/timeline?before=` | `GET` | Filings, press stories, rumour replies and upcoming events; `before` loads an older period |
| `/api/stocks/{ticker}/social` | `GET` | Recent unverified Stocktwits posts |
| `/api/screener` | `GET` | Multi-metric stock filter query engine |
| `/api/screener/presets` | `GET` | 7 pre-built stock screener preset strategies |
| `/api/screener/sector-heatmap` | `GET` | Sector performance treemap/grid by market capitalization |
| `/api/strategies/parse` | `POST` | Converts natural language backtest prompts into structured JSON rules |
| `/api/backtest` | `POST` | Vectorized strategy backtest simulation & equity curve calculation |
| `/api/behavior/upload` | `POST` | Finds completed trades in a broker CSV, with notes on anything left out |
| `/api/behavior/analyze` | `POST` | Computes Disposition Effect, Loss Aversion, Revenge Trading & advice |
| `/api/watchlist` | `GET/POST` | Manages user watchlists |
| `/api/watchlist/alerts` | `GET/POST` | Price, RSI and volume alerts, checked while the backend runs |
| `/api/leaderboard` | `GET/POST` | Your saved backtest strategies |
| `/api/keepalive` | `GET` | Health check & cron keep-alive endpoint |

---

## 🧪 Testing & Quality Assurance

### Automated Backend Test Suite
Run the 100% core API surface verification test suite:
```bash
cd backend
python test_backend.py
```

### Production Build Validation
Verify Next.js frontend compilation:
```bash
cd frontend
npm run build
```

---

## 📜 Data Honesty & Compliance

- **NSE Price Data:** Intraday quotes are cached with a 60s Redis TTL and marked with a `"Delayed ~15 min"` badge.
- **Historical Scenarios:** Backtests use Yahoo daily prices, which start in 1996 or later for NSE stocks. Fills are at the signal day's close, without costs or slippage.
- **Strict Data Integrity:** All numerical values, fundamental ratios, and backtest results are computed deterministically in code (`pandas`/`numpy`). LLMs are strictly limited to parsing strategy rules and generating qualitative summaries.

---

## 📄 License
Distributed under the MIT License. See `LICENSE` for details.
