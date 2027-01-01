"""
End-to-end pipeline for ICLR, CVPR, ACL, ICML, and NeurIPS 2026 published papers:
  1. Ingest and deduplicate published 2026 conference proceedings papers.
  2. Extract authors & raw affiliations into structured pandas DataFrames.
  3. Parse, normalize, and deduplicate institutional affiliations (with ROR v2.17
     + curated metadata including country, country_code, continent, city, type).
  4. Merge canonical institutions back into the author DataFrame and split
     multi-affiliation authors equally (1 / K per distinct affiliation).
  5. Compute per-paper author counts (N), per-(paper, institution) weighted author
     counts and paper credit fractions (1 / (K * N) per author-affiliation), and
     institution/country contribution statistics via pandas groupby.
  6. Persist everything to SQLite (ml_conferences_2026.db) and CSV tables.
"""
import glob
import html
import json
import re
import sqlite3
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd

from unidecode import unidecode

from src.ror_and_rules import AffiliationResolver, RORIndex, basic_clean

ROOT = Path("/home/opc/ml_conferences_2026")
RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "data" / "processed"
DB_PATH = OUT_DIR / "ml_conferences_2026.db"
ENRICHMENT_CACHE_PATH = RAW_DIR / "enrichment_cache_2026.json"


def norm_author_key(name: str) -> str:
    s = unidecode(basic_clean(name)).lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()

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
        "source_type": "miniconf",
        "raw_file": str(RAW_DIR / "iclr_2026.json"),
    },
    {
        "conference_id": "CVPR_2026",
        "conference_name": "CVPR",
        "full_name": "IEEE/CVF Conference on Computer Vision and Pattern Recognition",
        "year": 2026,
        "location_city": "Denver, Colorado",
        "location_country": "United States",
        "start_date": "2026-06-03",
        "end_date": "2026-06-07",
        "website_url": "https://cvpr.thecvf.com/Conferences/2026",
        "source_json_url": "https://api.openalex.org/works?filter=publication_year:2026,primary_location.source.id:S4306417987",
        "source_type": "openalex_cvpr",
        "raw_file": str(RAW_DIR / "cvpr_2026_openalex.json"),
    },
    {
        "conference_id": "ACL_2026",
        "conference_name": "ACL",
        "full_name": "Annual Meeting of the Association for Computational Linguistics",
        "year": 2026,
        "location_city": "San Diego, California",
        "location_country": "United States",
        "start_date": "2026-07-02",
        "end_date": "2026-07-07",
        "website_url": "https://2026.aclweb.org/program/accepted_papers/",
        "source_json_url": "https://api.openalex.org/works?filter=publication_year:2026,primary_location.source.id:S4306420508",
        "source_type": "openalex_acl",
        "raw_file": str(RAW_DIR / "acl_2026_openalex.json"),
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
        "source_type": "miniconf",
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
        "source_type": "miniconf",
        "raw_file": str(RAW_DIR / "neurips_2026.json"),
    },
]

PROCEEDINGS_TRACK_MAP = {
    "https://openreview.net/group?id=ICLR.cc/2026/Conference": "Main Conference",
    "https://openreview.net/group?id=ICML.cc/2026/Conference": "Main Conference",
    "https://openreview.net/group?id=ICML.cc/2026/Position_Paper_Track": "Position Paper Track",
    "https://openreview.net/group?id=NeurIPS.cc/2026/Conference": "Main Conference",
    "https://openreview.net/group?id=NeurIPS.cc/2026/Evaluations_and_Datasets_Track": "Evaluations & Datasets Track",
    "https://openreview.net/group?id=NeurIPS.cc/2026/Position_Paper_Track": "Position Paper Track",
}

FRONTMATTER_RE = re.compile(
    r"^(?:table of contents|title page|copyright|preface|foreword|author index|program committee|organizing committee|reviewers|list of |front matter|back matter|proceedings of the)\b",
    re.I,
)


def norm_title_alnum(t: str) -> str:
    t = html.unescape(t or "")
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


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
    if "oral" in d or "best" in d or "outstanding" in d or has_oral:
        return "Oral"
    if "spotlight" in d or "highlight" in d:
        return "Spotlight"
    return "Poster"


def clean_openalex_raw_aff(s: str) -> str:
    """Strip common PDF boilerplate prefixes like 'Equal contribution' or footnote markers."""
    s = basic_clean(s)
    s = re.sub(r"^(?:[*†‡§¶#\d,\s]+)", "", s)
    s = re.sub(r"^(?:equal\s+contribution|co-?first\s+authors?|corresponding\s+author|work\s+done\s+during.*?at)\s*[:,\-]*\s*", "", s, flags=re.I)
    return s.strip(" ,;-")


def extract_openalex_author_aff(auth: dict) -> str:
    """
    Prefer OpenAlex's structured institutions[] (already split & disambiguated into ROR display names),
    falling back to raw_affiliation_strings[] when institutions[] is empty.
    """
    insts = auth.get("institutions") or []
    names = []
    seen = set()
    for ins in insts:
        dn = basic_clean(ins.get("display_name") or "")
        if dn and dn not in seen:
            seen.add(dn)
            names.append(dn)
    if names:
        return " ; ".join(names)

    raws = auth.get("raw_affiliation_strings") or []
    cleaned = []
    for rs in raws:
        c = clean_openalex_raw_aff(rs)
        if c and c not in seen:
            seen.add(c)
            cleaned.append(c)
    return " ; ".join(cleaned)


def ingest_miniconf(cmeta, paper_rows, author_rows):
    conf_id = cmeta["conference_id"]
    conf_name = cmeta["conference_name"]
    with open(cmeta["raw_file"], "r", encoding="utf-8") as f:
        raw_items = json.load(f)["results"]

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

    for (src, _), items in grouped.items():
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

        decision = next((x.get("decision") for x in items if x.get("decision")), None)
        paper_url = next(
            (x.get("paper_url") for x in items_sorted if extract_openreview_id(x.get("paper_url"))),
            primary.get("paper_url"),
        )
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
            "source_event_id": str(primary["id"]),
            "num_authors": len(authors),
        })

        for pos, auth in enumerate(authors, start=1):
            author_rows.append({
                "paper_id": paper_id,
                "conference": conf_name,
                "track": track,
                "author_position": pos,
                "author_source_id": str(auth.get("id") or ""),
                "author_name": basic_clean(auth.get("fullname") or ""),
                "raw_affiliation": basic_clean(auth.get("institution") or ""),
            })
    return excl


def ingest_openalex(cmeta, paper_rows, author_rows):
    conf_id = cmeta["conference_id"]
    conf_name = cmeta["conference_name"]
    is_cvpr = cmeta["source_type"] == "openalex_cvpr"

    with open(cmeta["raw_file"], "r", encoding="utf-8") as f:
        data = json.load(f)

    works = data["works"]
    recovered = data.get("recovered_authorships") or {}
    oral_set = set(data.get("oral_titles") or data.get("best_titles") or [])
    spot_set = set(data.get("highlight_titles") or data.get("sac_highlight_titles") or [])

    seen_titles = set()
    excl = 0
    for w in works:
        title = basic_clean(re.sub(r"<[^>]+>", "", w.get("title") or ""))
        if not title or FRONTMATTER_RE.match(title):
            excl += 1
            continue
        nt = norm_title_alnum(title)
        if nt in seen_titles:
            excl += 1
            continue

        auths = recovered.get(w["id"]) or (w.get("authorships") or [])
        if not auths:
            excl += 1
            continue
        seen_titles.add(nt)

        wid_short = w["id"].rsplit("/", 1)[-1]
        paper_id = f"{conf_id}_{wid_short}"
        doi = w.get("doi") or ""

        if is_cvpr:
            paper_url = doi or (w.get("primary_location") or {}).get("landing_page_url") or w["id"]
            if nt in oral_set:
                decision, tier, has_oral = "Accept (Oral)", "Oral", 1
            elif nt in spot_set:
                decision, tier, has_oral = "Accept (Highlight)", "Spotlight", 0
            else:
                decision, tier, has_oral = "Accept (Poster)", "Poster", 0
        else:
            # Derive clean ACL Anthology URL from DOI 10.18653/v1/2026.acl-long.123
            m_acl = re.search(r"(2026\.acl-(?:long|short)\.\d+)", doi, re.I)
            paper_url = f"https://aclanthology.org/{m_acl.group(1)}/" if m_acl else (doi or w["id"])
            if nt in oral_set:
                decision, tier, has_oral = "Best / Outstanding Paper", "Oral", 1
            elif nt in spot_set:
                decision, tier, has_oral = "SAC Highlight", "Spotlight", 0
            else:
                decision, tier, has_oral = "Accept (Main Conference)", "Poster", 0

        ptopic = w.get("primary_topic") or {}
        topic_name = basic_clean(ptopic.get("display_name") or "") or None
        subfield = basic_clean((ptopic.get("subfield") or {}).get("display_name") or "") or topic_name
        track = "Main Conference"

        paper_rows.append({
            "paper_id": paper_id,
            "conference_id": conf_id,
            "conference": conf_name,
            "year": 2026,
            "track": track,
            "title": title,
            "decision": decision,
            "decision_tier": tier,
            "has_oral": has_oral,
            "has_poster": 1,
            "topic": topic_name,
            "primary_area": subfield,
            "keywords": "[]",
            "paper_url": paper_url,
            "openreview_id": None,
            "virtualsite_url": None,
            "session": None,
            "source_url": cmeta["source_json_url"],
            "source_event_id": wid_short,
            "num_authors": len(auths),
        })

        for pos, a in enumerate(auths, start=1):
            author_obj = a.get("author") or {}
            aid = (author_obj.get("id") or "").rsplit("/", 1)[-1]
            aname = basic_clean(author_obj.get("display_name") or a.get("raw_author_name") or "")
            raw_aff = extract_openalex_author_aff(a)
            author_rows.append({
                "paper_id": paper_id,
                "conference": conf_name,
                "track": track,
                "author_position": pos,
                "author_source_id": aid,
                "author_name": aname,
                "raw_affiliation": raw_aff,
            })
    return excl


def ingest_papers():
    """Load and deduplicate published 2026 proceedings papers across all 5 conferences."""
    paper_rows = []
    author_rows = []
    excluded_counts = {}

    for cmeta in CONFERENCES_META:
        if cmeta["source_type"] == "miniconf":
            excl = ingest_miniconf(cmeta, paper_rows, author_rows)
        else:
            excl = ingest_openalex(cmeta, paper_rows, author_rows)
        excluded_counts[cmeta["conference_name"]] = excl

    papers_df = pd.DataFrame(paper_rows)
    authors_df = pd.DataFrame(author_rows)

    # Apply recovered affiliations (ACL PDF headers/footnotes/emails + coauthor-verified 2026 DB + OpenAlex/arXiv)
    if ENRICHMENT_CACHE_PATH.exists():
        with open(ENRICHMENT_CACHE_PATH, "r", encoding="utf-8") as f:
            enrich_map = json.load(f)
        applied = 0
        new_affs = []
        for pid, aname, raw_aff in zip(authors_df["paper_id"], authors_df["author_name"], authors_df["raw_affiliation"]):
            if not raw_aff or not raw_aff.strip():
                rec = enrich_map.get(f"{pid}||{norm_author_key(aname)}")
                if rec:
                    new_affs.append(rec)
                    applied += 1
                    continue
            new_affs.append(raw_aff)
        authors_df["raw_affiliation"] = new_affs
        print(f"Applied {applied:,} recovered missing affiliations from {ENRICHMENT_CACHE_PATH.name}")

    authors_df.insert(0, "paper_author_id", range(1, len(authors_df) + 1))

    print("Excluded non-proceedings / frontmatter / placeholder rows:", excluded_counts)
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

    inst_registry = {}
    raw_to_insts = {}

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

    raw_num_affs = {raw_s: len(entries) for raw_s, entries in raw_to_insts.items()}
    authors_df = authors_df.copy()
    authors_df["num_affiliations"] = authors_df["raw_affiliation"].map(raw_num_affs).astype(int)
    authors_df["weight_per_affiliation"] = 1.0 / authors_df["num_affiliations"]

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
    paper_meta = papers_df[["paper_id", "num_authors", "decision_tier"]].rename(
        columns={"num_authors": "paper_num_authors"}
    )
    paa_df = paa_df.merge(paper_meta, on="paper_id", how="left")
    paa_df["paper_contribution_fraction"] = paa_df["author_affiliation_weight"] / paa_df["paper_num_authors"]

    known_inst_ids = set(institutions_df.loc[institutions_df["is_known_affiliation"] == 1, "institution_id"])
    paa_known = paa_df[paa_df["institution_id"].isin(known_inst_ids)]
    aff_auth_per_paper = paa_known.groupby("paper_id")["paper_author_id"].nunique().rename("num_affiliated_authors")
    dist_inst_per_paper = paa_known.groupby("paper_id")["institution_id"].nunique().rename("num_distinct_institutions")

    papers_df = papers_df.merge(aff_auth_per_paper, on="paper_id", how="left")
    papers_df = papers_df.merge(dist_inst_per_paper, on="paper_id", how="left")
    papers_df["num_affiliated_authors"] = papers_df["num_affiliated_authors"].fillna(0).astype(int)
    papers_df["num_distinct_institutions"] = papers_df["num_distinct_institutions"].fillna(0).astype(int)

    pic_df = (
        paa_df.groupby(["paper_id", "conference", "track", "decision_tier", "institution_id", "paper_num_authors"], as_index=False)
        .agg(
            weighted_author_count=("author_affiliation_weight", "sum"),
            author_fraction=("paper_contribution_fraction", "sum"),
            raw_author_mentions=("paper_author_id", "nunique"),
        )
    )

    # Exact conservation checks: every paper == 1.0, sum == total papers
    paper_frac_sums = pic_df.groupby("paper_id")["author_fraction"].sum()
    max_frac_err = (paper_frac_sums - 1.0).abs().max()
    assert max_frac_err < 1e-9, f"Paper author_fraction sum error: {max_frac_err}"
    assert len(paper_frac_sums) == len(papers_df), "Paper count mismatch!"

    total_weighted_authors = pic_df["weighted_author_count"].sum()
    assert abs(total_weighted_authors - len(authors_df)) < 1e-6, "Total weighted authors mismatch!"
    total_frac_papers = pic_df["author_fraction"].sum()
    assert abs(total_frac_papers - len(papers_df)) < 1e-6, "Total fractional papers mismatch!"
    print(
        f"Math integrity verified: {len(papers_df)} papers == {total_frac_papers:.6f} fractional papers; "
        f"{len(authors_df)} author slots == {total_weighted_authors:.6f} weighted author slots; max paper err={max_frac_err:.2e}"
    )

    conf_col_map = {
        "ICLR": "iclr_fractional_papers",
        "CVPR": "cvpr_fractional_papers",
        "ACL": "acl_fractional_papers",
        "ICML": "icml_fractional_papers",
        "NeurIPS": "neurips_fractional_papers",
    }

    inst_overall = (
        pic_df.groupby("institution_id", as_index=False)
        .agg(
            fractional_paper_contribution=("author_fraction", "sum"),
            weighted_author_count=("weighted_author_count", "sum"),
            paper_count_any_author=("paper_id", "nunique"),
            avg_author_fraction_when_present=("author_fraction", "mean"),
        )
    )
    conf_pivot = (
        pic_df.pivot_table(index="institution_id", columns="conference", values="author_fraction", aggfunc="sum", fill_value=0.0)
        .rename(columns=conf_col_map)
        .reset_index()
    )
    for col in conf_col_map.values():
        if col not in conf_pivot.columns:
            conf_pivot[col] = 0.0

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
    inst_overall = inst_overall[
        [
            "institution_id", "canonical_name", "country", "country_code", "continent", "city",
            "institution_type", "is_known_affiliation", "ror_id",
            "fractional_paper_contribution",
            "iclr_fractional_papers", "cvpr_fractional_papers", "acl_fractional_papers",
            "icml_fractional_papers", "neurips_fractional_papers",
            "weighted_author_count", "paper_count_any_author", "avg_author_fraction_when_present",
            "oral_fractional_papers", "spotlight_fractional_papers", "poster_fractional_papers",
        ]
    ]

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
        .rename(columns=conf_col_map)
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
    conferences_df = pd.DataFrame([{k: v for k, v in c.items() if k not in ("raw_file", "source_type")} for c in CONFERENCES_META])
    papers_df, authors_df = ingest_papers()
    institutions_df, mapping_df, authors_df, paa_df = resolve_affiliations(authors_df)
    papers_df, paa_df, pic_df, inst_overall, inst_by_conf, country_overall, country_by_conf = compute_contributions(
        papers_df, institutions_df, authors_df, paa_df
    )
    save_outputs(
        conferences_df, papers_df, institutions_df, mapping_df, authors_df, paa_df, pic_df,
        inst_overall, inst_by_conf, country_overall, country_by_conf,
    )

    known_inst = inst_overall[inst_overall["is_known_affiliation"] == 1]
    country_matched = inst_overall[inst_overall["country"].notna()]["weighted_author_count"].sum()
    total_w = inst_overall["weighted_author_count"].sum()
    print(f"\n=== 5-CONFERENCE PIPELINE COMPLETE in {time.time()-t_start:.1f}s ===")
    print(f"Total published 2026 papers: {len(papers_df):,}")
    print(f"Total author-slots: {len(authors_df):,} (avg {len(authors_df)/len(papers_df):.2f} authors/paper)")
    print(f"Multi-affiliation author-slots: {(authors_df['num_affiliations'] > 1).sum():,} ({100*(authors_df['num_affiliations'] > 1).mean():.2f}%)")
    print(f"Unique canonical institutions: {len(institutions_df):,}")
    print(f"Author-slots with resolved country metadata: {country_matched:,.1f} / {total_w:,.1f} ({100*country_matched/total_w:.2f}%)")

    print("\n--- TOP 25 INSTITUTIONS (ALL 5 CONFERENCES: ICLR + CVPR + ACL + ICML + NeurIPS 2026) ---")
    cols = ["canonical_name", "country_code", "fractional_paper_contribution",
            "iclr_fractional_papers", "cvpr_fractional_papers", "acl_fractional_papers",
            "icml_fractional_papers", "neurips_fractional_papers", "paper_count_any_author"]
    print(known_inst[cols].head(25).to_string(index=False, float_format=lambda x: f"{x:.2f}"))

    print("\n--- TOP 15 COUNTRIES ---")
    ccols = ["country", "country_code", "fractional_paper_contribution", "share_of_all_papers_pct",
             "iclr_fractional_papers", "cvpr_fractional_papers", "acl_fractional_papers",
             "icml_fractional_papers", "neurips_fractional_papers"]
    print(country_overall[ccols].head(15).to_string(index=False, float_format=lambda x: f"{x:.2f}"))


if __name__ == "__main__":
    main()
