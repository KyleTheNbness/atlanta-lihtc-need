# Methodology

This summarizes Steps 1–7 (see `docs/step*.md` for full detail and `docs/代码导读.md` for a
code-level walkthrough) into one reference: what "need" means here, how it could combine with
the LIHTC site-score tool, and what we recommend to partners and to ourselves.

## Need measure

We did not find one number that captures "need." We built two complementary, property-level
measures for the City of Atlanta (Fulton County part), and report them honestly as separate
things rather than blending them into a single index.

### 1. Risk of future loss (Step 4–5)
A logistic scorecard that ranks existing 2–49 unit rental properties by probability of
**structural loss** (demolished, rebuilt as single-family, merged into a larger development, or
reduced in units) over the next ~4 years.

- **Universe:** non-exempt, 2–49 unit parcels with improvements, City of Atlanta (Fulton).
  Same-owner/same-neighborhood parcel clusters (3+ lots) are collapsed into one *property*
  before scoring, to avoid one redevelopment dominating the result (see Step 5, Chappell Rd case).
- **Label:** `loss_structural` — defined identically in train (2017→2021) and test
  (2021→2025) windows, without using permits (permits only validate the 2019+ period;
  see Step 3).
- **Features** (all scale-free — percentiles, shares, growth rates, distances — to survive
  the ~70% rise in dollar values per unit between windows): value-per-unit percentile within
  size class, improvement-value percentile, recent owner change, company ownership, size
  class, distance to nearest MARTA rail station, within ½ mile of the BeltLine.
- **Scorecard coefficients** (standardized; + = higher risk): 2–4 units +0.97 · recent owner
  change +0.15 · within ½ mile BeltLine +0.15 · company owner +0.08 · farther from MARTA −0.09
  · higher value percentile −0.37 · 5–19 units −0.28 · 20+ units −0.70.
- **Performance:** AUC 0.62 (random = 0.5, "cheapest first" baseline = 0.60). Ranking by
  *expected units lost* (risk × units), the top 100 properties (19% of stock) would have
  captured 44% of units actually lost in the test window — about 2.6× better than random.
- **Honest limit:** this ranks, it does not predict precisely. Within the 5–19 unit segment
  alone the model is no better than chance (Step 5).
- **Output:** `data/processed/risk_scores_2025.csv.gz` — today's properties scored for
  ~2025–2029 risk.

### 2. Current inventory of lower-cost, unsubsidized stock (Step 7)
A point-in-time (2025) list of properties that *are* affordable today and could be preserved,
rather than predicted to be lost.

- **Filters:** value per unit ≤ median of its size class ("lower-cost," a relative-value proxy
  for rent — we have no building-level rent data), no HUD LIHTC or HUD-assisted subsidy on the
  parcel, institutional owners removed, 5+ units, City of Atlanta (Fulton).
- **422 properties, 18,581 units.** Flagged by: recent (2023–25) sale to a company, owner type
  (company / individual-family-trust), years held, value percentile, proximity to MARTA/BeltLine.
- We tried and **rejected** predicting *which* property sells next (Step 7): a logistic model
  scored AUC 0.58 against a "cheapest first" baseline of 0.59 — no better than the naive rule.
  Public parcel data do not carry what actually drives a sale (owner debt, operating losses,
  broker contact). We deliver the transparent, filterable inventory instead of a sale-probability
  claim.

### Data sources
| Source | Used for |
|---|---|
| Fulton County annual tax parcels, 2015–2025 (ArcGIS) | panel, size/value/owner, NOAH proxy, loss labels |
| City of Atlanta building permits 2019–2024 (Accela) | validating value jumps as real renovation/demolition |
| MARTA rail stations, BeltLine corridor (geo) | location features |
| ACS 5-year, table B25063/B25064 (2017–21, 2020–24) | citywide cheap-rental counts, rent context (Step 6b) |
| HUD LIHTC public database (GA rows) | excluding subsidized parcels from the NOAH proxy; LIHTC inflow rate (Step 6b) |
| CPI-U | inflation-adjusting the ACS rent threshold across survey windows |

Not yet integrated (see `data/README.md`): NHPD (other subsidy programs, for a more complete
subsidy exclusion than HUD LIHTC alone), HUD CHAS (cost burden by tract), building-level rent or
condition data of any kind.

## Combining need with the LIHTC site score

The course's QAP site-score tool (sitelineLIHTC) answers "would a *new* LIHTC project here score
well under DCA's Qualified Allocation Plan." Our two measures above answer a different question —
"is there affordable housing here today, and is it at risk" — and the project's premise (README)
is that partners need both views together.

**Current state: not automated.** We have not written code that spatially joins our property-level
outputs to the site-score tool's output; both are point data (lat/long), so the join itself is
straightforward (nearest-site or within-radius match), but it has not been built or validated.

**Planned approach (not yet implemented):**
1. Take the site-score tool's scored locations (or score arbitrary candidate parcels/addresses
   using the tool).
2. For each scored location, attach from our outputs: whether it falls within a tract with
   above-median structural-loss rate (Step 4 neighbourhood features), count of NOAH-inventory
   units within a given radius (Step 7), and the risk score of the nearest existing property
   (Step 5) if the candidate site is itself an existing building being considered for
   acquisition rather than ground-up development.
3. Present as a simple quadrant: high QAP score & high need vs. high QAP score & low need vs.
   low QAP score & high need (a case for *preservation* funding instead of new LIHTC) vs. neither.

This is the clearest unbuilt piece of the project and the natural "Step 8" if time allows before
the poster is finalized — see Recommendations below.

## Recommendations

### For partners (full draft: `docs/brief_for_partners.md`)
- **Preservation, not just anti-demolition.** Only ~20% of the real decline in sub-$1,000 rentals
  is explained by demolition/rebuild (~380 units/yr vs. ~1,800 units/yr overall, Step 6b). Most
  loss happens while buildings still stand, through rent resets — which is exactly what
  acquisition-with-covenants preservation targets, and what a risk ranking or a sale-to-company
  flag can give an early warning for.
- **Two different lists for two different partners.** The 20+ unit segment of the NOAH inventory
  (concentrated, company-owned, where most units sit) suits institutional preservation funders
  (Invest Atlanta HOB Multifamily Preservation, CFGA GoATL/TogetherATL). The small, long-held,
  individually owned segment (the 42-property outreach list) suits small-landlord or land-trust
  programs (ANDP, Atlanta Land Trust).
- **Do not oversell precision.** Be upfront in every partner conversation that (a) we cannot
  predict which specific building sells next better than ranking by cheapness, and (b) a
  neighbourhood-level rent spillover from demolitions is not detectable in this data. The value
  is in surfacing a filterable, reproducible inventory and a *relative* risk ranking, not a
  precise forecast.
- **Owner names are sensitive.** Individual/family owner names in the inventory and outreach
  list should be shared privately with partners, not published (Step 7 caveat).

### For the project (open items before the poster)
1. Decide whether to build the QAP-score join (above) or scope it out explicitly as future work
   on the poster.
2. If time allows, bring in NHPD to catch subsidized properties HUD LIHTC alone misses, and HUD
   CHAS for a tract-level cost-burden layer to strengthen the Step 6b neighbourhood story.
3. Fill in the poster (`poster/` is currently empty) using the Step 5 scorecard, the Step 6
   "7.7× replacement value" headline, and the Step 6b three-way split (demolition vs. rent
   resets vs. LIHTC inflow) as the three visual anchors.
4. Re-run the whole pipeline end-to-end from a clean checkout (`docs/代码导读.md` lists the
   script order) before the showcase, to confirm reproducibility claims hold.
