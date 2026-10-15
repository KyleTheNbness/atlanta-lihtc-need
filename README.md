# Atlanta LIHTC Need

Emory AI.DataLab, Fall 2026, Project #1: Identifying Low-Income Housing Need.

## Question

The LIHTC site-scoring tool tells us where a location would score well under Georgia DCA's Qualified Allocation Plan (QAP). It does not tell us where affordable housing is most *needed*, or where existing affordable units are about to be *lost*.

This project builds a measure of affordable housing need for the Atlanta Metro 11 counties and combines it with the LIHTC score to produce actionable recommendations for the affordable housing non-profit community.

## Progress

Scope so far is the City of Atlanta (Fulton County part): a risk-of-loss scorecard for existing
2–49 unit rental properties, and an open inventory of lower-cost, unsubsidized ("NOAH") rental
stock. `src/` has the full pipeline (data ingest → panel → event labels → features → model →
consequences). See [`docs/methodology.md`](docs/methodology.md) for what each piece measures,
what it does and doesn't show, and what's still open (notably: joining this with the LIHTC
site-score tool is designed but not yet built). [`docs/brief_for_partners.md`](docs/brief_for_partners.md)
is a draft one-pager for affordable-housing partners.

Combining this need measure with the Metro 11 LIHTC site score, and extending beyond Fulton
County, is the main work still ahead.

## Team

- Kyle
- _Teammate 2_
- _Teammate 3_

## Repository layout

```
data/
  raw/          original downloads (not edited by hand)
  processed/    cleaned / merged data produced by code
notebooks/      exploration and analysis notebooks
src/            reusable Python code
outputs/        figures and tables for the poster
poster/         poster drafts
docs/           notes, methodology, references
```

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Data sources

See [`data/README.md`](data/README.md).

## Deliverables

- Academic poster
- Open-source code base (this repo)
- Showcase: December 10, 2026

## License

MIT. See [`LICENSE`](LICENSE).
