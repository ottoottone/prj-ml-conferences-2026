"""
Export compact static JSON + summary CSVs from ml_conferences_2026.db for the
GitHub Pages interactive explorer.
"""
import json
import shutil
import sqlite3
from pathlib import Path

DB_PATH = Path("/home/opc/ml_conferences_2026/data/processed/ml_conferences_2026.db")
CSV_SRC_DIR = Path("/home/opc/ml_conferences_2026/data/processed")
OUT_DIR = Path("/home/opc/projects/prj-ml-conferences-2026/docs/data")

# Official 27 EU member states (ISO-2)
EU27_CODES = {
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR",
    "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK",
    "SI", "ES", "SE",
}


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # 1. Conferences & paper counts per (conference, track, decision_tier)
    conferences = [dict(r) for r in conn.execute(
        "SELECT conference_id, conference_name, full_name, year, location_city, location_country, start_date, end_date, website_url FROM conferences ORDER BY start_date"
    ).fetchall()]

    conf_names = ["ICLR", "CVPR", "ACL", "ICML", "NeurIPS"]
    track_names = ["Main Conference", "Evaluations & Datasets Track", "Position Paper Track"]
    tier_names = ["Oral", "Spotlight", "Poster"]
    conf_idx = {v: i for i, v in enumerate(conf_names)}
    track_idx = {v: i for i, v in enumerate(track_names)}
    tier_idx = {v: i for i, v in enumerate(tier_names)}

    # Paper totals by (conf, track, tier) so JS knows exact denominator for % share under ANY filter!
    paper_totals = []
    for r in conn.execute("""
        SELECT conference, track, decision_tier,
               COUNT(*) AS papers,
               SUM(num_authors) AS author_slots
        FROM papers
        GROUP BY conference, track, decision_tier
    """):
        paper_totals.append([
            conf_idx[r["conference"]],
            track_idx[r["track"]],
            tier_idx[r["decision_tier"]],
            int(r["papers"]),
            int(r["author_slots"]),
        ])

    # 2. Institutions ordered by overall fractional_paper_contribution DESC
    inst_rows = conn.execute("""
        SELECT i.institution_id, i.canonical_name, i.ror_id, i.country, i.country_code,
               i.continent, i.city, i.institution_type, i.is_known_affiliation, i.website,
               s.fractional_paper_contribution
        FROM institutions i
        JOIN institution_stats_overall s ON i.institution_id = s.institution_id
        ORDER BY s.fractional_paper_contribution DESC, i.canonical_name ASC
    """).fetchall()

    inst_id_to_pos = {}
    # Deduplicate lookup tables for country, continent, type to keep JSON small
    countries_set = {}
    continents_list = []
    types_list = []

    def idx_of(lst, val):
        if val not in lst:
            lst.append(val)
        return lst.index(val)

    # Top raw aliases per institution (up to 6 most frequent raw fragments)
    alias_map = {}
    for r in conn.execute("""
        SELECT am.institution_id, am.extracted_fragment, COUNT(*) AS cnt
        FROM affiliation_mapping am
        JOIN paper_authors pa ON am.raw_affiliation = pa.raw_affiliation
        WHERE am.extracted_fragment != ''
        GROUP BY am.institution_id, am.extracted_fragment
        ORDER BY am.institution_id, cnt DESC
    """):
        iid = r["institution_id"]
        lst = alias_map.setdefault(iid, [])
        if len(lst) < 6:
            lst.append([r["extracted_fragment"], int(r["cnt"])])

    # Top 5 primary research areas per institution (for institutions with >= 1.5 fractional papers)
    area_map = {}
    for r in conn.execute("""
        SELECT pic.institution_id, p.primary_area, ROUND(SUM(pic.author_fraction), 2) AS fp
        FROM paper_institution_contributions pic
        JOIN papers p ON pic.paper_id = p.paper_id
        WHERE p.primary_area IS NOT NULL AND p.primary_area != ''
          AND pic.institution_id IN (
              SELECT institution_id FROM institution_stats_overall WHERE fractional_paper_contribution >= 1.0
          )
        GROUP BY pic.institution_id, p.primary_area
        ORDER BY pic.institution_id, fp DESC
    """):
        iid = r["institution_id"]
        lst = area_map.setdefault(iid, [])
        if len(lst) < 5:
            lst.append([r["primary_area"], float(r["fp"])])

    institutions = []
    for pos, r in enumerate(inst_rows):
        iid = r["institution_id"]
        inst_id_to_pos[iid] = pos
        cc = r["country_code"] or "XX"
        co = r["country"] or "Unknown / Unmatched"
        ct = r["continent"] or "Unknown"
        ty = r["institution_type"] or "other"
        is_eu = 1 if cc in EU27_CODES else 0
        if cc not in countries_set:
            countries_set[cc] = {"cc": cc, "name": co, "continent": ct, "eu": is_eu}
        ror_short = r["ror_id"].replace("https://ror.org/", "") if r["ror_id"] else ""
        # Compact tuple: [name, cc, continent_idx, type_idx, city, is_eu, is_known, ror_short, website]
        institutions.append([
            r["canonical_name"],
            cc,
            idx_of(continents_list, ct),
            idx_of(types_list, ty),
            r["city"] or "",
            is_eu,
            int(r["is_known_affiliation"]),
            ror_short,
            r["website"] or "",
        ])

    # 3. Disjoint exact metrics cells: [inst_pos, conf_idx, track_idx, tier_idx, frac_papers, weighted_authors, paper_count]
    cells = []
    for r in conn.execute("""
        SELECT institution_id, conference, track, decision_tier,
               SUM(author_fraction) AS fp,
               SUM(weighted_author_count) AS wa,
               COUNT(DISTINCT paper_id) AS pc
        FROM paper_institution_contributions
        GROUP BY institution_id, conference, track, decision_tier
    """):
        cells.append([
            inst_id_to_pos[r["institution_id"]],
            conf_idx[r["conference"]],
            track_idx[r["track"]],
            tier_idx[r["decision_tier"]],
            round(float(r["fp"]), 8),
            round(float(r["wa"]), 6),
            int(r["pc"]),
        ])

    # 4. Oral & Spotlight papers (deduplicated paper table + per-institution links)
    os_papers = {}
    for r in conn.execute("""
        SELECT paper_id, title, conference, track, decision_tier, paper_url, num_authors, primary_area
        FROM papers
        WHERE decision_tier IN ('Oral', 'Spotlight')
    """):
        os_papers[r["paper_id"]] = [
            r["title"],
            conf_idx[r["conference"]],
            tier_idx[r["decision_tier"]],
            track_idx[r["track"]],
            r["paper_url"] or "",
            int(r["num_authors"]),
            r["primary_area"] or "",
        ]

    # Map paper_id -> compact integer index
    pid_list = sorted(os_papers.keys())
    pid_to_idx = {pid: i for i, pid in enumerate(pid_list)}
    os_papers_compact = [os_papers[pid] for pid in pid_list]

    inst_os_papers = {}
    for r in conn.execute("""
        SELECT pic.institution_id, pic.paper_id, pic.author_fraction, pic.weighted_author_count, pic.decision_tier
        FROM paper_institution_contributions pic
        WHERE pic.decision_tier IN ('Oral', 'Spotlight')
        ORDER BY pic.institution_id,
                 CASE pic.decision_tier WHEN 'Oral' THEN 0 ELSE 1 END,
                 pic.author_fraction DESC,
                 pic.paper_id ASC
    """):
        iid = r["institution_id"]
        inst_os_papers.setdefault(iid, []).append([
            pid_to_idx[r["paper_id"]],
            round(float(r["author_fraction"]), 4),
            round(float(r["weighted_author_count"]), 3),
        ])

    # 5. Separate details JSON (lazy-loaded on row click to keep main page load tiny & instant!)
    details_by_inst = {}
    for pos, r in enumerate(inst_rows):
        iid = r["institution_id"]
        al = alias_map.get(iid, [])
        ar = area_map.get(iid, [])
        op = inst_os_papers.get(iid, [])
        if al or ar or op:
            rec = {}
            if al:
                rec["a"] = al
            if ar:
                rec["r"] = ar
            if op:
                rec["p"] = op
            details_by_inst[str(pos)] = rec

    details = {
        "papers": os_papers_compact,
        "inst": details_by_inst,
    }

    payload = {
        "meta": {
            "generated_at": "2026-12-30",
            "total_papers": sum(x[3] for x in paper_totals),
            "total_author_slots": sum(x[4] for x in paper_totals),
            "total_institutions": len(institutions),
            "eu27_codes": sorted(EU27_CODES),
            "conferences": conferences,
            "conf_names": conf_names,
            "track_names": track_names,
            "tier_names": tier_names,
            "continents": continents_list,
            "types": types_list,
            "countries": sorted(countries_set.values(), key=lambda x: x["name"]),
            "paper_totals": paper_totals,
        },
        "institutions": institutions,
        "cells": cells,
    }

    main_json = OUT_DIR / "data_2026.json"
    details_json = OUT_DIR / "details_2026.json"
    with open(main_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"), ensure_ascii=False)
    with open(details_json, "w", encoding="utf-8") as f:
        json.dump(details, f, separators=(",", ":"), ensure_ascii=False)

    # Copy ready-to-download summary CSVs
    for fname in ("institution_stats_overall.csv", "institution_stats_by_conference.csv", "country_stats_overall.csv"):
        shutil.copy2(CSV_SRC_DIR / fname, OUT_DIR / fname)

    # Quick EU-27 verification printout
    eu_fp = sum(c[4] for c in cells if institutions[c[0]][5] == 1)
    eu_insts = sum(1 for inst in institutions if inst[5] == 1)
    print(f"Exported {main_json.name}: {main_json.stat().st_size / 1e6:.2f} MB ({len(institutions)} institutions, {len(cells)} cells)")
    print(f"Exported {details_json.name}: {details_json.stat().st_size / 1e6:.2f} MB ({len(details_by_inst)} detail records, {len(os_papers_compact)} oral/spotlight papers)")
    print(f"EU-27 summary: {eu_insts} institutions, {eu_fp:.2f} fractional papers ({100*eu_fp/payload['meta']['total_papers']:.2f}% of all {payload['meta']['total_papers']:,} papers)")
    conn.close()


if __name__ == "__main__":
    main()
