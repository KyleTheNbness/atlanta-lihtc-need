# Atlanta LIHTC Need

Emory AI.DataLab, Fall 2026, Project #1: Identifying Low-Income Housing Need.

## Question

The LIHTC site-scoring tool tells us where a location would score well under Georgia DCA's Qualified Allocation Plan (QAP). It does not tell us where affordable housing is most *needed*, or where existing affordable units are about to be *lost*.

This project builds a measure of affordable housing need for the Atlanta Metro 11 counties and combines it with the LIHTC score to produce actionable recommendations for the affordable housing non-profit community.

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
