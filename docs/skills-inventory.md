# Trading skill inventory

All 74 skills in the user's `trading-skill-packages` folder, checked 2026-12-02 against the cloud
environment `trading-analyst` (allowed hosts: Yahoo, FRED, SEC, Fed, CNBC/Dow Jones feeds, Wikipedia;
package hosts such as raw.githubusercontent.com also pass). No skill contained an API key or other secret.

Only the "Wired in" group is copied into `.claude/skills/` (see `config/skills.yaml`, `prompts/SKILLS.md`).
To wire in another one: add it to `config/skills.yaml`, run `python scripts/sync_skills.py <folder> --apply`,
and describe its use in `prompts/SKILLS.md`.

## Wired in

| Skill | What it does | Notes |
|---|---|---|
| `macro-regime-detector` | Detect structural macro regime transitions (1-2 year horizon) using cross-asset ratio analysis. | auto; Yahoo only (no FMP key -> SHY/TLT stand in for the 10Y-2Y curve) |
| `uptrend-analyzer` | Analyzes market breadth using Monty's Uptrend Ratio Dashboard data to diagnose the current market environment. | auto; CSV from raw.githubusercontent.com (reachable) |
| `sector-analyst` | This skill should be used when analyzing sector rotation patterns and market cycle positioning. | auto; CSV from raw.githubusercontent.com; sample chart images (1.6 MB) not copied |
| `market-breadth-analyzer` | Quantifies market breadth health using TraderMonty's public CSV data. | auto; tradermonty.github.io (allowed since 2026-12-03) |
| `data-quality-checker` | Validate data quality in market analysis documents and blog articles before publication. | check step before publishing |
| `us-stock-analysis` | Comprehensive US stock analysis including fundamental analysis (financial metrics, business quality, valuation), technical analysis (indicators, chart patterns, support/resistance), stock comparisons, and investment repo | framework only; its web-search steps are replaced by snapshot data |
| `market-news-analyst` | This skill should be used when analyzing recent market-moving news events and their impact on equity markets and commodities. | framework only, on the snapshot's news; no WebSearch |

## Needs an FMP API key (host financialmodelingprep.com)

Tested 2026-12-03 with the user's **free** FMP key: the free plan serves only a sample of large caps
(e.g. AAPL, MSFT, NVDA, JPM, PLTR; not CROX) and no ETFs except SPY (QQQ, IWM, RSP, DIA, sector ETFs refused);
the earnings calendar returns only that sample (~37 companies in a peak earnings week); economic calendar,
13F institutional ownership, COT and the stock screener are refused. So none of these skills is wired in:
the S&P 500 scans, ETF-based signals and restricted endpoints they rely on need a paid plan.

| Skill | What it does | Notes |
|---|---|---|
| `earnings-calendar` | This skill retrieves upcoming earnings announcements for US stocks using the Financial Modeling Prep (FMP) API. |  |
| `economic-calendar-fetcher` | Fetch upcoming economic events and data releases using FMP API. |  |
| `earnings-trade-analyzer` | Analyze recent post-earnings stocks using a 5-factor scoring system (Gap Size, Pre-Earnings Trend, Volume Trend, MA200 Position, MA50 Position). |  |
| `pead-screener` | Screen post-earnings gap-up stocks for PEAD (Post-Earnings Announcement Drift) patterns. |  |
| `vcp-screener` | Screen S&P 500 stocks for Mark Minervini's Volatility Contraction Pattern (VCP) and detect historical VCPs in a single ticker's price path. |  |
| `canslim-screener` | Screen US stocks using William O'Neil's CANSLIM growth stock methodology. | FMP free tier covers ~35-40 stocks per run |
| `institutional-flow-tracker` | Use this skill to track institutional investor ownership changes and portfolio flows using 13F filings data. | 13F data via FMP; you also have a separate institutional-flow-tracker folder |
| `technical-analyst` | This skill should be used when analyzing weekly price charts for stocks, stock indices, cryptocurrencies, or forex pairs. | chart images; weekly price-action script uses FMP. Core R1 limits technicals to entry/exit levels |
| `news-reaction-failure-analyzer` | Judge whether a market FAILED to react to news favorable to a crowded speculative position — step 2 of Jason Shapiro's COT contrarian process. |  |
| `cot-contrarian-detector` | Detect crowded speculative positioning in CFTC futures markets (COT report analysis) to find contrarian setups using Jason Shapiro's methodology. |  |
| `options-strategy-advisor` | Options trading strategy analysis and simulation tool. |  |
| `pair-trade-screener` | Statistical arbitrage tool for identifying and analyzing pair trading opportunities. |  |
| `kanchi-dividend-sop` | Convert Kanchi-style dividend investing into a repeatable US-stock operating procedure. |  |
| `downtrend-duration-analyzer` | Analyze historical downtrend durations and generate interactive HTML histograms showing typical correction lengths by sector and market cap. |  |
| `stockbee-episodic-pivot-analyzer` | Analyze Stockbee-style Day 1 Episodic Pivot candidates from earnings, guidance raises, M&A, FDA/regulatory approvals, analyst actions, major contracts, product launches, short-squeeze catalysts, or theme/story events. |  |
| `stockbee-exhaustion-hammer-screener` | Screen US stocks for Stockbee-style selling-exhaustion hammer setups using prior momentum, pullback depth, undercut/reclaim, long lower-wick geometry, close-location, volume confirmation, quality/liquidity gates, and ris |  |
| `stockbee-momentum-burst-screener` | Screen US stocks for Stockbee-style short-term Momentum Burst setups using 4% breakout, dollar breakout, range expansion, volume expansion, prior range contraction, close-location, failure filters, and risk-distance scor |  |
| `us-undervalued-growth-screener` | Autonomously screen NYSE, Nasdaq, and NYSE American operating-company stocks for undervalued-growth/GARP opportunities using forward same-basis valuation, driver-derived EPS/FCF forecasts, primary-source financial verifi |  |
| `theme-detector` | Detect and analyze trending market themes across sectors. | FMP/FINVIZ plus WebSearch narrative check |
| `dividend-growth-pullback-screener` | Use this skill to find high-quality dividend growth stocks (12%+ annual dividend growth, 1.5%+ yield) that are experiencing temporary pullbacks, identified by RSI oversold conditions (RSI ≤40). | FMP + FINVIZ Elite (paid) for the full screen |
| `value-dividend-screener` | Screen US stocks for high-quality dividend opportunities combining value characteristics (P/E ratio under 20, P/B ratio under 2), attractive yields (3% or higher), and consistent growth (dividend/revenue/EPS trending up  | FMP; FINVIZ Elite optional |

## Conflicts with your research or rules (not wired)

| Skill | What it does | Notes |
|---|---|---|
| `ftd-detector` | Detects Follow-Through Day (FTD) signals for market bottom confirmation using William O'Neil's methodology. | follow-through days: your sit-bottoming research (§0 point 5, §3.4) found them unvalidated; also FMP |
| `ibd-distribution-day-monitor` | Detect IBD-style Distribution Days for QQQ/SPY (close down at least 0.2% on higher volume), track 25-session expiration and 5% invalidation, count d5/d15/d25 clusters, classify market risk (NORMAL/CAUTION/HIGH/SEVERE), a | distribution days: same finding in sit-bottoming; also FMP; emits TQQQ/QQQ exposure |
| `market-top-detector` | Assesses heuristic market top risk using O'Neil Distribution Days, Minervini Leading Stock Deterioration, and Monty Defensive Sector Rotation. | built on distribution days + WebSearch for put/call; FMP |
| `exposure-coach` | Generate a one-page Market Posture summary with net exposure ceiling, growth-vs-value bias, participation breadth, and new-entry-allowed vs cash-priority recommendation by integrating signals from breadth, regime, and fl | outputs a net exposure ceiling; core-exposure already sets it |
| `stanley-druckenmiller-investment` | Druckenmiller Strategy Synthesizer - Integrates 8 upstream skill outputs (Market Breadth, Uptrend Analysis, Market Top, Macro Regime, FTD Detector, VCP Screener, Theme Detector, CANSLIM Screener) into a unified convictio | outputs an allocation from 8 upstream skills (5 not runnable); overlaps core-exposure |
| `edge-signal-aggregator` | Aggregate and rank signals from multiple edge-finding skills (edge-candidate-agent, theme-detector, sector-analyst, institutional-flow-tracker) into a prioritized conviction dashboard with weighted scoring, deduplication | ranks signals from skills that need FMP; overlaps your rule tiers |

## Needs WebSearch or data the snapshot doesn't have

| Skill | What it does | Notes |
|---|---|---|
| `market-environment-analysis` | Comprehensive market environment analysis and reporting tool. | collects all data through WebSearch (hard rule 1: snapshot data only) |
| `scenario-analyzer` | Skill that analyzes 18-month scenarios from a news headline. | WebSearch/WebFetch only |
| `us-market-bubble-detector` | Evaluates market bubble risk through quantitative data-driven analysis using the revised Minsky/Kindleberger framework v2.1. | needs put/call, margin debt, IPO counts: not in the snapshot |
| `breadth-chart-analyst` | This skill should be used when analyzing market breadth charts, specifically the S&P 500 Breadth Index (200-Day MA based) and the US Stock Market Uptrend Stock Ratio charts. | reads chart images |

## Needs a paid service, a broker account or a local app

| Skill | What it does | Notes |
|---|---|---|
| `portfolio-manager` | Comprehensive portfolio analysis using Alpaca MCP Server integration to fetch holdings and positions, then analyze asset allocation, risk metrics, individual stock positions, diversification, and generate rebalancing rec | Alpaca brokerage account |
| `parabolic-short-trade-planner` | Screen US equities for parabolic exhaustion patterns and generate conditional pre-market short plans, then evaluate intraday trigger fires from live 5-min bars. | Alpaca + FMP; intraday 5-min bars |
| `breakout-trade-planner` | Generate Minervini-style breakout trade plans from VCP screener output with worst-case risk calculation, portfolio heat management, and Alpaca-compatible order templates (stop-limit bracket for pre-placement, limit brack | Alpaca order templates from vcp-screener output |
| `mt5-robot-tester` | Select the best MetaTrader 5 trading robots (Expert Advisors) that have not been backtested yet, by running the MT5 Strategy Tester from the command line through a 3-round pipeline. | MetaTrader 5 terminal (Windows) |
| `manifoldbt-backtester` | Runs a declarative strategy spec over OHLCV bars with the manifoldbt Rust engine, pairs the fill log into round trips, and emits the eight inputs the backtest-expert skill scores. | manifoldbt Rust engine |
| `finviz-screener` | Build and open FinViz screener URLs from natural language requests. | builds FINVIZ URLs to open in a browser |
| `fxmacrodata-calendar` | Fetch official FXMacroData macro release-calendar events for trade planning, macro regime checks, and event-risk filters. | FXMacroData API key |

## Needs your own trade records (no holdings/journal in this project yet)

| Skill | What it does | Notes |
|---|---|---|
| `trader-memory-core` | Track investment theses across their lifecycle — from screening idea to closed position with postmortem. |  |
| `drawdown-circuit-breaker` | Evaluate account-level drawdown circuit breaker rules from trader-memory-core state and decide whether new trade risk is allowed today. |  |
| `pre-trade-discipline-gate` | Evaluate a local pre-trade checklist before manual order entry, blocking planless, oversized, revenge-risk, market-regime-blocked, or circuit-breaker-blocked entries while journaling the decision for trader-memory-core r |  |
| `trade-performance-coach` | Review closed trades, partial exits, and monthly trade aggregates for process adherence, risk discipline, execution quality, and evidence-based trading behavior patterns. |  |
| `weekly-performance-digest` | Generate a weekly performance summary from closed trader-memory-core theses — win rate, expectancy, profit factor, R-multiple, MAE/MFE, and win/loss pattern analysis by source skill, exit reason, thesis type, sector, and |  |
| `signal-postmortem` | Record and analyze post-trade outcomes for signals generated by edge pipeline and other skills. |  |
| `position-sizer` | Calculate risk-based position sizes for long stock trades. | offline calculator; overlaps core-position-risk (your rule decides size) |
| `kanchi-dividend-review-monitor` | Monitor dividend portfolios with Kanchi-style forced-review triggers (T1-T5) and convert anomalies into OK/WARN/REVIEW states without auto-selling. |  |

## Strategy research and backtesting (offline, not part of the daily report)

| Skill | What it does | Notes |
|---|---|---|
| `backtest-expert` | Expert guidance for systematic backtesting of trading strategies. |  |
| `edge-candidate-agent` | Generate and prioritize US equity long-side edge research tickets from EOD observations, then export pipeline-ready candidate specs for trade-strategy-pipeline Phase I. |  |
| `edge-concept-synthesizer` | Abstract detector tickets and hints into reusable edge concepts with thesis, invalidation signals, and strategy playbooks before strategy design/export. |  |
| `edge-hint-extractor` | Extract edge hints from daily market observations and news reactions, with optional LLM ideation, and output canonical hints.yaml for downstream concept synthesis and auto detection. |  |
| `edge-pipeline-orchestrator` | Orchestrate the full edge research pipeline from candidate detection through strategy design, review, revision, and export. |  |
| `edge-strategy-designer` | Convert abstract edge concepts into strategy draft variants and optional exportable ticket YAMLs for edge-candidate-agent export/validation. |  |
| `edge-strategy-reviewer` | Critically review strategy drafts from edge-strategy-designer for edge plausibility, overfitting risk, sample size adequacy, and execution realism. |  |
| `strategy-pivot-designer` | Detect backtest iteration stagnation and generate structurally different strategy pivot proposals when parameter tuning reaches a local optimum. |  |
| `trade-hypothesis-ideator` | Generate falsifiable trade strategy hypotheses from market data, trade logs, and journal snippets. |  |
| `residual-edge-analyzer` | Separate a strategy return series into declared baseline exposure and residual edge with returns-based OLS attribution, HAC inference, rolling stability, alternate-baseline sensitivity, and regime breakdowns. |  |
| `stockbee-20pct-study` | Build and maintain a Stockbee-style daily 20% mover study for US equities by scanning +20%/-20% movers, classifying catalysts and setup context, updating forward outcomes, and summarizing cohort patterns. |  |
| `stockbee-setup-fluency-trainer` | Build a Stockbee-style setup model book from momentum-burst screener candidates, then update 3-day and 5-day forward outcomes with MFE/MAE, stop-hit status, outcome tags, and cohort statistics. |  |
| `contrarian-setup-gate` | Synthesize the three Jason Shapiro contrarian-pipeline verdicts (COT crowding, news-reaction failure, weekly price-action confirmation) into one actionable setup_status via a fail-closed precedence state machine. |  |

## Tools for building skills, or outside US equities

| Skill | What it does | Notes |
|---|---|---|
| `skill-designer` | Design new Claude skills from structured idea specifications. |  |
| `skill-idea-miner` | Mine Claude Code session logs for skill idea candidates. |  |
| `skill-integration-tester` | Validate multi-skill workflows defined in CLAUDE.md by checking skill existence, inter-skill data contracts (JSON schema compatibility), file naming conventions, and handoff integrity. |  |
| `dual-axis-skill-reviewer` | Review skills in any project using a dual-axis method: (1) deterministic code-based checks (structure, scripts, tests, execution safety) and (2) LLM deep review findings. |  |
| `trading-skills-navigator` | Recommend the right trading workflow, skillset, API profile, and setup path from a natural-language goal. |  |
| `crypto-regime-analyzer` | Quantifies crypto market regime health using free, keyless public data (CoinGecko + Binance funding). |  |
| `futures-position-sizer` | Calculate contract-based futures position sizes from a direction, entry, and stop-loss, using verified per-symbol contract specs (multiplier, tick size, tick value). |  |
| `kanchi-dividend-us-tax-accounting` | Provide US dividend tax and account-location workflow for Kanchi-style income portfolios. |  |
