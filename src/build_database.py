"""
End-to-end pipeline for ICML, ICLR, and NeurIPS 2026 published papers:
  1. Ingest and deduplicate published 2026 conference proceedings papers.
  2. Extract authors & raw affiliations into structured pandas DataFrames.
  3. Parse, normalize, and deduplicate institutional affiliations (with ROR v2.17
     + curated metadata including country, country_code, continent, city, type).
  4. Merge canonical institutions back into the author DataFrame and split
     multi-affiliation authors equally (1 / k per distinct affiliation).
  5. Compute per-paper author counts, per-(paper, institution) weighted author
     counts and author fractions, and institution/country contribution statistics
     via pandas groupby.
  6. Persist everything to SQLite (ml_conferences_2026.db) and CSV tables.
"""
import glob
import json
import os
import re
import sqlite3
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd

from src.ror_and_rules import AffiliationResolver, RORIndex, basic_clean

ROOT = Path("/home/opc/ml_conferences_2026")
RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "data" / "processed"
DB_PATH = OUT_DIR / "ml_conferences_2026.db"

CONFERENCES_META = [
    {
        "conference_id": "ICLR_2026",
        "conference_name": "ICLR",
        "full_name": "International Conference on Learning Representations",
        "year": 2026,
        "location_city": "Rio de Janeiro",
        "location_country": "Brazil",
        "start_date": "2026-04-23",
        "end_date": "2026-04-27",
        "website_url": "https://iclr.cc/Conferences/2026",
        "source_json_url": "https://iclr.cc/static/virtual/data/iclr-2026-orals-posters.json",
        "raw_file": str(RAW_DIR / "iclr_2026.json"),
    },
    {
        "conference_id": "ICML_2026",
        "conference_name": "ICML",
        "full_name": "International Conference on Machine Learning",
        "year": 2026,
        "location_city": "Seoul",
        "location_country": "South Korea",
        "start_date": "2026-07-06",
        "end_date": "2026-07-11",
        "website_url": "https://icml.cc/Conferences/2026",
        "source_json_url": "https://icml.cc/static/virtual/data/icml-2026-orals-posters.json",
        "raw_file": str(RAW_DIR / "icml_2026.json"),
    },
    {
        "conference_id": "NeurIPS_2026",
        "conference_name": "NeurIPS",
        "full_name": "Conference on Neural Information Processing Systems",
        "year": 2026,
        "location_city": "Sydney (with satellite sites in Atlanta and Paris)",
        "location_country": "Australia",
        "start_date": "2026-12-06",
        "end_date": "2026-12-13",
        "website_url": "https://neurips.cc/Conferences/2026",
        "source_json_url": "https://neurips.cc/static/virtual/data/neurips-2026-orals-posters.json",
        "raw_file": str(RAW_DIR / "neurips_2026.json"),
    },
]

# Official published conference proceedings tracks (excluding journal-to-conference reprints,
# blogposts, outreach showcases, and schedule header placeholders).
PROCEEDINGS_TRACK_MAP = {
    "https://openreview.net/group?id=ICLR.cc/2026/Conference": "Main Conference",
    "https://openreview.net/group?id=ICML.cc/2026/Conference": "Main Conference",
    "https://openreview.net/group?id=ICML.cc/2026/Position_Paper_Track": "Position Paper Track",
    "https://openreview.net/group?id=NeurIPS.cc/2026/Conference": "Main Conference",
    "https://openreview.net/group?id=NeurIPS.cc/2026/Evaluations_and_Datasets_Track": "Evaluations & Datasets Track",
    "https://openreview.net/group?id=NeurIPS.cc/2026/Position_Paper_Track": "Position Paper Track",
}


def extract_openreview_id(paper_url: str):
    if not paper_url or "openreview.net/forum" not in paper_url:
        return None
    qs = parse_qs(urlparse(paper_url).query)
    fid = (qs.get("id") or [None])[0]
    if fid and fid.startswith("2026-Oral--"):
        return None
    return fid


def normalize_decision_tier(decision: str, has_oral: bool) -> str:
    d = (decision or "").lower()
    if "oral" in d or has_oral:
        return "Oral"
    if "spotlight" in d:
        return "Spotlight"
    return "Poster"


def ingest_papers():
    """Load and deduplicate published 2026 proceedings papers across ICLR, ICML, NeurIPS."""
    paper_rows = []
    author_rows = []
    excluded_counts = {}

    for cmeta in CONFERENCES_META:
        conf_id = cmeta["conference_id"]
        conf_name = cmeta["conference_name"]
        with open(cmeta["raw_file"], "r", encoding="utf-8") as f:
            raw_items = json.load(f)["results"]

        # Group by (sourceurl, normalized_title) to cleanly merge Oral + Poster entries for the same paper
        grouped = {}
        excl = 0
        for item in raw_items:
            src = item.get("sourceurl")
            if src not in PROCEEDINGS_TRACK_MAP:
                excl += 1
                continue
            authors = item.get("authors") or []
            if not authors:
                excl += 1
                continue
            title_clean = basic_clean(item.get("name") or "")
            tkey = (src, re.sub(r"\s+", " ", title_clean.lower()))
            grouped.setdefault(tkey, []).append(item)
        excluded_counts[conf_name] = excl

        for (src, _), items in grouped.items():
            # Prefer real OpenReview URL (non-synthetic) and richest author list
            items_sorted = sorted(
                items,
                key=lambda x: (
                    0 if extract_openreview_id(x.get("paper_url")) else 1,
                    0 if x.get("eventtype") == "Poster" else 1,
                    -len(x.get("authors") or []),
                ),
            )
            primary = items_sorted[0]
            has_oral = any(x.get("eventtype") == "Oral" for x in items)
            has_poster = any(x.get("eventtype") == "Poster" for x in items)

            # Pick best decision / url / topic / session across merged entries
            decision = next((x.get("decision") for x in items if x.get("decision")), None)
            paper_url = next((x.get("paper_url") for x in items_sorted if extract_openreview_id(x.get("paper_url"))), primary.get("paper_url"))
            openreview_id = extract_openreview_id(paper_url)
            topic = next((basic_clean(x.get("topic")) for x in items if x.get("topic")), None)
            primary_area = topic.split("->")[0].strip() if topic and "->" in topic else topic
            keywords = primary.get("keywords") or []
            sessions = sorted(set(basic_clean(x.get("session")) for x in items if x.get("session")))

            paper_id = f"{conf_id}_{primary['id']}"
            authors = primary.get("authors") or []
            track = PROCEEDINGS_TRACK_MAP[src]

            paper_rows.append({
                "paper_id": paper_id,
                "conference_id": conf_id,
                "conference": conf_name,
                "year": 2026,
                "track": track,
                "title": basic_clean(primary.get("name") or ""),
                "decision": decision,
                "decision_tier": normalize_decision_tier(decision, has_oral),
                "has_oral": int(has_oral),
                "has_poster": int(has_poster),
                "topic": topic,
                "primary_area": primary_area,
                "keywords": json.dumps(keywords, ensure_ascii=False),
                "paper_url": paper_url,
                "openreview_id": openreview_id,
                "virtualsite_url": primary.get("virtualsite_url"),
                "session": " | ".join(sessions) if sessions else None,
                "source_url": src,
                "source_event_id": primary["id"],
                "num_authors": len(authors),
            })

            for pos, auth in enumerate(authors, start=1):
                author_rows.append({
                    "paper_id": paper_id,
                    "conference": conf_name,
                    "track": track,
                    "author_position": pos,
                    "author_source_id": auth.get("id"),
                    "author_name": basic_clean(auth.get("fullname") or ""),
                    "raw_affiliation": basic_clean(auth.get("institution") or ""),
                })

    papers_df = pd.DataFrame(paper_rows)
    authors_df = pd.DataFrame(author_rows)
    authors_df.insert(0, "paper_author_id", range(1, len(authors_df) + 1))

    print("Excluded non-proceedings / placeholder rows:", excluded_counts)
    print("Ingested deduplicated papers by conference & track:")
    print(papers_df.groupby(["conference", "track"]).size().to_string())
    return papers_df, authors_df


def resolve_affiliations(authors_df: pd.DataFrame):
    """Extract unique raw affiliations, deduplicate/canonicalize with ROR, and merge back."""
    ror_json_path = glob.glob(str(RAW_DIR / "ror" / "*.json"))[0]
    t0 = time.time()
    ror = RORIndex(ror_json_path)
    resolver = AffiliationResolver(ror)
    print(f"Loaded ROR v2.17 index ({len(ror.by_id)} active orgs) in {time.time()-t0:.1f}s")

    unique_raws = authors_df["raw_affiliation"].unique().tolist()
    print(f"Resolving {len(unique_raws)} unique raw affiliation strings...")
    t1 = time.time()

    # Build canonical institution registry and raw -> canonical mapping
    inst_registry = {}  # canonical_name -> dict
    raw_to_insts = {}   # raw_affiliation -> list of (extracted_fragment, canonical_name, match_method)

    for raw_s in unique_raws:
        resolved = resolver.parse_and_resolve(raw_s)
        entries = []
        for frag, cname, meta, method in resolved:
            if cname not in inst_registry:
                is_known = 0 if cname == "Unknown / Unaffiliated" else 1
                inst_registry[cname] = {
                    "canonical_name": cname,
                    "ror_id": meta.get("ror_id"),
                    "country": meta.get("country"),
                    "country_code": meta.get("country_code"),
                    "continent": meta.get("continent"),
                    "city": meta.get("city"),
                    "institution_type": meta.get("institution_type") or "other",
                    "is_known_affiliation": is_known,
                    "match_source": method,
                    "website": meta.get("website"),
                }
            entries.append((frag, cname, method))
        raw_to_insts[raw_s] = entries

    print(f"Resolved into {len(inst_registry)} unique canonical institutions in {time.time()-t1:.1f}s")

    # Assign stable integer institution_id sorted alphabetically
    inst_list = sorted(inst_registry.values(), key=lambda x: x["canonical_name"])
    for idx, rec in enumerate(inst_list, start=1):
        rec["institution_id"] = idx
    institutions_df = pd.DataFrame(inst_list)[
        [
            "institution_id", "canonical_name", "ror_id", "country", "country_code",
            "continent", "city", "institution_type", "is_known_affiliation", "match_source", "website",
        ]
    ]
    cname_to_id = dict(zip(institutions_df["canonical_name"], institutions_df["institution_id"]))

    # Audit table: raw_affiliation -> extracted_fragment -> canonical institution
    mapping_rows = []
    for raw_s, entries in raw_to_insts.items():
        for frag, cname, method in entries:
            mapping_rows.append({
                "raw_affiliation": raw_s,
                "extracted_fragment": frag,
                "institution_id": cname_to_id[cname],
                "canonical_name": cname,
                "match_method": method,
            })
    mapping_df = pd.DataFrame(mapping_rows)

    # Merge back into authors DataFrame and explode to paper_author_affiliations
    # Count deduplicated canonical affiliations per raw string
    raw_num_affs = {raw_s: len(entries) for raw_s, entries in raw_to_insts.items()}
    authors_df = authors_df.copy()
    authors_df["num_affiliations"] = authors_df["raw_affiliation"].map(raw_num_affs).astype(int)
    authors_df["weight_per_affiliation"] = 1.0 / authors_df["num_affiliations"]

    # Build bridge table via pandas merge on raw_affiliation
    raw_bridge = pd.DataFrame([
        {"raw_affiliation": raw_s, "institution_id": cname_to_id[cname]}
        for raw_s, entries in raw_to_insts.items()
        for (_, cname, _) in entries
    ])
    paa_df = authors_df[
        ["paper_author_id", "paper_id", "conference", "track", "raw_affiliation", "num_affiliations", "weight_per_affiliation"]
    ].merge(raw_bridge, on="raw_affiliation", how="left")
    paa_df = paa_df.rename(columns={"weight_per_affiliation": "author_affiliation_weight"})
    paa_df = paa_df.drop(columns=["raw_affiliation"])

    return institutions_df, mapping_df, authors_df, paa_df


def compute_contributions(papers_df, institutions_df, authors_df, paa_df):
    """
    Compute:
      - paper_num_authors and paper_contribution_fraction on paa_df
      - paper_institution_contributions via pandas groupby(paper_id, institution_id)
      - institution_stats_overall & institution_stats_by_conference
      - country_stats_overall & country_stats_by_conference
    """
    paper_meta = papers_df[["paper_id", "num_authors", "decision_tier"]].rename(
        columns={"num_authors": "paper_num_authors"}
    )
    paa_df = paa_df.merge(paper_meta, on="paper_id", how="left")
    paa_df["paper_contribution_fraction"] = paa_df["author_affiliation_weight"] / paa_df["paper_num_authors"]

    # Enrich papers_df with num_affiliated_authors & num_distinct_institutions
    known_inst_ids = set(institutions_df.loc[institutions_df["is_known_affiliation"] == 1, "institution_id"])
    paa_known = paa_df[paa_df["institution_id"].isin(known_inst_ids)]
    aff_auth_per_paper = paa_known.groupby("paper_id")["paper_author_id"].nunique().rename("num_affiliated_authors")
    dist_inst_per_paper = paa_known.groupby("paper_id")["institution_id"].nunique().rename("num_distinct_institutions")

    papers_df = papers_df.merge(aff_auth_per_paper, on="paper_id", how="left")
    papers_df = papers_df.merge(dist_inst_per_paper, on="paper_id", how="left")
    papers_df["num_affiliated_authors"] = papers_df["num_affiliated_authors"].fillna(0).astype(int)
    papers_df["num_distinct_institutions"] = papers_df["num_distinct_institutions"].fillna(0).astype(int)

    # Per (paper_id, institution_id) contribution table using pandas groupby
    pic_df = (
        paa_df.groupby(["paper_id", "conference", "track", "decision_tier", "institution_id", "paper_num_authors"], as_index=False)
        .agg(
            weighted_author_count=("author_affiliation_weight", "sum"),
            author_fraction=("paper_contribution_fraction", "sum"),
            raw_author_mentions=("paper_author_id", "nunique"),
        )
    )

    # Sanity assertions (exact mathematical conservation!)
    paper_frac_sums = pic_df.groupby("paper_id")["author_fraction"].sum()
    max_frac_err = (paper_frac_sums - 1.0).abs().max()
    assert max_frac_err < 1e-9, f"Paper author_fraction sum error: {max_frac_err}"
    assert len(paper_frac_sums) == len(papers_df), "Paper count mismatch!"

    total_weighted_authors = pic_df["weighted_author_count"].sum()
    assert abs(total_weighted_authors - len(authors_df)) < 1e-6, "Total weighted authors mismatch!"
    total_frac_papers = pic_df["author_fraction"].sum()
    assert abs(total_frac_papers - len(papers_df)) < 1e-6, "Total fractional papers mismatch!"
    print(f"Math integrity verified: {len(papers_df)} papers == {total_frac_papers:.6f} fractional papers; "
          f"{len(authors_df)} author slots == {total_weighted_authors:.6f} weighted author slots; max paper err={max_frac_err:.2e}")

    # Institution stats OVERALL
    inst_overall = (
        pic_df.groupby("institution_id", as_index=False)
        .agg(
            fractional_paper_contribution=("author_fraction", "sum"),
            weighted_author_count=("weighted_author_count", "sum"),
            paper_count_any_author=("paper_id", "nunique"),
            avg_author_fraction_when_present=("author_fraction", "mean"),
        )
    )
    # Conference-specific fractional paper columns
    conf_pivot = (
        pic_df.pivot_table(index="institution_id", columns="conference", values="author_fraction", aggfunc="sum", fill_value=0.0)
        .rename(columns={
            "ICLR": "iclr_fractional_papers",
            "ICML": "icml_fractional_papers",
            "NeurIPS": "neurips_fractional_papers",
        })
        .reset_index()
    )
    # Oral & Spotlight fractional papers
    tier_pivot = (
        pic_df.pivot_table(index="institution_id", columns="decision_tier", values="author_fraction", aggfunc="sum", fill_value=0.0)
        .rename(columns={
            "Oral": "oral_fractional_papers",
            "Spotlight": "spotlight_fractional_papers",
            "Poster": "poster_fractional_papers",
        })
        .reset_index()
    )
    inst_overall = (
        inst_overall
        .merge(conf_pivot, on="institution_id", how="left")
        .merge(tier_pivot, on="institution_id", how="left")
        .merge(institutions_df, on="institution_id", how="left")
        .sort_values("fractional_paper_contribution", ascending=False)
        .reset_index(drop=True)
    )
    # Reorder columns cleanly
    inst_overall = inst_overall[
        [
            "institution_id", "canonical_name", "country", "country_code", "continent", "city",
            "institution_type", "is_known_affiliation", "ror_id",
            "fractional_paper_contribution", "iclr_fractional_papers", "icml_fractional_papers", "neurips_fractional_papers",
            "weighted_author_count", "paper_count_any_author", "avg_author_fraction_when_present",
            "oral_fractional_papers", "spotlight_fractional_papers", "poster_fractional_papers",
        ]
    ]

    # Institution stats BY CONFERENCE
    inst_by_conf = (
        pic_df.groupby(["conference", "institution_id"], as_index=False)
        .agg(
            fractional_paper_contribution=("author_fraction", "sum"),
            weighted_author_count=("weighted_author_count", "sum"),
            paper_count_any_author=("paper_id", "nunique"),
            avg_author_fraction_when_present=("author_fraction", "mean"),
        )
        .merge(
            institutions_df[["institution_id", "canonical_name", "country", "country_code", "continent", "institution_type", "is_known_affiliation", "ror_id"]],
            on="institution_id",
            how="left",
        )
        .sort_values(["conference", "fractional_paper_contribution"], ascending=[True, False])
        .reset_index(drop=True)
    )

    # Country stats OVERALL & BY CONFERENCE (joining institution country)
    pic_geo = pic_df.merge(
        institutions_df[["institution_id", "country", "country_code", "continent", "institution_type", "is_known_affiliation"]],
        on="institution_id",
        how="left",
    )
    pic_geo["country_label"] = pic_geo["country"].fillna("Unknown / Unmatched")
    pic_geo["country_code_label"] = pic_geo["country_code"].fillna("XX")
    pic_geo["continent_label"] = pic_geo["continent"].fillna("Unknown")

    country_overall = (
        pic_geo.groupby(["country_label", "country_code_label", "continent_label"], as_index=False)
        .agg(
            fractional_paper_contribution=("author_fraction", "sum"),
            weighted_author_count=("weighted_author_count", "sum"),
            paper_count_any_author=("paper_id", "nunique"),
            num_institutions=("institution_id", "nunique"),
        )
        .rename(columns={"country_label": "country", "country_code_label": "country_code", "continent_label": "continent"})
        .sort_values("fractional_paper_contribution", ascending=False)
        .reset_index(drop=True)
    )
    country_conf_piv = (
        pic_geo.pivot_table(index="country_label", columns="conference", values="author_fraction", aggfunc="sum", fill_value=0.0)
        .rename(columns={"ICLR": "iclr_fractional_papers", "ICML": "icml_fractional_papers", "NeurIPS": "neurips_fractional_papers"})
        .reset_index()
        .rename(columns={"country_label": "country"})
    )
    country_overall = country_overall.merge(country_conf_piv, on="country", how="left")
    country_overall["share_of_all_papers_pct"] = 100.0 * country_overall["fractional_paper_contribution"] / len(papers_df)

    country_by_conf = (
        pic_geo.groupby(["conference", "country_label", "country_code_label", "continent_label"], as_index=False)
        .agg(
            fractional_paper_contribution=("author_fraction", "sum"),
            weighted_author_count=("weighted_author_count", "sum"),
            paper_count_any_author=("paper_id", "nunique"),
            num_institutions=("institution_id", "nunique"),
        )
        .rename(columns={"country_label": "country", "country_code_label": "country_code", "continent_label": "continent"})
        .sort_values(["conference", "fractional_paper_contribution"], ascending=[True, False])
        .reset_index(drop=True)
    )

    return papers_df, paa_df, pic_df, inst_overall, inst_by_conf, country_overall, country_by_conf


def save_outputs(conferences_df, papers_df, institutions_df, mapping_df, authors_df, paa_df, pic_df,
                 inst_overall, inst_by_conf, country_overall, country_by_conf):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")

    # Write tables
    tables = {
        "conferences": conferences_df,
        "papers": papers_df,
        "institutions": institutions_df,
        "affiliation_mapping": mapping_df,
        "paper_authors": authors_df,
        "paper_author_affiliations": paa_df,
        "paper_institution_contributions": pic_df,
        "institution_stats_overall": inst_overall,
        "institution_stats_by_conference": inst_by_conf,
        "country_stats_overall": country_overall,
        "country_stats_by_conference": country_by_conf,
    }
    for name, df in tables.items():
        df.to_sql(name, conn, if_exists="replace", index=False)
        df.to_csv(OUT_DIR / f"{name}.csv", index=False)

    # Create helpful SQLite indexes for fast future analytical queries
    indexes = [
        "CREATE UNIQUE INDEX idx_conferences_pk ON conferences(conference_id);",
        "CREATE UNIQUE INDEX idx_papers_pk ON papers(paper_id);",
        "CREATE INDEX idx_papers_conf_track ON papers(conference, track, decision_tier);",
        "CREATE INDEX idx_papers_area ON papers(primary_area);",
        "CREATE UNIQUE INDEX idx_institutions_pk ON institutions(institution_id);",
        "CREATE INDEX idx_institutions_country ON institutions(country_code, institution_type);",
        "CREATE INDEX idx_mapping_raw ON affiliation_mapping(raw_affiliation);",
        "CREATE UNIQUE INDEX idx_pa_pk ON paper_authors(paper_author_id);",
        "CREATE INDEX idx_pa_paper ON paper_authors(paper_id);",
        "CREATE INDEX idx_paa_paper ON paper_author_affiliations(paper_id);",
        "CREATE INDEX idx_paa_inst ON paper_author_affiliations(institution_id);",
        "CREATE INDEX idx_pic_paper ON paper_institution_contributions(paper_id);",
        "CREATE INDEX idx_pic_inst_conf ON paper_institution_contributions(institution_id, conference);",
    ]
    for sql in indexes:
        conn.execute(sql)
    conn.commit()
    conn.close()
    print(f"Saved SQLite DB ({DB_PATH.stat().st_size / 1e6:.1f} MB) and {len(tables)} CSV tables to {OUT_DIR}")


def main():
    t_start = time.time()
    conferences_df = pd.DataFrame([{k: v for k, v in c.items() if k != "raw_file"} for c in CONFERENCES_META])
    papers_df, authors_df = ingest_papers()
    institutions_df, mapping_df, authors_df, paa_df = resolve_affiliations(authors_df)
    papers_df, paa_df, pic_df, inst_overall, inst_by_conf, country_overall, country_by_conf = compute_contributions(
        papers_df, institutions_df, authors_df, paa_df
    )
    save_outputs(
        conferences_df, papers_df, institutions_df, mapping_df, authors_df, paa_df, pic_df,
        inst_overall, inst_by_conf, country_overall, country_by_conf,
    )

    # Print comprehensive summary
    known_inst = inst_overall[inst_overall["is_known_affiliation"] == 1]
    country_matched = inst_overall[inst_overall["country"].notna()]["weighted_author_count"].sum()
    total_w = inst_overall["weighted_author_count"].sum()
    print(f"\n=== PIPELINE COMPLETE in {time.time()-t_start:.1f}s ===")
    print(f"Total published 2026 papers: {len(papers_df):,}")
    print(f"Total author-slots: {len(authors_df):,} (avg {len(authors_df)/len(papers_df):.2f} authors/paper)")
    print(f"Multi-affiliation author-slots: {(authors_df['num_affiliations'] > 1).sum():,} ({100*(authors_df['num_affiliations'] > 1).mean():.2f}%)")
    print(f"Unique canonical institutions: {len(institutions_df):,}")
    print(f"Author-slots with resolved country metadata: {country_matched:,.1f} / {total_w:,.1f} ({100*country_matched/total_w:.2f}%)")

    print("\n--- TOP 30 INSTITUTIONS BY FRACTIONAL PAPER CONTRIBUTION (ICLR + ICML + NeurIPS 2026) ---")
    cols = ["canonical_name", "country_code", "institution_type", "fractional_paper_contribution",
            "iclr_fractional_papers", "icml_fractional_papers", "neurips_fractional_papers",
            "weighted_author_count", "paper_count_any_author"]
    print(known_inst[cols].head(30).to_string(index=False, float_format=lambda x: f"{x:.2f}"))

    print("\n--- TOP 15 COUNTRIES BY FRACTIONAL PAPER CONTRIBUTION ---")
    ccols = ["country", "country_code", "continent", "fractional_paper_contribution",
             "share_of_all_papers_pct", "iclr_fractional_papers", "icml_fractional_papers", "neurips_fractional_papers",
             "num_institutions"]
    print(country_overall[ccols].head(15).to_string(index=False, float_format=lambda x: f"{x:.2f}"))


if __name__ == "__main__":
    main()
