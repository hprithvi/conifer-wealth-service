# Methods and data

How Conifer works out its figures, where the prices come from, and what it keeps about you.

Conifer gives you data and analysis. It isn't an investment adviser, it doesn't recommend products, and it doesn't take orders. What you do with the figures is your decision.

**On this page:** [the simulation](#the-simulation) · [what stands out](#what-stands-out-in-your-portfolio) · [the scores](#the-diversification-scores) · [where the data comes from](#where-the-data-comes-from) · [what is stored](#what-is-stored-and-what-isn-t) · [references](#references)

## The simulation

### The idea

Nobody knows what your portfolio will do next year. What we do have is a record of what its holdings did on several hundred real days. A Monte Carlo simulation uses that record to build thousands of possible years, then looks at how they spread out.

Picture the past three years as a film cut into short scenes, each 20 trading days long. To make one possible year, Conifer picks scenes at random and joins them until it has 12 months. It does this 10,000 times. Some of those years contain several bad scenes in a row, some contain none, and most fall in between.

### Step by step

1. **Read the prices.** Conifer takes up to three years of daily closing prices or NAVs for every holding, on the days when all of them have one.
2. **Work out each day's return for the whole portfolio,** using your current weights. If you hold 60% in a fund that rose 1% and 40% in a stock that fell 0.5%, that day's return is 0.6 × 1% − 0.4 × 0.5% = +0.4%.
3. **Draw blocks of 20 days.** A block can start on any day, blocks can overlap, and the same block can be drawn more than once.
4. **Join the blocks.** A month counts as 21 trading days, so 12 months is 252 days, or 13 blocks with the last one cut short.
5. **Compound the daily returns** to get one possible return for the period.
6. **Repeat 10,000 times** and sort the results.

This method is called a **moving block bootstrap** (Künsch, 1989).

### Why real blocks, and not a bell curve

- **Crashes stay in.** Many calculators draw returns from a bell curve, which makes very bad days look rarer than they are. Conifer only replays days that happened.
- **Bad days keep their neighbours.** Markets have rough patches. Drawing 20 days at a time keeps much of that, where single days would scatter it.
- **Holdings move together as they really did.** Each day is replayed for the whole portfolio, so if two funds fell on the same day, they fall together in the simulation too.

### How to read the results

| Figure | What it means |
| --- | --- |
| Bottom 10% (bad case) | 1 in 10 simulated outcomes was worse than this |
| Median | Half the outcomes were better and half were worse |
| Top 10% (good case) | 1 in 10 simulated outcomes was better than this |
| Mean | The average. A few very good outcomes can pull it above the median |
| Chance of a loss | The share of outcomes that ended below zero |

A bad case of −12% doesn't mean you can't lose more than 12%. It means 1,000 of the 10,000 simulated outcomes did worse.

These are total returns over the period, not yearly rates, and they are before tax and exit loads.

### Same prices, same answer

Random draws start from a number called a seed. Your login has one fixed seed, so the same portfolio and the same prices always give the same figures. If a figure changes, it is because the prices or your holdings changed, not because of luck. Comparisons use the same seed for both portfolios.

### What it can't tell you

- **It only knows three years at most.** If those years were mostly good, the results will look good too. A kind of crisis that isn't in the record can't appear in the simulation.
- **One new holding shortens everyone's record.** All holdings need prices on the same days, so a fund launched 18 months ago limits the whole portfolio to 18 months. Below 252 days, Conifer doesn't run the report.
- **It assumes steady weights.** The portfolio is treated as if it were brought back to today's weights every day. Yours will drift.
- **Patterns longer than 20 days are broken up.** A two-year slump is replayed in pieces, not as one stretch.
- **Taxes, costs and new money are left out.**

It is closer to a crash test than a weather forecast. It shows how the portfolio might hold up under conditions that have happened, not what will happen.

## What stands out in your portfolio

The first cards on your report follow fixed rules. No AI writes them, and none of them is a recommendation.

### Holdings that move closely together

Correlation measures how alike two holdings' daily moves are, from −1 (always opposite) to 1 (always together). Conifer lists every pair at **0.80 or higher**.

Two large cap funds often reach that level because they own many of the same shares. It isn't a fault in either fund. It means that holding both spreads your money less than the number of names suggests.

### What held returns back

For each holding, Conifer works out:

> effect = weight × (the holding's return − the portfolio's return)

Say a holding is 20% of the portfolio and lost 8%, while the portfolio gained 10%. Its effect is 0.20 × (−8% − 10%) = −3.6 points. Had it matched the portfolio, the portfolio would have gained 3.6 points more. Conifer names a holding when the effect is **0.5 points or more**, over the last 12 months and over the full history used.

Three things to keep in mind:

- **These aren't your own returns.** They assume you bought today's weights at the start and left them alone.
- **Stock prices leave out dividends,** and an IDCW fund's NAV drops when it pays out. Both look a little worse here than they were.
- **A steady holding can show up after a strong year for shares.** A debt fund that returned 7% in a year when the rest returned 20% held the return back, and may still be the part that cushions a fall.

## The diversification scores

Each runs from 0 to 100, and higher means better diversified.

| Score | The question it answers | How it is worked out |
| --- | --- | --- |
| Spread | Is the money split evenly, or piled into a few holdings? | 100 × (1 − the sum of squared weights) |
| Independence | Do the holdings move differently from each other? | 100 × (1 − the weighted average correlation) |
| Offset | How much do their ups and downs cancel out? | 100 × (1 − portfolio volatility ÷ the weighted average volatility of the holdings) |

Spread counts funds, not the shares inside them. Ten funds that own the same shares can score well on spread and poorly on independence, which is why there are three scores.

**Share of risk** shows how much of the portfolio's ups and downs come from each holding. **Volatility** is the standard deviation of daily returns, scaled to a year with 252 trading days. The **Sharpe ratio** is the return above the RBI repo rate, divided by volatility.

## Where the data comes from

| Data | Source |
| --- | --- |
| Mutual fund NAVs | [AMFI](https://www.amfiindia.com/), read through [mfapi.in](https://www.mfapi.in/) |
| Stock and ETF closing prices | [NSE](https://www.nseindia.com/) daily bhavcopy files |
| Fund and stock names, ISINs and categories | AMFI's scheme list and the open-source [casparser-isin](https://github.com/codereverser/casparser-isin) list |
| Risk-free rate | The repo rate on the [Reserve Bank of India](https://www.rbi.org.in/) website, or the last rate we checked if the site can't be read. The report says which |
| Your holdings | The CAS you upload, from CAMS, KFintech, NSDL or CDSL |
| Asset class history | Listed on the "How assets have moved" page |

Prices are end-of-day, never live. Each report shows the date of its latest prices.

### How prices are checked

- A holding with under 252 days of prices, or whose prices stopped more than 10 days before the others, is left out. The report names it and shows its weight.
- A missing price is filled with the last one for up to 5 trading days.
- A move across a gap of more than 7 calendar days is left out of the simulation and the risk measures, because it would pack weeks of movement into one day.
- A sudden one-day fall in a share that matches a split or bonus ratio is adjusted, and the report says so.
- A one-day move above 20%, or a run of identical prices, is flagged in the report's data notes.

Bonds held directly and NPS are read from the CAS but left out of the analysis, because we have no daily prices for them.

## What is stored, and what isn't

### Stored

| What | Why |
| --- | --- |
| Your login email address | To send your login code |
| Each holding's ISIN and percentage weight, if you save | To show your report again. One portfolio at a time: saving a new statement replaces the old one |
| The portfolio's name, which is the statement's date, and when you saved it | To label your report |
| Models you build: their names, ISINs and weights | To compare with your portfolio |
| The settings of each report on a saved portfolio: period, number of simulations, seed and dates of the price history | So the figures can be reproduced |
| Access requests: your email, what describes you, your note and the campaign tags in the link you used | To reply to you. Cleared after 12 months |

### Not stored

- **The CAS file and its password.** Both are read in memory while you wait, then dropped. Neither is written to disk, a database or a log.
- **Your name, PAN, address, phone number, folio numbers and demat account numbers.**
- **Units and rupee values.** They are shown to you while you confirm the holdings, and turned into percentages before anything is saved.
- **Holdings you leave out,** and anything at all if you choose "See report without saving".
- **Reports and PDFs.** They are built when you ask, and held in memory only while you're logged in.

### Also worth knowing

- **Who can see your data:** the database checks every request, so another user can't read or change your portfolio. The people who run Conifer can reach the database to maintain it. They would see a login email, ISINs and percentages, and no amounts.
- **Your browser** keeps one cookie, which holds a random login ID. You're logged out after 30 minutes without activity.
- **Companies that host Conifer:** Supabase runs the login and the database, and keeps sign-in records such as times and IP addresses. Streamlit hosts the app and keeps its own server logs.
- **Visits to the home page** are counted by campaign only, with no IP address or visitor ID.

### Deleting your data

**Delete** on the My portfolio page removes your portfolio and the record of its runs at once. You can delete models on the Models page. To remove your login as well, write to [contact@coniferwealth.in](mailto:contact@coniferwealth.in).

## References

- Künsch, H. R. (1989). [The jackknife and the bootstrap for general stationary observations](https://doi.org/10.1214/aos/1176347265). *Annals of Statistics*, 17(3). The block method used here.
- Efron, B. (1979). [Bootstrap methods: another look at the jackknife](https://doi.org/10.1214/aos/1176344552). *Annals of Statistics*, 7(1). The original bootstrap.
- Politis, D. N. and Romano, J. P. (1994). [The stationary bootstrap](https://doi.org/10.1080/01621459.1994.10476870). *Journal of the American Statistical Association*, 89(428). A related method with blocks of varying length.
- Metropolis, N. and Ulam, S. (1949). [The Monte Carlo method](https://doi.org/10.1080/01621459.1949.10483310). *Journal of the American Statistical Association*, 44(247). Where the name comes from.
- Markowitz, H. (1952). [Portfolio selection](https://doi.org/10.1111/j.1540-6261.1952.tb01525.x). *Journal of Finance*, 7(1). Why it matters how holdings move together.
