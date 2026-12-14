# Ranked Asset Allocation Model (RAAM)

RAAM ranks a mixed asset universe each day and holds up to four names. A name can be held only if it is both RSI-strong and currently long its frozen indicator ensemble. Leftover weight goes to gold (GLD) when GLD is eligible, otherwise cash.

**Allocation universe:** `BTCUSDT`, `ETHUSDT`, `TQQQ`, `QTUM`, `SMH`, `GLD`

`RAAM.ipynb` and `Live Trading.ipynb` download that list and allocate across it. Frozen OR ensembles live in `Ensemble_results/master_leaderboard_ensembles.json`. That file also stores ensembles for `GOOG`, `NVDA`, `SOXL`, `HACK`, and `CIBR`. `Additional Exits.ipynb` studies those names together with the allocation book. The allocation notebooks skip a leaderboard name that is not in `TICKERS`.

---

## Repository layout

### Notebooks

| File | Role |
|---|---|
| **`RAAM.ipynb`** | Research / backtest notebook. Rebuilds each frozen OR ensemble on full Close (signals lagged one bar), writes per-ticker CSVs, aligns on the listing calendar, ranks by RSI(28) on cumulative buy-and-hold wealth, allocates with the dual gate, applies 0.10% per-side commissions on weight turnover, and reports net metrics vs in-sample max-Sharpe and max-Omega static portfolios, including Bailey–López de Prado PSR / DSR. |
| **`Live Trading.ipynb`** | Daily operator notebook for live use after the close. Same dual-gate allocation as RAAM. The ensemble position is tagged at that session’s close and applied at the start of the ticker’s next native session (`crypto`, `na`, or `europe`). The last cell emits next-session **BUY / HOLD / SELL / REBALANCE / FLAT** actions from the latest ranks and positions. |
| **`Additional Exits.ipynb`** | Exit study. For each frozen ensemble it compares the ensemble alone with a 50-bar moving-average cross exit, a golden-cross exit (50-bar EMA under the 200-bar EMA), 3× and 4× trailing ATR(14) stops, each of those stops joined with the 50-bar exit, buy-and-hold, and a 200-bar moving-average filter. Results are in-sample and out-of-sample on the saved splits. It does not change the allocation book. |

### Prices

| Path | Role |
|---|---|
| **`lse_prices.py`** | Daily equity candles from London Strategic Edge. Notebooks import `download_lse_daily`. |
| Binance spot klines | Daily candles for crypto pairs (`BTCUSDT`, `ETHUSDT`). No API key. |

Export `LSE_KEY` before a notebook downloads equities. A symbol the London Strategic Edge catalogue does not list is skipped; if every equity symbol is missing, the download raises.

Sample start is `2018-01-01` (`START_DATE` in each notebook).

### Data and ensembles

| Path | Role |
|---|---|
| **`Ensemble_results/master_leaderboard_ensembles.json`** | Frozen best OR ensemble per ticker (members, parameters, IS/OOS metrics, Boruta flag). Input to all three notebooks. |
| **`Ensemble_results/is_oos_splits.json`** | Per-ticker in-sample and out-of-sample windows (`train_ratio` 0.6). `Additional Exits.ipynb` loads this file. The local Boruta notebook writes it. |
| **`RAAM_data/`** | Per-ticker CSVs written by RAAM / Live Trading. Each file has `Date`, `{TICKER}_BnH` (buy-and-hold return), `{TICKER}_Strategy` (ensemble strategy return), and `{TICKER}_Position` (0/1 long gate). |

Allocation-book CSVs:

| File | Ticker |
|---|---|
| `btcusdt_raam.csv` | BTCUSDT |
| `ethusdt_raam.csv` | ETHUSDT |
| `tqqq_raam.csv` | TQQQ |
| `qtum_raam.csv` | QTUM |
| `smh_raam.csv` | SMH |
| `gld_raam.csv` | GLD |

Other CSVs in `RAAM_data/` are leftovers from earlier experiments and are not in the current allocation `TICKERS` list: `upro_raam.csv`, `smh_l_raam.csv`, `eth_usd_raam.csv`, `qqq_raam.csv`, `stoxx50e_raam.csv`, `blok_raam.csv`, `dgrw_raam.csv`, `hack_raam.csv`, `moat_raam.csv`, `remx_raam.csv`, `vlue_raam.csv`.

### Upstream research (local / gitignored)

These are not re-run by the allocation notebooks. They produced the frozen leaderboard and the IS/OOS split file:

| Path | Role |
|---|---|
| **`Indicator_sweeps/`** / **`Indicator_sweep_results/`** | Per-ticker parameter sweeps for the active indicators. |
| **`Multi-Asset Boruta Ensemble.ipynb`** | Builds OR ensembles from sweep results and writes `master_leaderboard_ensembles.json` and `is_oos_splits.json`. |
| **`Pinescript/`** | TradingView ports of the frozen per-ticker ensembles. |

---

## Frozen ensembles

Active signal builders in the notebooks: `Triple EMA`, `MACD`, `RSI`, `VORTEX`, `ALMA`. Grid search is off. Member parameters come from the leaderboard `param_display`.

Allocation book:

| Ticker | Ensemble |
|---|---|
| BTCUSDT | Triple EMA OR MACD |
| ETHUSDT | Triple EMA OR MACD OR ALMA |
| TQQQ | Triple EMA OR MACD OR RSI |
| QTUM | Triple EMA OR MACD OR RSI |
| SMH | MACD OR RSI OR ALMA |
| GLD | MACD OR VORTEX OR ALMA |

Also stored, and included in `Additional Exits.ipynb`:

| Ticker | Ensemble |
|---|---|
| GOOG | Triple EMA OR MACD OR ALMA |
| NVDA | Triple EMA OR RSI |
| SOXL | Triple EMA OR MACD |
| HACK | Triple EMA OR MACD OR ALMA |
| CIBR | Triple EMA OR MACD |

---

## How allocation works

1. **Rebuild ensembles.** For each leaderboard ticker that has a downloaded Close series, rebuild the saved OR ensemble. Signals are lagged one bar. Write `RAAM_data/{slug}_raam.csv`.
2. **Align.** Dates run from `START_DATE`. An asset with no bar yet stays out and joins on its first bar. After every asset has listed, dates are the intersection. Pre-listing gaps stay missing and do not enter RSI.
3. **Rank.** RSI(28) on each ticker’s cumulative buy-and-hold wealth (not price). RSI below 50 → rank 0. Rank 1 = strongest remaining.
4. **Allocate.** `TOP_N` is 4. Each selected name gets 25%. Dual eligibility: rank in 1–4 and position == 1. In RAAM, yesterday’s rank and position set today’s weights. In Live Trading, the close-tagged position is applied at the start of that ticker’s next native session. Leftover slots go to GLD when GLD’s rank is above 0 and its position is 1, otherwise cash.
5. **P&L.** Daily return = weight × buy-and-hold return (the ensemble is a gate, not the P&L series). RAAM then subtracts 0.10% per side on `sum(|Δw|)`.

---

## How to run

From the repo root, with `TA-Lib`, `numpy`, `pandas`, `vectorbt`, `scipy`, and `matplotlib`. Export `LSE_KEY` first. `Ensemble_results/master_leaderboard_ensembles.json` must already exist. Additional Exits also needs `Ensemble_results/is_oos_splits.json`.

- **Research / backtest:** open `RAAM.ipynb` and run all cells in order.
- **Live positions:** open `Live Trading.ipynb` after the market close and run all cells in order.
- **Exit study:** open `Additional Exits.ipynb` and run all cells in order.

Per-ticker signal calendars use 365 days for crypto and 252 for stocks. Portfolio Sharpe, Sortino, and the related RAAM metrics use 252. Ensemble signal backtests, including Additional Exits, use $100,000 starting cash, 0.05% fees, and 0.05% slippage.
