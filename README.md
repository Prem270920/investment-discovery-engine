# Investment Discovery Engine

A website that helps people who are new to investing browse Australian, US and global stocks and funds, grouped by how risky they are and explained in plain English.

**[Open the live demo](https://discovery-engine-ommq.onrender.com)**. It runs on a free server that sleeps when idle, so the first load can take up to a minute.

[![Tests](https://github.com/Prem270920/investment-discovery-engine/actions/workflows/tests.yml/badge.svg)](https://github.com/Prem270920/investment-discovery-engine/actions/workflows/tests.yml)
[![Nightly data refresh](https://github.com/Prem270920/investment-discovery-engine/actions/workflows/nightly-refresh.yml/badge.svg)](https://github.com/Prem270920/investment-discovery-engine/actions/workflows/nightly-refresh.yml)

> **Educational tool, not financial advice.** Nothing here tells you what to buy. The price projections show a statistical trend, not a prediction.

![A short tour: the dashboard, opening an asset, and replaying the forecast test](docs/images/demo.gif)

## What it does

- Groups 56 stocks and funds into six themed rows, like "Safe & Steady" and "Higher-Risk Growth", using a model trained on how they actually move.
- Shows how risky each one is with a simple label and a strip of dots from calm to volatile.
- Explains each asset in plain words: what it is, how its price has moved, and what the key numbers mean.
- Projects the next 30 days with two models, a classic statistical one (ARIMA) and a small neural network (GRU), and lets you replay how both did on 30 days they never saw.

<table>
  <tr>
    <td align="center" valign="top">
      <img src="docs/images/dashboard.png" width="300" alt="The dashboard: the S&amp;P 500 at the top, then rows of assets grouped by risk, each with a strip of dots from calm to volatile"><br>
      <sub>Rows of assets, each with a calm to volatile strip</sub>
    </td>
    <td align="center" valign="top">
      <img src="docs/images/knowledge-card.png" width="300" alt="An asset card for VOO: what it is in plain English, its price over a year, and six key numbers with a one line explanation each"><br>
      <sub>An asset explained in plain words</sub>
    </td>
    <td align="center" valign="top">
      <img src="docs/images/race-result.png" width="300" alt="The forecast section for NVDA after a replay: the real price against the ARIMA and GRU predictions over 30 days, and the verdict that ARIMA wins"><br>
      <sub>The forecast test replayed: ARIMA wins</sub>
    </td>
  </tr>
</table>

## How it works

```mermaid
flowchart LR
    yahoo["Yahoo Finance"] --> pipeline
    subgraph nightly["GitHub Actions, after each US trading day"]
        pipeline["Pipeline: prices, risk metrics, clusters, ARIMA and GRU forecasts"] --> database[("SQLite database")]
        database --> checks["Sanity checks and tests"]
        checks --> image["Docker image with the database inside"]
    end
    image --> registry["GitHub Container Registry"]
    registry -->|"deploy hook"| render["Render: FastAPI serves the API and the React app"]
    render --> browser["Your browser"]
```

All the heavy work happens once a night. The live site only reads the database baked into its image, so it never waits on Yahoo and keeps working if Yahoo is down.

## Key results

Both models were tested on the same 30 trading days that neither saw in training. From `python -m src.ml.lens_report`, with prices through 3 December 2026:

| Result | Value |
|---|---|
| ARIMA wins | 35 |
| GRU wins | 10 |
| Too close to call | 11 |
| Median error, ARIMA | 3.01% |
| Median error, GRU | 3.33% |

These numbers are a snapshot from 3 December 2026. The live site refreshes nightly, so its numbers may differ.

With only a year of prices per asset, the simpler ARIMA model is the better forecaster more often, and about a fifth of the results are too close to call.

## Three things that went wrong

- **The impossible beta.** A Sydney listed fund that holds the S&P 500 came out almost unrelated to the S&P 500. Yahoo takes its currency rate and the Australian close at different times of day, so the app now reports the number that includes the currency effect and explains why.
- **Rows that reshuffled every run.** Retraining the grouping model on every run redrew the rows, and once labelled every bond fund "Recent Underperformers". The model is now trained once and frozen, so assets stay in their rows.
- **A pipeline that said it worked.** The run summary said it had computed metrics for 56 assets while the database held nothing, because a refactor had dropped the save step. I found it by counting rows, and I have checked results instead of logs ever since.

The full stories are below, under "More detail".

## Run it locally

You need Python 3.13 and Node.

```bash
git clone https://github.com/Prem270920/investment-discovery-engine.git
cd investment-discovery-engine
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m src.pipeline --recreate
cd frontend && npm ci && npm run build && cd ..
uvicorn src.api.main:app
```

Then open http://localhost:8000. The pipeline takes a few minutes. Without PyTorch it skips the GRU and the app shows ARIMA only; see "Development setup" below to add it.

## Tech stack

Python 3.13, pandas, scikit-learn, statsmodels, PyTorch, SQLite, FastAPI, React with Vite, hand drawn SVG, Docker, GitHub Actions and Render.

---

## More detail

<details>
<summary><b>Why I built it</b></summary>

If you have never invested, the hard part is not the buying. There are thousands of options, the data is scattered, and every source assumes you already know what beta means. A curious beginner might spend a weekend looking up funds, trying to tell which are "safe", and giving up.

This app does that sorting for them. It pulls the data, computes the risk numbers, groups similar assets and explains each one. It covers Australia, the US and global funds, because I live in Melbourne and most tools are US only.

</details>

<details>
<summary><b>The interface in detail</b></summary>

The page tells a story you steer by scrolling, hovering and tapping.

- **Themed rows** come from a clustering model. Each row has a **risk spread strip**: one dot per asset on a track from calm to volatile. Point at a dot and its card lights up.
- **The market backdrop** at the top shows the S&P 500's year for context.
- **Asset cards** show a risk label, a three month price line and its change, and the Sharpe ratio with a short explanation.
- **Each asset opens as a four part story**: what it is, how it moves, what might happen, and similar assets. A sticky index jumps between parts. Summaries are in plain English, with a glossary for the jargon.
- **Two forecasts and a test replay.** ARIMA and the GRU each project 30 days. A button replays the test both sat, drawing their predictions beside the real price, then shows who won or whether it was too close to call.
- **Colour only ever means risk.** Price lines are one neutral colour, and direction is shown by the + or minus sign. The three lines in the replay are told apart by style: solid for the real price, dashed for ARIMA, dotted for the GRU.
- **Motion is never required.** With reduced motion turned on, everything shows its final state. Every control works from the keyboard.

There is no chart or animation library. The charts, the strips and the replay are hand drawn SVG, and motion is CSS transitions plus `requestAnimationFrame`.

</details>

<details>
<summary><b>The pipeline</b></summary>

The pipeline runs these stages inside one database transaction:

1. Ingest the assets and their prices.
2. Ingest the benchmarks (S&P 500, S&P/ASX 200 and the AUD/USD rate).
3. Compute risk metrics: volatility, Sharpe and beta.
4. Assign clusters with the frozen model.
5. Fit ARIMA forecasts, then (5b) GRU forecasts.
6. Write plain English descriptions.

If any stage fails, the whole run rolls back, so the database never ends up half filled. The GRU stage is the one exception: if torch is missing or one asset fails to train, that is recorded for that asset and the run carries on. An optional model should not be able to sink the data everything else depends on.

Today that is 56 assets, about 14,600 daily prices and six clusters.

</details>

<details>
<summary><b>The full stories</b></summary>

### The beta that was impossible

IVV.AX is an ASX listed fund that holds the S&P 500. Its US twin, IVV, is the same fund. Against the S&P 500, IVV came out at a beta of 1.02, which is right. IVV.AX came out at **0.03**. That is impossible: a fund holding the S&P 500 cannot move independently of it. I only caught it because the twin was there to compare.

I tested three ideas in turn:

1. **Time zones.** The ASX closes before New York opens, so matching daily returns by date compares different days. Switching both to weekly returns moved beta from 0.03 to 0.34. Better, still wrong.
2. **Currency.** IVV.AX is priced in AUD and the index in USD. Converting to USD first moved it to 0.67. Better, still wrong.
3. **Converting the wrong way.** Dividing instead of multiplying gave a correlation of −0.007. Much worse, so that idea was dead.

The test that settled it compared IVV.AX in USD directly with IVV. Same fund, same currency, so they should correlate at about 0.99. They came out at **0.67**, while IVV against the index came out at 0.996. The method was fine; the conversion was the broken link. Yahoo's daily FX rate and the ASX close are taken at different times of day, so multiplying them removes some of the currency effect and adds timing noise. **The free data cannot support a clean currency conversion.**

So I report the number that includes the currency effect, and the app explains it. **0.33 is a real number**: an Australian holding this unhedged fund really does not get one to one exposure to the S&P 500, because currency moves dilute it. Adding IHVV.AX, the currency hedged version, gave a beta about twice as high. That supports the explanation without fully closing the gap; the rest is the timing effect I could not fix.

### Rows that reshuffled every run

The first version refit the clustering model on every run. Market data moves, so the groups redrew themselves each time. One run labelled every bond fund "Recent Underperformers". True that week, and useless as a category.

The fix separates training from use. `train_clusters.py` fits the model, names the clusters and saves both in one file. The pipeline loads that file and only predicts, so the same assets land in the same rows. Freezing the names fixed a second bug too: the naming rules had been re run against shifting centres, so a row could quietly change meaning.

The order of the naming rules mattered. An early version gave "Higher-Risk Growth" to the most volatile cluster, which grabbed two assets that were volatile because they had crashed (Sharpe −1.28). Growth now keys on beta, and "Safe & Steady" is claimed before "Underperformers" so bonds are not mislabelled in a rising market.

### A pipeline that said it worked when it did not

The run summary said `metrics computed: 56`. The database had zero rows. A refactor had dropped the `session.commit()`, so every run did its work, reported success, then threw it all away. I found it by counting rows instead of trusting the log. Checking the outcome rather than the message has caught more problems in this project than anything else.

</details>

<details>
<summary><b>The forecasts, and why they are honest</b></summary>

Forecasting prices reliably is not possible, so the goal was never accuracy. It was a forecast that shows its own uncertainty instead of hiding it. Two things do that.

**The range widens.** Being unsure about tomorrow is very different from being unsure about six weeks out. The shaded band grows with the square root of the number of days. For VAS.AX it goes from 3.55 wide on day one to 19.68 by day thirty.

**Each forecast reports its own measured error.** The model trains without the last 30 days, predicts them, and the page shows how far off it was. For VAS.AX it reads: *"Tested on the most recent 30 days it had never seen, this model's projections were off by about 2.11% on average."*

The error tracks risk. Across all 56 assets, the rank correlation between error and volatility is 0.71, and the median error rises with every risk tier: 1.42%, 2.94%, 3.29%, 3.61% and 5.05% from "Very low" to "Very high". Single assets do not always follow it; in this run VOO's error is higher than CSL.AX's. With prices through 3 December 2026:

| Asset | Risk | Error |
|---|---|---|
| SHY (short term treasuries) | Very low | 0.38% |
| BND (total bond market) | Very low | 1.00% |
| VOO (S&P 500) | Low | 4.17% |
| AAPL | Very high | 1.63% |
| CSL.AX | Very high | 2.27% |

So "trust this less for volatile assets" is something the app can show, not just say.

For each asset two ARIMA models compete, one on prices and one on daily returns, each with its settings chosen automatically. Both are tested and the better one is kept. In this run 34 assets went with prices and 22 with returns, so both earn their place.

</details>

<details>
<summary><b>The second forecasting lens: GRU against ARIMA</b></summary>

I wanted to know whether a neural network beats a classic model on the same job. Every asset also gets a GRU forecast, and both are judged on the same 30 held out days.

**Why a small GRU.** Each asset has about a year of daily prices, 254 to 258 days. After holding out 30 days and cutting the rest into 30 day windows of returns, the GRU gets about 156 training windows per asset. That is tiny for a neural network, so the model is deliberately small: 32 hidden units and 3,393 weights in total, trained with early stopping and a fixed seed so reruns match. A GRU rather than an LSTM because it has fewer moving parts for the same idea. Anything bigger would memorise the year.

**Per asset now, one shared model later.** Each GRU learns from one asset's history. A single model trained on all 56 assets would see about 8,700 windows instead of 156, which is the obvious fix for the data problem. It also raises new questions, like whether a bond fund's history helps forecast NVIDIA. The windowing code already accepts many price series, so pooling them is a small change.

**Same test, same rules.** Both models are scored on the same 30 days with the same measure (RMSE as a percent of price). The GRU predicts daily returns and rebuilds prices exactly like ARIMA's returns model, and its range uses the same 95% level. A gap under 0.05 percentage points counts as **too close to call**: the errors are stored to two decimals and come from one 30 day test, which cannot separate models that close. The pipeline records the verdict once, and the API and the app read it from there.

The full report, with prices through 3 December 2026:

```
Second forecasting lens: GRU against ARIMA on the same 30 held out days
Prices through 2026-12-03
Assets compared: 56 (not compared: 0)

Outcomes
  ARIMA wins          35
  GRU wins            10
  Too close to call   11

Median backtest error (RMSE, percent of price)
  ARIMA   3.01%
  GRU     3.33%

Median backtest error by cluster
  Cluster                     Assets    ARIMA      GRU
  Broad Market Core               15    2.33%    2.58%
  Higher-Risk Growth               9    4.27%    5.92%
  Income Generators               12    3.65%    3.91%
  Market-Neutral Defensives        8    2.94%    3.43%
  Recent Underperformers           5    6.02%    6.41%
  Safe & Steady                    7    1.48%    1.51%

Biggest GRU wins (margin in percentage points)
  DIA      ARIMA   2.94%  GRU   2.49%  margin  0.45
  PG       ARIMA   5.23%  GRU   4.87%  margin  0.36
  CBA.AX   ARIMA   6.33%  GRU   6.05%  margin  0.28
  JNJ      ARIMA   3.61%  GRU   3.33%  margin  0.28
  TLS.AX   ARIMA   4.80%  GRU   4.54%  margin  0.26

Biggest ARIMA wins (margin in percentage points)
  NVDA     ARIMA  26.33%  GRU  30.79%  margin  4.46
  XLE      ARIMA   7.53%  GRU  11.56%  margin  4.03
  XLK      ARIMA  10.44%  GRU  12.92%  margin  2.48
  BHP.AX   ARIMA   4.27%  GRU   6.19%  margin  1.92
  WOW.AX   ARIMA   2.13%  GRU   3.69%  margin  1.56
```

**What it means.** The neural network is not the better forecaster here. ARIMA has the lower median error overall and in every cluster. The GRU's wins are narrow, none by more than half a point, while ARIMA's biggest wins are large and come from big movers like NVDA, the energy fund XLE and the tech fund XLK. With about 156 training windows per asset, that is roughly what I would expect: the simpler model has fewer ways to go wrong.

**One test, and it moves.** Each result comes from a single 30 day window, so read it as this month's exam, not a law. On 25 November the same report gave ARIMA 35, GRU 15 and 6 too close, with median errors of 4.01% and 4.71%, and the GRU had the lower median in the Safe & Steady and Market-Neutral Defensives rows. A week of new data erased that edge. In another case, AAPL went from too close to call (1.63% against 1.62%) to a clear ARIMA win (1.38% against 1.48%) between two runs one trading day apart.

**Even the inputs move.** Two runs a few minutes apart, with markets closed, got different prices from Yahoo for 1,891 of 14,938 stored rows across 46 symbols, almost all by less than one part in two million. That was enough to change ARIMA's chosen settings for VAP.AX and to move errors by up to 0.09 points (IVV.AX from 2.23% to 2.31%, KO from 5.91% to 5.82%). That is more than the 0.05 threshold, so a revision alone can flip a close result. It is another reason not to crown a winner on a tiny gap, and why I check code changes on a copy of the database with prices held fixed.

</details>

<details>
<summary><b>Design decisions</b></summary>

**Where a fund is listed is not what it holds.** Yahoo says IVV.AX trades on the ASX in AUD. It does not say the fund holds 500 American companies, so a simple "`.AX` means Australian" rule would put a US fund under the Australia filter. A short override map fixes only the exceptions: eleven entries for 56 assets. Single stocks do not need one; funds do, because a fund can hold anything.

**The list of assets is small on purpose.** I could load the ASX 200 and the S&P 500 and show 700 assets. That would recreate the overload the app exists to solve, and nothing in the free data says what an unfamiliar fund holds, so labels could not be checked. The list lives in `config/universe.yaml`, so growing it is a config change.

**Risk numbers are computed, not fetched.** Yahoo returns no beta for any fund I tested, and funds are most of what a beginner should look at. So volatility, Sharpe and beta are all computed from stored prices, the same way for funds and stocks.

**The clustering model does not see labels.** It gets volatility, Sharpe, beta and dividend yield, but not asset type, sector or country, or it would just rediscover the usual categories. That is why "Market-Neutral Defensives" holds a utilities fund, an energy fund, Johnson & Johnson and Coca-Cola: they all move independently of the market.

**The explanations are templates, not generated text.** They are built by rules from the computed numbers. In a finance tool for beginners, a model that sometimes invents a fact is worse than wording that is a little stiff. Everything on the page traces back to a number in the database.

</details>

<details>
<summary><b>Known limitations</b></summary>

- **Beta for foreign currency funds includes the currency effect.** Removing it needs FX rates taken at market close, which the free data does not provide.
- **Risk labels are relative to these 56 assets.** They are fifths, so "Very low risk" means "among the calmest fifth here", not an absolute claim.
- **Cluster names are my reading of the model.** They come from rules applied to the cluster centres. Stable and reasonable, but the algorithm itself names nothing.
- **Tests do not cover live downloads.** There are 183 Python tests (174 in the fast suite, plus 9 slow ones that fit real ARIMA models or train the GRU) and 157 frontend tests. They cover the risk metrics, both forecasts, storage, the pipeline flags, the API and the interface. Fetching from Yahoo is checked by the nightly run's row counts instead.
- **SQLite.** Fine for one nightly writer and a read only site. Concurrent writes would need Postgres; the database layer is there so that is a connection setting.

</details>

<details>
<summary><b>How the data stays fresh, and how to roll back</b></summary>

The workflow `.github/workflows/nightly-refresh.yml` runs at 22:30 UTC Tuesday to Saturday, after the US market closes. It can also be started by hand from the Actions tab. Each run:

1. Rebuilds the database from scratch, GRU included (CPU only torch on the runner).
2. Checks it: 56 assets, 56 ARIMA forecasts and at least 50 GRU results. Then it runs both test suites.
3. Builds the image and pushes it to GHCR tagged `latest`, the date (`YYYYMMDD`) and the short commit.
4. Asks Render to deploy that night's date tagged image, then watches `/api/health` for up to 10 minutes until it reports the new `data_as_of`.

If anything before the deploy fails, nothing is deployed and the site keeps the previous night's data. `data_as_of` on `/api/health` always shows which trading day the live data runs through.

One time setup: a `RENDER_DEPLOY_HOOK_URL` repository secret, and write access for this repository on the GHCR package (package settings, Manage Actions access).

**Rolling back.** Every night's image stays in GHCR under its date. In the Render dashboard, open the service's Settings, change the image tag to an earlier date (for example `ghcr.io/prem270920/investment-discovery-engine:20261201`), save and deploy. The next nightly run deploys a new image again, so disable the workflow in the Actions tab first if the rollback should stick.

The separate workflow `.github/workflows/tests.yml` runs the fast Python tests and the frontend tests on every push and pull request to `main`.

</details>

<details>
<summary><b>Development setup and pipeline options</b></summary>

For development, run the API with reload and the frontend with Vite in two terminals:

```bash
uvicorn src.api.main:app --reload
```

```bash
cd frontend && npm install && npm run dev
```

The app is then on http://localhost:5173 and calls the API on port 8000.

The GRU needs PyTorch, which has its own requirements file so the app runs without it:

```bash
pip install -r requirements-ml.txt
```

Pipeline options:

- `--skip-forecasts` skips ARIMA, the slow stage. Stored forecasts are kept.
- `--skip-neural` skips the GRU. Setting `DISCOVERY_DISABLE_TORCH=1`, or not having torch, marks every GRU as skipped.

To print the head to head report after a run:

```bash
python -m src.ml.lens_report
```

The clustering model is committed (`models/cluster_model.joblib`), so you get the same six rows I do. To retrain it:

```bash
python -m src.ml.train_clusters
```

</details>

<details>
<summary><b>Production settings and Docker</b></summary>

In production there is one server. Once the frontend is built, FastAPI serves the app at `/` and the API under `/api` from the same address:

```bash
cd frontend && npm ci && npm run build && cd ..
uvicorn src.api.main:app --host 0.0.0.0 --port 8000
```

Leave out `--reload` in production; it only matters while editing. If `frontend/dist` is missing, the API still starts, logs one warning and serves only `/api`.

Settings come from environment variables. None are needed to run locally:

| Variable | Default | What it sets |
|---|---|---|
| `DISCOVERY_DATABASE_PATH` | `data/investments.db` | The SQLite file. Relative paths start from the repo root. |
| `DISCOVERY_CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Other addresses allowed to call the API, comma separated. Set it empty when the API serves the app itself. |
| `DISCOVERY_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` or `CRITICAL`. An unknown value stops startup. |
| `DISCOVERY_DISABLE_TORCH` | unset | Set to `1` to run the pipeline without the GRU. |

**Docker.** The image builds the frontend, installs `requirements.txt` without torch, and copies in the code, the cluster model and the database, so it serves exactly the data it was built with. Build it for `linux/amd64`, which Render and most hosts use, even on an Apple Silicon Mac:

```bash
docker buildx build --platform linux/amd64 -t discovery-engine --load .
docker run --rm --platform linux/amd64 -p 8000:8000 discovery-engine
```

Then open http://localhost:8000. The app listens on `$PORT` when the host sets one, and on 8000 otherwise. The GRU still shows without torch, because its results are read from the database like everything else.

</details>

<details>
<summary><b>What I would do next</b></summary>

A question and answer layer: ask in plain English, for example "which bond funds held up best this year?", and get an answer built from the stored data, with every number checked against the database before it is shown. It will be the only part of the app allowed to call the network while serving a request.

I would also train one shared GRU across all 56 assets. It would see about 8,700 training windows instead of about 156, which is the most direct answer to the GRU's data problem.

</details>

---

Built by Prem Kumar S, Master of Data Science, Monash University. [LinkedIn](https://www.linkedin.com/in/prem-kumar-s-de/)
