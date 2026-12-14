# Cost to serve

An activity-based cost-to-serve engine. It takes a year of order lines and a
chart of activity cost pools, pushes every attributable pound of operating cost
onto the customer that caused it, and produces a customer-level P&L, a whale
curve, a margin bridge, and — the part most costing models skip — a sensitivity
analysis of the judgements the answer rests on.

**[Open the full interactive report →](out/report.html)** *(run `make report`,
or the two commands under [Quickstart](#quickstart), to generate it)*

---

## The finding

On the demo dataset — a £35.9M industrial distributor, 140 customers, 7,781
orders, nine activity pools totalling £6.7M:

> **£627k of profit is created and then given back.** Once activity costs follow
> the work that causes them, **77 of 140 customers (55%) sit below breakeven** —
> but they are only **11% of revenue**. This is a tail problem, not a
> key-account problem.

The reason it goes unnoticed is the number most businesses steer by:

> **Gross margin ranks customers at −0.70 rank correlation to their actual
> profit.** It is not a weak signal. It is close to an inverted one.

The long tail buys at list price — the best gross margins in the book — in tiny,
frequent, far-zone, expedited, heavily-returned orders that cost 62% of revenue
to serve. The national accounts buy at a punishing discount — the worst gross
margins — on pallets, to a city depot, and never call. Any P&L that stops at
gross margin gets the ranking backwards, and the sales incentive built on it
pays people to win the wrong accounts.

### Recommendation

| Segment | Accounts | Revenue | Net margin | Action |
|---|---:|---:|---:|---|
| Core | 54 | £31.3M | 7.6% | Protect. Hold discount discipline; they carry the business. |
| Grow | 9 | £0.7M | 4.2% | Grow volume without growing order frequency. |
| Fix | 2 | £1.7M | −0.7% | Operational fix, not an exit. Two accounts, real revenue. |
| Reprice | 75 | £2.2M | −27.4% | Change the order profile or move them to a distributor. |

**Reprice is not a discounting problem — and it is not an order-size problem
either.** Cost to serve is 61.9% of what those accounts pay. Breaking their
£1.13M of order-level cost down by activity puts **customer service first at
£381k (34%)** — more than one support contact per order at £125 a contact — and
expedite premiums second at £178k. A £300 minimum order value, the obvious first
idea, removes only £183k and forgoes £137k of revenue to do it. Self-service
ordering and expedite discipline are worth more and cost no revenue at all.

That distinction only shows up because the model separates order-level cost from
customer-sustaining cost. Pool them together and every lever looks bigger than
it is.

---

## The three charts

### Where the profit goes, and comes back

![Whale curve](docs/whale-curve.png)

A curve that climbs above 100% and falls back is the signature of value
destruction. The height of the peak is profit the business earns and then hands
back at the bottom of the list.

### What to do about it

![Lever sizing](docs/lever-sizing.png)

Order-level cost for the loss-making segment, by the activity that incurs it.
Only order-level pools appear: consolidating orders does not move account
management or credit exposure, and including them would oversell every lever on
the chart. The ranking is the work plan.

### What the answer actually depends on

![Tornado](docs/tornado.png)

Each assumption is moved across its plausible range on its own and the whole
model re-run. Two things fall out of this chart, and they are the reason it is
in the repo at all:

1. **The biggest swing is a driver choice, not a cost estimate.** Whether
   picking is driven by order lines, units or orders moves the headline by
   £369k — more than every pool-size estimate combined. Teams routinely spend
   weeks refining pool costs to the nearest thousand and never discuss the
   driver.
2. **The recommendation survives every corner.** Across all 14 single-assumption
   corners tested the figure stays between £411k and £878k. The direction never
   flips, so the work can proceed while the top assumption is being measured
   properly.

---

## Quickstart

No virtualenv needed beyond pandas and numpy.

```bash
make report          # generates the demo data, then builds out/report.html
```

Or without `make`, and without installing anything:

```bash
pip install pandas numpy
export PYTHONPATH=src
python3 data/generate_demo.py --out data              # synthetic demo dataset
python3 -m costtoserve.cli report --out out/report.html
```

Installing the package (`pip install -e .`) puts the same thing behind a `cts`
command.

Then open `out/report.html` — it is a single self-contained file with no CDN,
no network calls and no build step, so it survives being emailed, dropped on a
file share, or opened on a locked-down laptop.

Other commands:

```bash
cts summary                      # headline P&L, segments, the gross-vs-net check
cts rates                        # derived driver rates: what one of each thing costs
cts levers --segment Reprice     # order-level lever sizing and a minimum-order-value sweep
cts tornado --kpi net_profit     # re-point the sensitivity at any headline figure
cts export --out out/pnl.csv     # customer-level P&L for the client's own model
```

(Prefix with `PYTHONPATH=src python3 -m costtoserve.cli` if you did not install.)

Run the tests with `pytest` (43 tests, ~1s), including a hand-computed
three-customer fixture whose every figure can be checked on paper.

---

## How it works

Two-stage activity-based costing.

```
stage 1    P&L            ->  activity cost pools        (config/baseline.toml)
stage 2    pool           ->  customer, via a driver     (src/costtoserve/engine.py)
```

**Driver rates are derived, never assumed.** The rate is
`attributable pool cost ÷ total driver quantity`, so every attributable pound
lands on exactly one customer and the model ties to the general ledger by
construction. The engine asserts that reconciliation per pool and refuses to
produce a result if any pool drifts by more than a penny — a costing model that
does not tie out is not worth arguing about.

**The ABC cost hierarchy is enforced, not assumed.** Pools are declared at
`order` or `customer` level, and a pool configured at the wrong level raises at
load time rather than producing a plausible-looking wrong answer. Pushing a
customer-sustaining cost (account management, credit exposure) down onto orders
makes large orders look expensive for no operational reason, which is the single
most common way these models mislead.

**Unallocated cost is reported, never spread.** A pool can be declared partly
attributable (`attributable_share = 0.4`); the remainder sits in a visible block
below the customer P&L. Silently spreading fixed cost over cost objects is how
an allocation turns into a fiction.

Everything that is a judgement lives in `config/baseline.toml` with a stated
reason for its range, and everything in that file is swept by the sensitivity
run.

## Repo layout

```
config/baseline.toml        cost pools, drivers, segmentation, assumption ranges
data/generate_demo.py       synthetic demo dataset built from behavioural archetypes
src/costtoserve/
  drivers.py                the driver registry and the cost hierarchy
  config.py                 config loading + the override mechanism sensitivity needs
  engine.py                 the allocation itself, with the reconciliation assert
  metrics.py                whale curve, segments, bridge, deciles, KPI registry
  levers.py                 order-level lever sizing and the MOV sweep
  sensitivity.py            one-way sensitivity across every configured assumption
  charts.py / report.py     the self-contained HTML report
  cli.py                    cts summary | rates | levers | tornado | export | report
tests/                      43 tests, including a hand-computed fixture
writeup/                    the memo a client would actually receive
docs/                       figures used in this README
```

## Using your own data

Two CSVs. `orders.csv`:

| column | meaning |
|---|---|
| `order_id`, `customer_id` | keys |
| `revenue`, `cogs` | order value and standard cost |
| `order_lines`, `units` | pick and pack driver quantities |
| `weight_kg`, `delivery_zone` | freight drivers (`metro`/`regional`/`far`/`offshore`) |
| `expedited` | boolean |
| `support_contacts`, `returned_units` | service and returns drivers |

`customers.csv`: `customer_id`, `customer_name`, `sales_visits`,
`avg_days_overdue`. Any extra columns are carried through untouched.

Then edit the pool costs in `config/baseline.toml` to match the client's P&L.
New drivers are a function added to `REGISTRY` in `drivers.py` — about five
lines, and the level declaration is what keeps the hierarchy honest.

## What this deliberately does not do

- **It does not prove causation.** A driver is a defensible proxy for cause, not
  a measurement of it. The tornado exists because of this, not in spite of it.
- **It does not price fixed-capacity decisions.** Dropping a loss-making
  customer does not remove their allocated cost unless the capacity behind it is
  actually removed. The number this produces is the size of the prize, not the
  cash.
- **It is one period.** It says nothing about a customer who is unprofitable
  while being won, or seasonal cost that happens to land in-window.
- **It is not a pricing model.** It tells you which accounts do not pay for
  themselves; what to do about each is a commercial judgement, and the segment
  table is where that conversation starts.
- **Lever sizing is a ceiling, not a forecast.** "Customer service is worth
  £381k on this segment" is the size of the pool a change could address, not
  the saving a project will bank.

## Data

The demo dataset is synthetic, generated by `data/generate_demo.py` from
behavioural archetypes. No real company data is in this repository.
