# energy-price-forecast: IEX price forecaster

**Latest forecast: [report/README.md](report/README.md)** (updated automatically every day at about 9:00 AM and 1:30 PM IST by GitHub Actions).

Next-day 15-minute price forecasts for IEX Day-Ahead (DAM) and Real-Time (RTM) markets,
each with a low / likely / high range (about 8 in 10 days land inside the range).

## Automatic runs
The workflow in `.github/workflows/forecast.yml` downloads new IEX prices, forecasts tomorrow, writes `report/README.md` and a chart, and commits them. To run it by hand: Actions tab, Daily IEX forecast, Run workflow (optionally give a date).

## Running it yourself
```
pip install -r requirements.txt
python fetch_iex.py                      # pulls new IEX DAM + RTM prices since last run
python forecast.py predict 2026-12-18    # forecast a delivery date (default: tomorrow)
python forecast.py backtest              # re-check accuracy on Jun 2026 onward
```
- Morning of D-1 (before DAM bidding closes at 10 AM): run predict for D to get the DAM forecast.
- After 1 PM on D-1 (DAM results out): run predict for D again to also get the RTM forecast for D.
- Output: `forecasts/forecast_<date>.csv` (block, time, dam_low/likely/high, rtm_low/likely/high, dam_actual if known).

## Accuracy (trained before 1 Jun 2026, tested 1 Jun to 17 Dec 2026)
| Market | Avg error per block | Simple-rule error | Better by | Error % of price | Actual inside range |
|---|---|---|---|---|---|
| DAM | Rs 575/MWh | Rs 677 | 15% | 10.4% | 88% |
| RTM | Rs 1,036/MWh | Rs 1,099 | 6% | 20.8% | 83% |

## Data
IEX public API `https://www.iexindia.com/api/v1/{dam|rtm}/market-snapshot` (15-min MCP, MCV, bids), Jan 2023 onward.
PXIL is not included: pxil.co.in refuses connections from the cloud workspace.

## Not yet used (biggest likely gains)
Weather (temperature, wind, solar), all-India demand forecast, holidays list, coal/hydro, transmission congestion.
