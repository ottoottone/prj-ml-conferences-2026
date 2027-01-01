"""
Multi-format missing-affiliation recovery engine across all 5 conferences (2026):
  1. ACL 2026 PDF Page-1 Parser (PyMuPDF):
       - Parses superscript/inline markers (1,2,3,a,b,♠,♣,♥,♦,★,†,‡,§,*,...)
       - Parses Page-1 bottom footnotes ('1 University...', '*Work done at...')
       - Parses email blocks ('{a,b}@domain.edu', 'x@domain.com') via ROR v2.17 + curated domain index
       - Handles shared single-institution / shared-block headers
  2. ICLR / ICML / NeurIPS / CVPR Missing-Author Recovery:
       - Step 2a: Coauthor-verified & unanimous 2026 DB author profile matching (instant, local)
       - Step 2b: OpenAlex paper/preprint lookup by title for remaining empty-affiliation authors
       - Step 2c: arXiv PDF Page-1 parser for remaining papers with an arXiv match
Saves a clean cache JSON (/home/opc/ml_conferences_2026/data/raw/enrichment_cache_2026.json)
consumed by build_database.py.
"""
import glob
import html
import json
import re
import sqlite3
import time
import unicodedata
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pymupdf
from unidecode import unidecode

from src.ror_and_rules import AffiliationResolver, RORIndex, basic_clean, norm_key

ROOT = Path("/home/opc/ml_conferences_2026")
DB_PATH = ROOT / "data" / "processed" / "ml_conferences_2026.db"
CACHE_PATH = ROOT / "data" / "raw" / "enrichment_cache_2026.json"
UA = "Mozilla/5.0 (compatible; MLConferences2026/1.0)"

MARKER_SYMBOLS = "♠♣♥♦★✦♢♡△□○§†‡◊☆✧❖●■▲"
MARKER_CLASS = rf"[1-9{re.escape(MARKER_SYMBOLS)}]"


def norm_author(name: str) -> str:
    s = unidecode(basic_clean(name)).lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_title_alnum(t: str) -> str:
    t = html.unescape(t or "")
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def fetch_bytes(url: str, timeout: int = 25) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def resolve_domain_to_name(domain: str, ror: RORIndex, resolver: AffiliationResolver):
    hit = ror.lookup_domain(domain)
    if not hit:
        return None
    kind, val = hit
    if kind == "curated":
        return val
    # Map ROR record through resolver's curated canonicalizer too
    cur = resolver._canonicalize_ror_hit(val)
    if cur:
        return cur[0]
    return val["canonical_name"]


def extract_emails_with_users(text: str):
    """
    Parse both brace-expanded '{u1, u2}@domain.edu' and regular 'u@domain.edu' emails.
    Returns list of (username_lower, domain_lower).
    """
    found = []
    # 1. Brace-expanded: {a, b, c}@domain
    for m in re.finditer(r"\{([^{}@\n]{1,200})\}\s*@\s*([A-Za-z0-9._-]+\.[A-Za-z]{2,})", text):
        dom = m.group(2).lower().rstrip(".,;)")
        for u in re.split(r"[,;\s]+", m.group(1)):
            u = u.strip().lower()
            if u:
                found.append((u, dom))
    # 2. Regular emails (avoid re-matching right after '}')
    cleaned = re.sub(r"\{[^{}@\n]{1,200}\}\s*@\s*[A-Za-z0-9._-]+\.[A-Za-z]{2,}", " ", text)
    for m in re.finditer(r"([A-Za-z0-9._%+-]{1,64})\s*@\s*([A-Za-z0-9._-]+\.[A-Za-z]{2,})", cleaned):
        found.append((m.group(1).lower(), m.group(2).lower().rstrip(".,;)")))
    return found


def match_email_to_author(author_name: str, emails):
    """Score (username, domain) pairs against an author name; return best domain if confident."""
    na = norm_author(author_name)
    parts = na.split()
    if not parts:
        return None
    first = parts[0]
    last = parts[-1]
    best_score = 0
    best_dom = None
    for user, dom in emails:
        u_clean = re.sub(r"[^a-z0-9]", "", user)
        if not u_clean:
            continue
        score = 0
        if len(last) >= 3 and last in u_clean:
            score += 5
        if len(first) >= 3 and first in u_clean:
            score += 4
        if len(first) >= 2 and len(last) >= 2 and (first[0] + last) in u_clean:
            score += 6
        if len(first) >= 2 and len(last) >= 2 and (last + first[0]) in u_clean:
            score += 6
        if len(first) >= 3 and len(last) >= 3 and (first[:3] in u_clean and last[:3] in u_clean):
            score += 5
        if score > best_score:
            best_score = score
            best_dom = dom
    return best_dom if best_score >= 5 else None


def extract_page1_header_and_footer(pdf_bytes: bytes):
    """Extract clean header (above Abstract) and footer (bottom footnotes) from Page 1 using PyMuPDF."""
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    if len(doc) == 0:
        return "", ""
    page = doc[0]
    p_height = page.rect.height
    full_text = page.get_text("text") or ""

    # Header: everything before "Abstract"
    m_abs = re.search(r"\bAbstract\b", full_text)
    header = full_text[: m_abs.start()] if m_abs else full_text[:1800]

    # Strip ACL proceedings banner at top if present
    header = re.sub(
        r"^Proceedings of the.*?Association for Computational Linguistics\s*",
        "",
        header,
        flags=re.S | re.I,
    )

    # Bottom footnotes: blocks in bottom 28% of page 1
    footer_lines = []
    for b in page.get_text("blocks"):
        x0, y0, x1, y1, btxt, *_ = b
        if y0 > p_height * 0.68 and btxt:
            footer_lines.append(btxt.strip())
    footer = "\n".join(footer_lines)
    doc.close()
    return header.strip(), footer.strip()


def resolve_aff_text_to_canonicals(text: str, resolver: AffiliationResolver):
    """Resolve a candidate affiliation string to a list of known canonical names (excluding Unknown/unmatched noise)."""
    res = resolver.parse_and_resolve(text)
    out = []
    for _, cname, meta, method in res:
        if cname != "Unknown / Unaffiliated" and method != "unmatched":
            if cname not in out:
                out.append(cname)
    return out


def parse_pdf_affiliations_for_authors(pdf_bytes: bytes, missing_authors: list, all_authors: list, ror: RORIndex, resolver: AffiliationResolver):
    """
    Given Page 1 of a PDF and list of missing author names (plus all author names on paper),
    return dict: author_name -> list of canonical institution names recovered.
    """
    header, footer = extract_page1_header_and_footer(pdf_bytes)
    if not header and not footer:
        return {}

    combined = header + "\n" + footer
    emails = extract_emails_with_users(combined)
    # Pre-resolve unique email domains in the header
    email_orgs = []
    for u, dom in emails:
        org = resolve_domain_to_name(dom, ror, resolver)
        if org and org not in email_orgs:
            email_orgs.append(org)

    # 1. Extract marker -> affiliation text map from header & footer lines
    # Remove email lines before parsing affiliation lines
    lines = [ln.strip() for ln in header.splitlines() if ln.strip()]
    footer_lines = [ln.strip() for ln in footer.splitlines() if ln.strip()]

    # Find where the author block starts (first line containing any author's surname)
    surnames = [norm_author(a).split()[-1] for a in all_authors if norm_author(a)]
    author_start_idx = 0
    for i, ln in enumerate(lines):
        ll = unidecode(ln).lower()
        if any(len(sn) >= 3 and re.search(rf"\b{re.escape(sn)}\b", ll) for sn in surnames):
            author_start_idx = i
            break
    body_lines = lines[author_start_idx:]
    body_text = "\n".join(body_lines)

    # Parse marker definitions from header & footer (e.g. "1The University of Tokyo, 2National Institute of Informatics")
    marker_to_orgs = defaultdict(list)

    def _scan_marker_defs(line_list):
        for ln in line_list:
            if "@" in ln and not re.match(rf"^{MARKER_CLASS}\s*[A-Z]", ln):
                continue
            # Skip lines that are clearly author lists (contain 2+ author surnames)
            ll = unidecode(ln).lower()
            sn_hits = sum(1 for sn in set(surnames) if len(sn) >= 3 and re.search(rf"\b{re.escape(sn)}\b", ll))
            if sn_hits >= 2:
                continue
            # Split inline multi-marker lines like "1The University of Tokyo, 2National Institute of Informatics"
            segments = re.split(rf"(?:^|[,;\s]+)(?={MARKER_CLASS}\s*[A-Z])", ln)
            for seg in segments:
                seg = seg.strip(" ,;")
                m = re.match(rf"^({MARKER_CLASS})\s*([A-Za-z].+)$", seg)
                if m:
                    mk, txt = m.group(1), m.group(2).strip()
                    orgs = resolve_aff_text_to_canonicals(txt, resolver)
                    for o in orgs:
                        if o not in marker_to_orgs[mk]:
                            marker_to_orgs[mk].append(o)

    _scan_marker_defs(body_lines)
    _scan_marker_defs(footer_lines)

    # Also collect ALL non-author, non-email affiliation lines in header as fallback shared affiliations
    shared_orgs = []
    for ln in body_lines:
        if "@" in ln:
            continue
        ll = unidecode(ln).lower()
        sn_hits = sum(1 for sn in set(surnames) if len(sn) >= 3 and re.search(rf"\b{re.escape(sn)}\b", ll))
        if sn_hits >= 1:
            continue
        # Strip leading single marker digit/symbol
        clean_ln = re.sub(rf"^{MARKER_CLASS}\s*", "", ln).strip()
        if len(clean_ln) < 3:
            continue
        for o in resolve_aff_text_to_canonicals(clean_ln, resolver):
            if o not in shared_orgs:
                shared_orgs.append(o)

    # Also scan footer for internship/affiliation notes like "Work done during internship at Google"
    for ln in footer_lines:
        m_int = re.search(r"work\s+done.*?\bat\s+([A-Z][A-Za-z0-9 &.,'-]{2,60})", ln, re.I)
        if m_int:
            orgs = resolve_aff_text_to_canonicals(m_int.group(1), resolver)
            for mk in ("*", "†", "‡"):
                for o in orgs:
                    if o not in marker_to_orgs[mk]:
                        marker_to_orgs[mk].append(o)

    # 2. Match each missing author to their specific markers / email / nearby block
    recovered = {}
    body_ascii = unidecode(body_text)

    for aname in missing_authors:
        orgs_found = []

        # Method A: Find author name in header and extract trailing superscript markers
        na = unidecode(basic_clean(aname))
        parts = [p for p in re.split(r"\s+", na) if p]
        if parts:
            # Match full name or last name in body_text
            pat_full = r"\s+".join(re.escape(p) for p in parts)
            m_auth = re.search(pat_full + rf"\s*([1-9{re.escape(MARKER_SYMBOLS)},*\s]{{1,12}})", body_text, re.I)
            if not m_auth and len(parts[-1]) >= 3:
                m_auth = re.search(rf"\b{re.escape(parts[-1])}\s*([1-9{re.escape(MARKER_SYMBOLS)},*\s]{{1,10}})", body_text, re.I)
            if m_auth:
                tail = m_auth.group(1)
                # Extract markers from tail (stop before next word)
                tail_markers = re.findall(MARKER_CLASS, tail)
                for mk in tail_markers:
                    for o in marker_to_orgs.get(mk, []):
                        if o not in orgs_found:
                            orgs_found.append(o)

        # Method B: Email matched directly to this author's name!
        if not orgs_found and emails:
            dom = match_email_to_author(aname, emails)
            if dom:
                org = resolve_domain_to_name(dom, ror, resolver)
                if org and org not in orgs_found:
                    orgs_found.append(org)

        # Method C: Block-level affiliation directly under the author's line (handles ACL style:
        #   Author A, Author B\n{a,b}@amazon.com\nAuthor C\nc@ucf.edu)
        if not orgs_found and parts:
            for li, ln in enumerate(body_lines):
                if parts[-1].lower() in unidecode(ln).lower():
                    # Look at next 1-2 lines below this author line (until another author line appears)
                    for nxt in body_lines[li + 1 : li + 3]:
                        n_ll = unidecode(nxt).lower()
                        if "@" in nxt:
                            nxt_emails = extract_emails_with_users(nxt)
                            nxt_orgs = []
                            for _, dom in nxt_emails:
                                org = resolve_domain_to_name(dom, ror, resolver)
                                if org and org not in nxt_orgs:
                                    nxt_orgs.append(org)
                            if len(nxt_orgs) == 1:
                                orgs_found.extend(nxt_orgs)
                                break
                        else:
                            # Stop if next line is another author line
                            sn_hits = sum(1 for sn in set(surnames) if len(sn) >= 3 and re.search(rf"\b{re.escape(sn)}\b", n_ll))
                            if sn_hits >= 1:
                                break
                            cand_orgs = resolve_aff_text_to_canonicals(re.sub(rf"^{MARKER_CLASS}\s*", "", nxt), resolver)
                            if cand_orgs:
                                for o in cand_orgs:
                                    if o not in orgs_found:
                                        orgs_found.append(o)
                                break
                    if orgs_found:
                        break

        # Method D: Shared paper-level fallback ONLY when the header/email resolves to a SINGLE unambiguous org
        # (or shared markers across all authors)
        if not orgs_found:
            if len(shared_orgs) == 1:
                orgs_found = list(shared_orgs)
            elif len(email_orgs) == 1:
                orgs_found = list(email_orgs)
            elif len(shared_orgs) >= 2 and not marker_to_orgs:
                # Paper lists 2 shared orgs under all authors with no per-author markers
                orgs_found = list(shared_orgs[:2])

        if orgs_found:
            recovered[aname] = orgs_found

    return recovered


def run_acl_pdf_enrichment(conn, ror: RORIndex, resolver: AffiliationResolver):
    print("\n=== PHASE 1: ACL 2026 PDF HEADER/FOOTNOTE/EMAIL EXTRACTION ===")
    rows = conn.execute("""
        SELECT p.paper_id, p.paper_url, pa.paper_author_id, pa.author_name, pa.raw_affiliation
        FROM papers p
        JOIN paper_authors pa ON p.paper_id = pa.paper_id
        WHERE p.conference = 'ACL'
        ORDER BY p.paper_id, pa.author_position
    """).fetchall()

    by_paper = defaultdict(lambda: {"url": "", "all_authors": [], "missing": []})
    for pid, url, paid, aname, raw_aff in rows:
        rec = by_paper[pid]
        rec["url"] = url
        rec["all_authors"].append(aname)
        if not raw_aff or not raw_aff.strip():
            rec["missing"].append((paid, aname))

    target_papers = [(pid, info) for pid, info in by_paper.items() if info["missing"]]
    print(f"ACL papers needing PDF affiliation recovery: {len(target_papers)} ({sum(len(i['missing']) for _, i in target_papers)} missing author-slots)")

    recovered_by_key = {}  # f"{paper_id}||{author_name}" -> "Org1 ; Org2"
    t0 = time.time()
    ok_pdfs = 0
    err_pdfs = 0

    def process_one(item):
        pid, info = item
        pdf_url = info["url"].rstrip("/") + ".pdf"
        missing_names = [aname for _, aname in info["missing"]]
        try:
            pdf_bytes = fetch_bytes(pdf_url, timeout=25)
            found = parse_pdf_affiliations_for_authors(pdf_bytes, missing_names, info["all_authors"], ror, resolver)
            return pid, found, None
        except Exception as e:
            return pid, {}, str(e)

    with ThreadPoolExecutor(max_workers=10) as ex:
        futs = [ex.submit(process_one, it) for it in target_papers]
        for idx, fut in enumerate(as_completed(futs), 1):
            pid, found, err = fut.result()
            if err:
                err_pdfs += 1
            else:
                ok_pdfs += 1
                for aname, orgs in found.items():
                    recovered_by_key[f"{pid}||{norm_author(aname)}"] = " ; ".join(orgs)
            if idx % 100 == 0 or idx == len(target_papers):
                print(f"  ACL PDFs {idx}/{len(target_papers)}: ok={ok_pdfs}, err={err_pdfs}, slots_recovered={len(recovered_by_key)} ({time.time()-t0:.1f}s)")

    return recovered_by_key


def run_db_and_openalex_enrichment(conn, ror: RORIndex, resolver: AffiliationResolver, existing_recovered: dict):
    print("\n=== PHASE 2: COAUTHOR-VERIFIED 2026 DB + OPENALEX / ARXIV RECOVERY (ALL 5 CONFERENCES) ===")
    # Load all papers and authors from current DB
    rows = conn.execute("""
        SELECT p.paper_id, p.conference, p.title, pa.author_name, pa.raw_affiliation
        FROM papers p
        JOIN paper_authors pa ON p.paper_id = pa.paper_id
    """).fetchall()

    # Build author -> list of (paper_id, coauthors_set, known_canonicals)
    paper_authors_map = defaultdict(list)
    paper_meta = {}
    for pid, conf, title, aname, raw_aff in rows:
        paper_meta[pid] = (conf, title)
        na = norm_author(aname)
        # Apply already-recovered ACL PDF affiliations
        key = f"{pid}||{na}"
        eff_aff = raw_aff if (raw_aff and raw_aff.strip()) else existing_recovered.get(key, "")
        paper_authors_map[pid].append((aname, na, eff_aff))

    # Pre-resolve known affiliations per author across 2026 papers
    author_known_papers = defaultdict(list)  # na -> [(pid, coauthor_set, canon_list)]
    missing_slots = []  # (pid, conf, title, aname, na, coauthor_set)

    for pid, alist in paper_authors_map.items():
        coauth_set = {na for _, na, _ in alist if na}
        conf, title = paper_meta[pid]
        for aname, na, eff_aff in alist:
            if eff_aff:
                canons = resolve_aff_text_to_canonicals(eff_aff, resolver)
                if canons and na:
                    author_known_papers[na].append((pid, coauth_set - {na}, canons))
            else:
                missing_slots.append((pid, conf, title, aname, na, coauth_set - {na}))

    print(f"Remaining missing author-slots after ACL PDF phase: {len(missing_slots)}")

    # Step 2a: Coauthor-verified 2026 match OR single unanimous 2026 affiliation (for >=2-word names)
    recovered_db = {}
    still_missing_by_paper = defaultdict(list)
    db_coauth_hits = 0
    db_unanimous_hits = 0

    for pid, conf, title, aname, na, coauths in missing_slots:
        key = f"{pid}||{na}"
        known_list = author_known_papers.get(na) or []
        chosen = None
        if known_list and len(na.split()) >= 2:
            # Priority 1: Shares at least 1 coauthor on another 2026 paper
            best_overlap = 0
            for _, other_coauths, canons in known_list:
                ov = len(coauths & other_coauths)
                if ov > best_overlap:
                    best_overlap = ov
                    chosen = canons
            if chosen:
                db_coauth_hits += 1
            else:
                # Priority 2: All known 2026 papers for this author have the EXACT same single institution
                uniq_sets = {tuple(sorted(c)) for _, _, c in known_list}
                if len(uniq_sets) == 1:
                    chosen = known_list[0][2]
                    db_unanimous_hits += 1
        if chosen:
            recovered_db[key] = " ; ".join(chosen)
        else:
            still_missing_by_paper[pid].append((aname, na))

    print(f"  2026 DB recovery: {db_coauth_hits} coauthor-verified + {db_unanimous_hits} unanimous-profile = {len(recovered_db)} slots")
    print(f"  Papers still needing OpenAlex / arXiv lookup: {len(still_missing_by_paper)} ({sum(len(v) for v in still_missing_by_paper.values())} slots)")

    # Step 2b: OpenAlex paper/preprint lookup (+ arXiv PDF fallback!) for remaining missing papers
    recovered_oa = {}
    oa_hits = 0
    arxiv_pdf_hits = 0
    t0 = time.time()

    def lookup_paper_oa(pid):
        conf, title = paper_meta[pid]
        nt = norm_title_alnum(title)
        missing_list = still_missing_by_paper[pid]
        all_names = [a for a, _, _ in paper_authors_map[pid]]
        if not title or len(nt) < 8:
            return pid, {}, 0, 0
        cq = re.sub(r'[,:|"()\[\]{}]', " ", title)
        cq = re.sub(r"\s+", " ", cq).strip()
        params = {
            "filter": f"title.search:{cq},publication_year:2024-2026",
            "per-page": 5,
            "select": "id,doi,title,authorships,locations",
            "mailto": "research@example.com",
        }
        url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
        time.sleep(0.12)
        out_found = {}
        n_oa = 0
        n_pdf = 0
        arxiv_id = None
        try:
            data = json.loads(fetch_bytes(url, timeout=15).decode("utf-8", "ignore"))
            for cand in data.get("results") or []:
                if norm_title_alnum(cand.get("title") or "") != nt:
                    continue
                # Extract arxiv_id if present in any location
                for loc in cand.get("locations") or []:
                    lp = (loc.get("landing_page_url") or "") + " " + (loc.get("pdf_url") or "")
                    ma = re.search(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})", lp, re.I)
                    if ma and not arxiv_id:
                        arxiv_id = ma.group(1)
                # Match missing authors in OpenAlex authorships
                for aname, na in missing_list:
                    if na in out_found:
                        continue
                    parts = na.split()
                    if not parts:
                        continue
                    for oa_a in cand.get("authorships") or []:
                        dn = norm_author((oa_a.get("author") or {}).get("display_name") or oa_a.get("raw_author_name") or "")
                        if not dn:
                            continue
                        dn_parts = dn.split()
                        # Exact name OR same surname + matching first initial
                        if dn == na or (len(parts) >= 2 and len(dn_parts) >= 2 and dn_parts[-1] == parts[-1] and dn_parts[0][0] == parts[0][0]):
                            insts = [basic_clean(i.get("display_name") or "") for i in (oa_a.get("institutions") or []) if i.get("display_name")]
                            raws = [basic_clean(s) for s in (oa_a.get("raw_affiliation_strings") or []) if s and s.strip()]
                            aff_str = " ; ".join(insts) if insts else " ; ".join(raws)
                            if aff_str:
                                canons = resolve_aff_text_to_canonicals(aff_str, resolver)
                                if canons:
                                    out_found[na] = " ; ".join(canons)
                                    n_oa += 1
                                    break
        except Exception:
            pass

        # Step 2c: If any author is STILL missing and we found an arXiv ID, grab arXiv Page-1 PDF!
        rem_names = [aname for aname, na in missing_list if na not in out_found]
        if rem_names and arxiv_id:
            try:
                pdf_bytes = fetch_bytes(f"https://arxiv.org/pdf/{arxiv_id}.pdf", timeout=20)
                pdf_found = parse_pdf_affiliations_for_authors(pdf_bytes, rem_names, all_names, ror, resolver)
                for aname, orgs in pdf_found.items():
                    na = norm_author(aname)
                    if na not in out_found and orgs:
                        out_found[na] = " ; ".join(orgs)
                        n_pdf += 1
            except Exception:
                pass

        return pid, out_found, n_oa, n_pdf

    paper_ids = list(still_missing_by_paper.keys())
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(lookup_paper_oa, pid) for pid in paper_ids]
        for idx, fut in enumerate(as_completed(futs), 1):
            pid, found_map, n_oa, n_pdf = fut.result()
            oa_hits += n_oa
            arxiv_pdf_hits += n_pdf
            for na, aff in found_map.items():
                recovered_oa[f"{pid}||{na}"] = aff
            if idx % 150 == 0 or idx == len(paper_ids):
                print(f"  OpenAlex/arXiv {idx}/{len(paper_ids)}: oa_hits={oa_hits}, arxiv_pdf_hits={arxiv_pdf_hits} ({time.time()-t0:.1f}s)")

    merged = {}
    merged.update(existing_recovered)
    merged.update(recovered_db)
    merged.update(recovered_oa)
    return merged


def main():
    t_all = time.time()
    ror_path = glob.glob(str(ROOT / "data" / "raw" / "ror" / "*.json"))[0]
    ror = RORIndex(ror_path)
    resolver = AffiliationResolver(ror)
    print(f"Loaded ROR v2.17 ({len(ror.by_id)} orgs, {len(ror.domain_map)} ROR domains) in {time.time()-t_all:.1f}s")

    conn = sqlite3.connect(DB_PATH)
    acl_rec = run_acl_pdf_enrichment(conn, ror, resolver)
    all_rec = run_db_and_openalex_enrichment(conn, ror, resolver, acl_rec)
    conn.close()

    with open(CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(all_rec, f, ensure_ascii=False)
    print(f"\n=== ENRICHMENT COMPLETE in {time.time()-t_all:.1f}s ===")
    print(f"Total recovered missing author-slots saved to {CACHE_PATH}: {len(all_rec)}")


if __name__ == "__main__":
    main()
