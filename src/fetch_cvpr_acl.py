"""
Fetch CVPR 2026 and ACL 2026 published Main Conference papers + author affiliations
using official conference pages + OpenAlex API (with ROR IDs & raw affiliations).
"""
import html
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

RAW_DIR = Path("/home/opc/ml_conferences_2026/data/raw")
UA = "Mozilla/5.0 (compatible; MLConferences2026/1.0)"


def fetch_text(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "ignore")


def fetch_json(url: str, timeout: int = 30):
    return json.loads(fetch_text(url, timeout=timeout))


def norm_title(t: str) -> str:
    t = html.unescape(t or "")
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()
    return t


def fetch_openalex_all(filter_str: str, select_fields: str, label: str):
    """Page-paginate all works matching filter_str from OpenAlex (up to 10,000 results)."""
    results = []
    page = 1
    total_expected = None
    while True:
        params = {
            "filter": filter_str,
            "per-page": 200,
            "page": page,
            "select": select_fields,
            "mailto": "research@example.com",
        }
        url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
        for attempt in range(4):
            try:
                data = fetch_json(url, timeout=30)
                break
            except Exception as e:
                if attempt == 3:
                    raise
                time.sleep(1.5 * (attempt + 1))
        if total_expected is None:
            total_expected = (data.get("meta") or {}).get("count", 0)
        batch = data.get("results") or []
        results.extend(batch)
        if not batch or len(results) >= total_expected or page >= 50:
            break
        if page % 5 == 0:
            print(f"  [{label}] fetched {len(results)}/{total_expected} works (page {page})...")
        page += 1
        time.sleep(0.18)
    print(f"  [{label}] total fetched: {len(results)}/{total_expected} works across {page} pages")
    return results


def fetch_cvpr_2026():
    print("\n=== FETCHING CVPR 2026 ===")
    # 1. Scrape CVPR 2026 Oral & Highlight titles from official cvpr.thecvf.com virtual pages
    oral_titles = set()
    highlight_titles = set()
    for url, target_set, tag in [
        ("https://cvpr.thecvf.com/virtual/2026/events/Oral", oral_titles, "Oral"),
        ("https://cvpr.thecvf.com/virtual/2026/events/Highlights2026", highlight_titles, "Highlight"),
    ]:
        try:
            h = fetch_text(url)
            # Extract link texts pointing to /virtual/2026/(oral|poster)/<id>
            for href, text in re.findall(r'href="(/virtual/2026/(?:oral|poster)/\d+)"[^>]*>([^<]+)<', h):
                clean = html.unescape(text).strip()
                if clean and "view full details" not in clean.lower() and len(clean) >= 6:
                    target_set.add(norm_title(clean))
            # Also check <h4>/<h5>/<a> titles inside event cards if Highlights2026 uses a different markup
            if not target_set:
                for text in re.findall(r'<a[^>]+href="/virtual/2026/[^"]+"[^>]*>\s*([^<]{10,300})\s*</a>', h):
                    clean = html.unescape(text).strip()
                    if "view full details" not in clean.lower():
                        target_set.add(norm_title(clean))
            print(f"  CVPR virtual {tag} titles scraped: {len(target_set)}")
        except Exception as e:
            print(f"  CVPR virtual {tag} fetch warning: {e}")

    # 2. Fetch all CVPR 2026 proceedings papers from OpenAlex S4306417987
    select = "id,doi,title,publication_year,primary_topic,topics,authorships,primary_location"
    works = fetch_openalex_all(
        "publication_year:2026,primary_location.source.id:S4306417987",
        select,
        "CVPR 2026 OpenAlex",
    )

    out = {
        "source": "OpenAlex S4306417987 + cvpr.thecvf.com/virtual/2026",
        "oral_titles": sorted(oral_titles),
        "highlight_titles": sorted(highlight_titles),
        "works": works,
    }
    out_path = RAW_DIR / "cvpr_2026_openalex.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"  Saved {out_path} ({out_path.stat().st_size / 1e6:.1f} MB)")


def fetch_acl_2026():
    print("\n=== FETCHING ACL 2026 ===")
    # 1. Official accepted Main Conference papers from https://2026.aclweb.org/program/accepted_papers/
    acc_html = fetch_text("https://2026.aclweb.org/program/accepted_papers/")
    m = re.search(r'<section class="page__content"[^>]*>(.*?)</section>', acc_html, re.S)
    acc_body = m.group(1) if m else acc_html
    accepted_main = []
    for li in re.findall(r"<li>(.*?)</li>", acc_body, re.S):
        mt = re.search(r"<strong>(.*?)</strong>", li, re.S)
        ma = re.search(r"<em>(.*?)</em>", li, re.S)
        if mt:
            title = html.unescape(re.sub(r"<[^>]+>", "", mt.group(1))).strip()
            authors_str = html.unescape(re.sub(r"<[^>]+>", "", ma.group(1))).strip() if ma else ""
            authors = [a.strip() for a in authors_str.split(",") if a.strip()]
            accepted_main.append({"title": title, "norm_title": norm_title(title), "authors": authors})
    print(f"  Official 2026.aclweb.org accepted Main Conference papers: {len(accepted_main)}")

    # 2. Best Papers & SAC Highlights
    best_titles = set()
    sac_titles = set()
    for path, target_set, label in [
        ("/program/best_papers/", best_titles, "Best Papers"),
        ("/program/sac_highlights/", sac_titles, "SAC Highlights"),
    ]:
        try:
            bh = fetch_text("https://2026.aclweb.org" + path)
            bm = re.search(r'<section class="page__content"[^>]*>(.*?)</section>', bh, re.S)
            bbody = bm.group(1) if bm else ""
            for st in re.findall(r"<strong>(.*?)</strong>", bbody, re.S):
                t = html.unescape(re.sub(r"<[^>]+>", "", st)).strip()
                if len(t) >= 12 and not t.lower().startswith(("best ", "outstanding ", "theme ", "area ", "note")):
                    target_set.add(norm_title(t))
            print(f"  ACL 2026 {label} titles scraped: {len(target_set)}")
        except Exception as e:
            print(f"  ACL 2026 {label} warning: {e}")

    # 3. Fetch all ACL 2026 works from OpenAlex S4306420508
    select = "id,doi,title,publication_year,primary_topic,topics,authorships,primary_location"
    works = fetch_openalex_all(
        "publication_year:2026,primary_location.source.id:S4306420508",
        select,
        "ACL 2026 OpenAlex",
    )

    # Filter to Main Conference volumes (2026.acl-long & 2026.acl-short, excluding frontmatter .0)
    # Also cross-check against official accepted_main titles
    accepted_norm_set = {p["norm_title"] for p in accepted_main}
    main_works = []
    zero_aff_works = []
    for w in works:
        doi = (w.get("doi") or "").lower()
        is_long_short = bool(re.search(r"2026\.acl-(?:long|short)\.[1-9]\d*$", doi))
        nt = norm_title(w.get("title") or "")
        if not is_long_short:
            continue
        main_works.append(w)
        has_aff = any(a.get("institutions") or a.get("raw_affiliation_strings") for a in (w.get("authorships") or []))
        if not has_aff:
            zero_aff_works.append(w)

    print(f"  ACL 2026 Main Conference OpenAlex works (acl-long + acl-short): {len(main_works)}")
    print(f"  Overlap with 2026.aclweb.org accepted_papers: {sum(1 for w in main_works if norm_title(w.get('title') or '') in accepted_norm_set)} / {len(main_works)}")
    print(f"  ACL Main works with 0 affiliations on Anthology record: {len(zero_aff_works)} (attempting OpenAlex preprint/twin lookup...)")

    # 4. Preprint/twin affiliation recovery via OpenAlex title search for zero-affiliation ACL papers
    # Keep polite pacing (3 threads + tiny delay) to stay well within OpenAlex free rate limits
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def lookup_twin(work):
        title = (work.get("title") or "").strip()
        nt = norm_title(title)
        if not title or len(nt) < 10:
            return work["id"], None
        clean_q = re.sub(r"[,:|\"()]", " ", title)
        clean_q = re.sub(r"\s+", " ", clean_q).strip()
        params = {
            "filter": f"title.search:{clean_q},publication_year:2024-2026",
            "per-page": 5,
            "select": "id,doi,title,authorships",
            "mailto": "research@example.com",
        }
        url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
        time.sleep(0.15)
        try:
            dj = fetch_json(url, timeout=15)
            for cand in dj.get("results") or []:
                if cand.get("id") == work["id"]:
                    continue
                if norm_title(cand.get("title") or "") == nt:
                    auths = cand.get("authorships") or []
                    if any(a.get("institutions") or a.get("raw_affiliation_strings") for a in auths):
                        return work["id"], auths
        except Exception:
            pass
        return work["id"], None

    recovered = {}
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(lookup_twin, w) for w in zero_aff_works]
        for i, fut in enumerate(as_completed(futs), 1):
            wid, auths = fut.result()
            if auths:
                recovered[wid] = auths
            if i % 100 == 0 or i == len(zero_aff_works):
                print(f"    twin lookup {i}/{len(zero_aff_works)}: recovered={len(recovered)} ({time.time()-t0:.1f}s)")

    out = {
        "source": "OpenAlex S4306420508 + 2026.aclweb.org/program/accepted_papers",
        "accepted_main_count_web": len(accepted_main),
        "best_titles": sorted(best_titles),
        "sac_highlight_titles": sorted(sac_titles),
        "works": main_works,
        "recovered_authorships": recovered,
    }
    out_path = RAW_DIR / "acl_2026_openalex.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"  Saved {out_path} ({out_path.stat().st_size / 1e6:.1f} MB)")


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    fetch_cvpr_2026()
    fetch_acl_2026()


if __name__ == "__main__":
    main()
