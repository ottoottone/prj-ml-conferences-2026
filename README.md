# AI & ML Conferences 2026 — ICLR, CVPR, ACL, ICML & NeurIPS Institutional Contributions

Interactive explorer and reproducible data pipeline for all **27,164 published proceedings papers** (160,627 author-slots) across **ICLR 2026**, **CVPR 2026**, **ACL 2026**, **ICML 2026**, and **NeurIPS 2026**.

**Live Webpage (GitHub Pages):** https://ottoottone.github.io/prj-ml-conferences-2026/

## Methodology
- **Sources**: Official 2026 conference schedules & proceedings (`iclr.cc`, `icml.cc`, `neurips.cc`, `cvpr.thecvf.com`, `2026.aclweb.org/program/accepted_papers/`, ACL Anthology) enriched with OpenAlex (`S4306417987` for CVPR 2026, `S4306420508` for ACL 2026), deduplicated across Oral+Poster duplicate entries and restricted to official proceedings tracks.
- **Affiliation Normalization & Metadata**: All 11,560 unique raw affiliation strings were cleaned, split across multi-affiliation delimiters, and mapped against **ROR v2.17** plus curated ML institution/corporate-lab disambiguation rules, enriching 92.1% of author-slots with country, ISO-2 code, EU-27 membership, continent, city, institution type, and ROR ID.
- **Fractional Author Credit**:
  - Authors with $k$ distinct canonical affiliations are split equally ($1/k$ per affiliation; e.g., $0.5$ for 2, $0.333$ for 3).
  - For each paper $p$ with $N_p$ authors, institution $i$'s contribution is $\frac{\sum_{a \in p} w_{a,i}}{N_p}$, guaranteeing every paper sums to exactly $1.0$.
  - Summing across papers gives each institution's **Fractional Paper Contribution**.

## Web Explorer Features
- Filter all **6,528 canonical institutions** by **Country**, **EU-27**, **All Europe / Non-EU Europe**, **Continent**, **Institution Type**, **Conference**, **Track**, **Decision Tier** (Oral / Spotlight / Poster), and **Min Fractional Papers**.
- **Countries & EU-27 View** with a toggle to group all 27 EU member states into a single bloc for direct comparison with China, the United States, South Korea, UK, etc.
- Click any institution to inspect its exact conference/track/tier breakdown, top research areas, and merged raw affiliation aliases.
- One-click **Export Filtered CSV** plus direct download links for the full summary CSVs.

## Repository Structure
- `docs/` — Static GitHub Pages site (`index.html`, `styles.css`, `app.js`, compact `data/data_2026.json`, `data/details_2026.json`, and downloadable CSV summaries).
- `src/ror_and_rules.py` — Affiliation splitter, ROR v2.17 matcher, and curated canonicalization rules.
- `src/build_database.py` — End-to-end pandas + SQLite pipeline.
- `src/export_web_data.py` — Generates the static JSON dataset for GitHub Pages from the SQLite database.
