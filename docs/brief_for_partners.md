# Atlanta is losing its cheap rentals mostly while the buildings still stand
*Draft one-page brief — Kyle, Emory AI.DataLab (Fall 2026). Open data, open code.*

**What we measured (City of Atlanta, Fulton County part)**
- Inflation-adjusted, renter units under $1,000/month (2021 $) fell by about **5,500 (±2,900)** between the
  ACS 2017–21 and 2020–24 samples — roughly **1,800 a year** — while renter households grew by ~5,000.
- Demolition or conversion of lower-cost 2–49 unit buildings removed about **380 units a year** (2019–24,
  county parcel records). When they go, the replacement is worth **~7.7× more per unit**
  ($41,900 → $320,600 median assessed value).
- LIHTC placed **~670 new low-income units a year** in service (2020–24, HUD), plus 1,063 acquisition/rehab units.
- → Demolition is about one-fifth of the loss. **Most cheap units are lost to rent resets in standing buildings**,
  which is exactly what acquisition-with-covenants preservation prevents.

**What we built**
- An **open inventory of lower-cost, unsubsidized rental properties with 5+ units**: 422 properties,
  18,581 units, with flags for recent sale to a company (71 since 2023), owner type, years held,
  and proximity to MARTA rail / the BeltLine.
- A short **outreach list** of long-held, family-owned small buildings (42 properties) for small-landlord programs.
- Reproducible code that refreshes from Fulton County's annual parcel roll.

**What we did not find**
- Public data cannot reliably predict which building sells next (AUC ≈ 0.58); we do not claim to.
- We could not detect a neighbourhood-level rent spillover from demolitions.

**Questions for you**
1. How do you currently find preservation candidates? Would this inventory save you time?
2. Which filters matter most to you (size, location, recent sale, condition, owner type)?
3. Is there data you use (e.g., rents, condition) that would make the list more useful?

*Caveats: assessed values, not rents; ACS margins are wide and survey years overlap; Fulton part of the city only.*
