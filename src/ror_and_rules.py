"""
Curated institutional canonicalization rules, corporate-lab consolidation,
geographic/department noise filters, and ROR v2.17 index matching for
ICLR / ICML / NeurIPS 2026 author affiliations.
"""
import glob
import html
import json
import re
import unicodedata
from collections import defaultdict
from unidecode import unidecode
from rapidfuzz import fuzz, process


def basic_clean(text: str) -> str:
    if not text:
        return ""
    s = html.unescape(str(text))
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("\u00a0", " ").replace("\u200b", "").replace("\ufeff", "")
    # Normalize quotes and dashes
    s = s.replace("’", "'").replace("‘", "'").replace("`", "'")
    s = s.replace("–", "-").replace("—", "-").replace("−", "-")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def norm_key(text: str) -> str:
    """Aggressive ASCII lowercase alphanumeric key for dictionary lookups."""
    s = unidecode(basic_clean(text)).lower()
    s = s.replace("&", " and ")
    s = re.sub(r"['\".,()\[\]{}:;/\\|!?*+#~`^$%@]", " ", s)
    s = re.sub(r"[-_]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def strip_the(key: str) -> str:
    return key[4:] if key.startswith("the ") else key


# ---------------------------------------------------------------------------
# Curated canonical institutions with rich metadata:
# canonical_name -> {country, country_code, continent, city, institution_type, ror_id}
# ---------------------------------------------------------------------------
CURATED_METADATA = {
    # Major AI / Tech Companies (consolidating research labs under parent company; multi-office global orgs marked accordingly)
    "Google": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Multiple locations (HQ: Mountain View)", "institution_type": "company", "ror_id": "https://ror.org/00njsd438"},
    "Microsoft": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Multiple locations (HQ: Redmond)", "institution_type": "company", "ror_id": "https://ror.org/00d0nc645"},
    "Meta": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Multiple locations (HQ: Menlo Park)", "institution_type": "company", "ror_id": "https://ror.org/02z5nhe11"},
    "NVIDIA": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Multiple locations (HQ: Santa Clara)", "institution_type": "company", "ror_id": "https://ror.org/03krj2y94"},
    "Amazon": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Multiple locations (HQ: Seattle)", "institution_type": "company", "ror_id": "https://ror.org/04mv4n011"},
    "Apple": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Multiple locations (HQ: Cupertino)", "institution_type": "company", "ror_id": "https://ror.org/0586d6x90"},
    "IBM": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Multiple locations (HQ: Armonk)", "institution_type": "company", "ror_id": "https://ror.org/05hh8d621"},
    "Adobe": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Multiple locations (HQ: San Jose)", "institution_type": "company", "ror_id": "https://ror.org/0409b4m38"},
    "OpenAI": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Francisco", "institution_type": "company", "ror_id": "https://ror.org/05wx9n238"},
    "Anthropic": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Francisco", "institution_type": "company", "ror_id": None},
    "Scale AI": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Francisco", "institution_type": "company", "ror_id": None},
    "Qualcomm": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Diego", "institution_type": "company", "ror_id": "https://ror.org/035z6v891"},
    "Intel": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Santa Clara", "institution_type": "company", "ror_id": "https://ror.org/01ek73717"},
    "Salesforce": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Francisco", "institution_type": "company", "ror_id": "https://ror.org/0003e3e49"},
    "xAI": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Palo Alto", "institution_type": "company", "ror_id": None},
    "Hugging Face": {"country": "United States", "country_code": "US", "continent": "North America", "city": "New York", "institution_type": "company", "ror_id": None},
    "Cohere": {"country": "Canada", "country_code": "CA", "continent": "North America", "city": "Toronto", "institution_type": "company", "ror_id": None},
    "Mistral AI": {"country": "France", "country_code": "FR", "continent": "Europe", "city": "Paris", "institution_type": "company", "ror_id": None},
    "Snap": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Santa Monica", "institution_type": "company", "ror_id": None},
    "Netflix": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Los Gatos", "institution_type": "company", "ror_id": None},
    "Uber": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Francisco", "institution_type": "company", "ror_id": None},
    "Databricks": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Francisco", "institution_type": "company", "ror_id": None},
    "Snowflake": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Bozeman", "institution_type": "company", "ror_id": None},
    "AMD": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Santa Clara", "institution_type": "company", "ror_id": "https://ror.org/0094d1e27"},
    "Oracle": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Austin", "institution_type": "company", "ror_id": "https://ror.org/024e92252"},
    "Cisco": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Jose", "institution_type": "company", "ror_id": "https://ror.org/027m9bs27"},
    "JPMorgan Chase": {"country": "United States", "country_code": "US", "continent": "North America", "city": "New York", "institution_type": "company", "ror_id": "https://ror.org/032a27z16"},
    "Waymo": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Mountain View", "institution_type": "company", "ror_id": None},
    "Tesla": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Austin", "institution_type": "company", "ror_id": None},
    "LinkedIn": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Sunnyvale", "institution_type": "company", "ror_id": None},
    "ServiceNow": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Santa Clara", "institution_type": "company", "ror_id": None},
    "Roblox": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Mateo", "institution_type": "company", "ror_id": None},
    "Spotify": {"country": "Sweden", "country_code": "SE", "continent": "Europe", "city": "Stockholm", "institution_type": "company", "ror_id": None},
    "SAP": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Walldorf", "institution_type": "company", "ror_id": "https://ror.org/005471019"},
    "Bosch": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Stuttgart", "institution_type": "company", "ror_id": "https://ror.org/01fe0jt45"},
    "Siemens": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Munich", "institution_type": "company", "ror_id": "https://ror.org/059bq0909"},
    "Samsung": {"country": "South Korea", "country_code": "KR", "continent": "Asia", "city": "Suwon", "institution_type": "company", "ror_id": "https://ror.org/04w3jy968"},
    "LG": {"country": "South Korea", "country_code": "KR", "continent": "Asia", "city": "Seoul", "institution_type": "company", "ror_id": "https://ror.org/053d37r10"},
    "Naver": {"country": "South Korea", "country_code": "KR", "continent": "Asia", "city": "Seongnam", "institution_type": "company", "ror_id": None},
    "Krafton": {"country": "South Korea", "country_code": "KR", "continent": "Asia", "city": "Seongnam", "institution_type": "company", "ror_id": None},
    "Sony": {"country": "Japan", "country_code": "JP", "continent": "Asia", "city": "Tokyo", "institution_type": "company", "ror_id": "https://ror.org/05b1y3007"},
    "NEC": {"country": "Japan", "country_code": "JP", "continent": "Asia", "city": "Tokyo", "institution_type": "company", "ror_id": "https://ror.org/004w1j057"},
    "NTT": {"country": "Japan", "country_code": "JP", "continent": "Asia", "city": "Tokyo", "institution_type": "company", "ror_id": "https://ror.org/00berct97"},
    "Fujitsu": {"country": "Japan", "country_code": "JP", "continent": "Asia", "city": "Tokyo", "institution_type": "company", "ror_id": "https://ror.org/055599w51"},
    "Toyota": {"country": "Japan", "country_code": "JP", "continent": "Asia", "city": "Toyota", "institution_type": "company", "ror_id": "https://ror.org/0409w4389"},
    "Sakana AI": {"country": "Japan", "country_code": "JP", "continent": "Asia", "city": "Tokyo", "institution_type": "company", "ror_id": None},
    "Preferred Networks": {"country": "Japan", "country_code": "JP", "continent": "Asia", "city": "Tokyo", "institution_type": "company", "ror_id": None},
    "CyberAgent": {"country": "Japan", "country_code": "JP", "continent": "Asia", "city": "Tokyo", "institution_type": "company", "ror_id": None},
    # Chinese Tech Companies
    "Alibaba Group": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Multiple locations (HQ: Hangzhou)", "institution_type": "company", "ror_id": "https://ror.org/00k64t622"},
    "ByteDance": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Multiple locations (HQ: Beijing)", "institution_type": "company", "ror_id": "https://ror.org/04g2k5f21"},
    "Tencent": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Multiple locations (HQ: Shenzhen)", "institution_type": "company", "ror_id": "https://ror.org/00hh1e206"},
    "Huawei": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Multiple locations (HQ: Shenzhen)", "institution_type": "company", "ror_id": "https://ror.org/00cmhce21"},
    "Baidu": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Multiple locations (HQ: Beijing)", "institution_type": "company", "ror_id": "https://ror.org/03vs0ap09"},
    "Ant Group": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Hangzhou", "institution_type": "company", "ror_id": None},
    "Kuaishou": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "company", "ror_id": None},
    "Meituan": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "company", "ror_id": None},
    "Xiaomi": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "company", "ror_id": "https://ror.org/04p928812"},
    "JD.com": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "company", "ror_id": None},
    "Xiaohongshu": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shanghai", "institution_type": "company", "ror_id": None},
    "SenseTime": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shanghai", "institution_type": "company", "ror_id": "https://ror.org/04j4f4n36"},
    "OPPO": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Dongguan", "institution_type": "company", "ror_id": None},
    "Li Auto": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "company", "ror_id": None},
    "DeepSeek": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Hangzhou", "institution_type": "company", "ror_id": None},
    "Zhipu AI": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "company", "ror_id": None},
    "Moonshot AI": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "company", "ror_id": None},
    "StepFun": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shanghai", "institution_type": "company", "ror_id": None},
    "MiniMax": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shanghai", "institution_type": "company", "ror_id": None},
    "NetEase": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Hangzhou", "institution_type": "company", "ror_id": None},
    "Didi Chuxing": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "company", "ror_id": None},
    "iFLYTEK": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Hefei", "institution_type": "company", "ror_id": None},
    "Vivo": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Dongguan", "institution_type": "company", "ror_id": None},
    "Bilibili": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shanghai", "institution_type": "company", "ror_id": None},
    "China Mobile": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "company", "ror_id": None},
    "China Telecom": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "company", "ror_id": None},
    "Inclusion AI": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Hangzhou", "institution_type": "company", "ror_id": None},
    "Sea AI Lab": {"country": "Singapore", "country_code": "SG", "continent": "Asia", "city": "Singapore", "institution_type": "company", "ror_id": None},
    "Shopee": {"country": "Singapore", "country_code": "SG", "continent": "Asia", "city": "Singapore", "institution_type": "company", "ror_id": None},
    # Research Labs / Nonprofits / Institutes
    "Shanghai Artificial Intelligence Laboratory": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shanghai", "institution_type": "research_institute", "ror_id": None},
    "Beijing Academy of Artificial Intelligence": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "research_institute", "ror_id": None},
    "Peng Cheng Laboratory": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shenzhen", "institution_type": "research_institute", "ror_id": "https://ror.org/024b1c507"},
    "Beijing Institute for General Artificial Intelligence": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "research_institute", "ror_id": None},
    "Shanghai Innovation Institute": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shanghai", "institution_type": "research_institute", "ror_id": None},
    "Zhongguancun Academy": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "research_institute", "ror_id": None},
    "Chinese Academy of Sciences": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Multiple locations (HQ: Beijing)", "institution_type": "research_institute", "ror_id": "https://ror.org/034t30j35"},
    "University of Chinese Academy of Sciences": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "education", "ror_id": "https://ror.org/05qbk4x57"},
    "Mila - Quebec AI Institute": {"country": "Canada", "country_code": "CA", "continent": "North America", "city": "Montreal", "institution_type": "research_institute", "ror_id": "https://ror.org/05c22rx21"},
    "Vector Institute": {"country": "Canada", "country_code": "CA", "continent": "North America", "city": "Toronto", "institution_type": "research_institute", "ror_id": "https://ror.org/043a77671"},
    "Amii (Alberta Machine Intelligence Institute)": {"country": "Canada", "country_code": "CA", "continent": "North America", "city": "Edmonton", "institution_type": "research_institute", "ror_id": None},
    "Allen Institute for AI": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Seattle", "institution_type": "nonprofit", "ror_id": "https://ror.org/00w5sch96"},
    "Inria": {"country": "France", "country_code": "FR", "continent": "Europe", "city": "Multiple locations (HQ: Paris)", "institution_type": "research_institute", "ror_id": "https://ror.org/02kvxyf05"},
    "CNRS": {"country": "France", "country_code": "FR", "continent": "Europe", "city": "Multiple locations (HQ: Paris)", "institution_type": "research_institute", "ror_id": "https://ror.org/02feahw73"},
    "Max Planck Society": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Multiple locations (HQ: Munich)", "institution_type": "research_institute", "ror_id": "https://ror.org/01hhn8329"},
    "CISPA Helmholtz Center for Information Security": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Saarbrücken", "institution_type": "research_institute", "ror_id": "https://ror.org/02njgxr09"},
    "ELLIS Institute Tübingen": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Tübingen", "institution_type": "research_institute", "ror_id": None},
    "ELLIS Institute Finland": {"country": "Finland", "country_code": "FI", "continent": "Europe", "city": "Helsinki", "institution_type": "research_institute", "ror_id": None},
    "ELLIS Unit Linz": {"country": "Austria", "country_code": "AT", "continent": "Europe", "city": "Linz", "institution_type": "research_institute", "ror_id": None},
    "RIKEN": {"country": "Japan", "country_code": "JP", "continent": "Asia", "city": "Multiple locations (HQ: Wako)", "institution_type": "research_institute", "ror_id": "https://ror.org/01sjwvz98"},
    "A*STAR": {"country": "Singapore", "country_code": "SG", "continent": "Asia", "city": "Singapore", "institution_type": "government", "ror_id": "https://ror.org/036wvzt09"},
    "Alan Turing Institute": {"country": "United Kingdom", "country_code": "GB", "continent": "Europe", "city": "London", "institution_type": "research_institute", "ror_id": "https://ror.org/035ytYM25"},
    "Technology Innovation Institute": {"country": "United Arab Emirates", "country_code": "AE", "continent": "Asia", "city": "Abu Dhabi", "institution_type": "research_institute", "ror_id": "https://ror.org/0438g2679"},
    "Flatiron Institute": {"country": "United States", "country_code": "US", "continent": "North America", "city": "New York", "institution_type": "research_institute", "ror_id": "https://ror.org/00sek7e12"},
    "Broad Institute": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Cambridge", "institution_type": "nonprofit", "ror_id": "https://ror.org/05a0ya142"},
    "CSIRO": {"country": "Australia", "country_code": "AU", "continent": "Oceania", "city": "Multiple locations (HQ: Canberra)", "institution_type": "government", "ror_id": "https://ror.org/03qn8fb07"},
    "DFKI": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Multiple locations (HQ: Kaiserslautern)", "institution_type": "research_institute", "ror_id": "https://ror.org/01ayc5b57"},
    "Fraunhofer Society": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Multiple locations (HQ: Munich)", "institution_type": "research_institute", "ror_id": "https://ror.org/05hkkdn48"},
    "Helmholtz Association": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Multiple locations (HQ: Berlin)", "institution_type": "research_institute", "ror_id": "https://ror.org/0281dp749"},
    "Istituto Italiano di Tecnologia": {"country": "Italy", "country_code": "IT", "continent": "Europe", "city": "Genoa", "institution_type": "research_institute", "ror_id": "https://ror.org/042t93s57"},
    "Idiap Research Institute": {"country": "Switzerland", "country_code": "CH", "continent": "Europe", "city": "Martigny", "institution_type": "research_institute", "ror_id": "https://ror.org/05932h694"},
    "ISTA (Institute of Science and Technology Austria)": {"country": "Austria", "country_code": "AT", "continent": "Europe", "city": "Klosterneuburg", "institution_type": "education", "ror_id": "https://ror.org/03gnh5541"},
    # Top Universities (ensuring clean canonical names, ROR IDs & countries)
    "Tsinghua University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "education", "ror_id": "https://ror.org/03cve4549"},
    "Peking University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "education", "ror_id": "https://ror.org/02v51f717"},
    "Zhejiang University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Hangzhou", "institution_type": "education", "ror_id": "https://ror.org/00a2xv884"},
    "Shanghai Jiao Tong University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shanghai", "institution_type": "education", "ror_id": "https://ror.org/0220qvk04"},
    "University of Science and Technology of China": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Hefei", "institution_type": "education", "ror_id": "https://ror.org/04c4dkn09"},
    "Fudan University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shanghai", "institution_type": "education", "ror_id": "https://ror.org/013q1eq08"},
    "Nanjing University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Nanjing", "institution_type": "education", "ror_id": "https://ror.org/01rxvg760"},
    "Harbin Institute of Technology": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Multiple locations (Harbin / Shenzhen / Weihai)", "institution_type": "education", "ror_id": "https://ror.org/01yqg2h08"},
    "Beihang University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "education", "ror_id": "https://ror.org/00wk2mp56"},
    "Renmin University of China": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "education", "ror_id": "https://ror.org/041pakw92"},
    "Huazhong University of Science and Technology": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Wuhan", "institution_type": "education", "ror_id": "https://ror.org/00p991c53"},
    "Wuhan University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Wuhan", "institution_type": "education", "ror_id": "https://ror.org/033vjfk17"},
    "Xi'an Jiaotong University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Xi'an", "institution_type": "education", "ror_id": "https://ror.org/017zhmm22"},
    "Sun Yat-sen University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Guangzhou", "institution_type": "education", "ror_id": "https://ror.org/0064kty71"},
    "University of Electronic Science and Technology of China": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Chengdu", "institution_type": "education", "ror_id": "https://ror.org/04qr3zq92"},
    "Beijing Institute of Technology": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "education", "ror_id": "https://ror.org/01skt4w74"},
    "Beijing University of Posts and Telecommunications": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "education", "ror_id": "https://ror.org/04w9fbh59"},
    "Northwestern Polytechnical University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Xi'an", "institution_type": "education", "ror_id": "https://ror.org/01y0j0j86"},
    "Tongji University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shanghai", "institution_type": "education", "ror_id": "https://ror.org/03rc6as71"},
    "Southeast University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Nanjing", "institution_type": "education", "ror_id": "https://ror.org/04ct4d772"},
    "Tianjin University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Tianjin", "institution_type": "education", "ror_id": "https://ror.org/012tb2g32"},
    "East China Normal University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shanghai", "institution_type": "education", "ror_id": "https://ror.org/02n96ep67"},
    "Xiamen University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Xiamen", "institution_type": "education", "ror_id": "https://ror.org/00mcjh785"},
    "South China University of Technology": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Guangzhou", "institution_type": "education", "ror_id": "https://ror.org/0530pts50"},
    "National University of Defense Technology": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Changsha", "institution_type": "education", "ror_id": "https://ror.org/05d2yfz11"},
    "Westlake University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Hangzhou", "institution_type": "education", "ror_id": "https://ror.org/04h22y290"},
    "ShanghaiTech University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shanghai", "institution_type": "education", "ror_id": "https://ror.org/030bhh786"},
    "Southern University of Science and Technology": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shenzhen", "institution_type": "education", "ror_id": "https://ror.org/049tv2d57"},
    "Xidian University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Xi'an", "institution_type": "education", "ror_id": "https://ror.org/05s92vm98"},
    "Sichuan University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Chengdu", "institution_type": "education", "ror_id": "https://ror.org/011ashp19"},
    "Nankai University": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Tianjin", "institution_type": "education", "ror_id": "https://ror.org/01y1kjr75"},
    "The Hong Kong University of Science and Technology (Guangzhou)": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Guangzhou", "institution_type": "education", "ror_id": "https://ror.org/00q4vv597"},
    "The Chinese University of Hong Kong, Shenzhen": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shenzhen", "institution_type": "education", "ror_id": "https://ror.org/02d5ks197"},
    # Hong Kong & Singapore & Korea & Japan & Middle East
    "The Chinese University of Hong Kong": {"country": "Hong Kong", "country_code": "HK", "continent": "Asia", "city": "Hong Kong", "institution_type": "education", "ror_id": "https://ror.org/00t33hh48"},
    "The Hong Kong University of Science and Technology": {"country": "Hong Kong", "country_code": "HK", "continent": "Asia", "city": "Hong Kong", "institution_type": "education", "ror_id": "https://ror.org/00q4vv597"},
    "The University of Hong Kong": {"country": "Hong Kong", "country_code": "HK", "continent": "Asia", "city": "Hong Kong", "institution_type": "education", "ror_id": "https://ror.org/02zhqgq86"},
    "City University of Hong Kong": {"country": "Hong Kong", "country_code": "HK", "continent": "Asia", "city": "Hong Kong", "institution_type": "education", "ror_id": "https://ror.org/03q8dnn23"},
    "The Hong Kong Polytechnic University": {"country": "Hong Kong", "country_code": "HK", "continent": "Asia", "city": "Hong Kong", "institution_type": "education", "ror_id": "https://ror.org/0030zas98"},
    "Hong Kong Baptist University": {"country": "Hong Kong", "country_code": "HK", "continent": "Asia", "city": "Hong Kong", "institution_type": "education", "ror_id": "https://ror.org/0145fw131"},
    "National University of Singapore": {"country": "Singapore", "country_code": "SG", "continent": "Asia", "city": "Singapore", "institution_type": "education", "ror_id": "https://ror.org/01tgyzw49"},
    "Nanyang Technological University": {"country": "Singapore", "country_code": "SG", "continent": "Asia", "city": "Singapore", "institution_type": "education", "ror_id": "https://ror.org/02e7b5302"},
    "Singapore Management University": {"country": "Singapore", "country_code": "SG", "continent": "Asia", "city": "Singapore", "institution_type": "education", "ror_id": "https://ror.org/050qmg959"},
    "Singapore University of Technology and Design": {"country": "Singapore", "country_code": "SG", "continent": "Asia", "city": "Singapore", "institution_type": "education", "ror_id": "https://ror.org/05j6fvn87"},
    "KAIST": {"country": "South Korea", "country_code": "KR", "continent": "Asia", "city": "Daejeon", "institution_type": "education", "ror_id": "https://ror.org/05apxrp69"},
    "Seoul National University": {"country": "South Korea", "country_code": "KR", "continent": "Asia", "city": "Seoul", "institution_type": "education", "ror_id": "https://ror.org/04h9pn542"},
    "Yonsei University": {"country": "South Korea", "country_code": "KR", "continent": "Asia", "city": "Seoul", "institution_type": "education", "ror_id": "https://ror.org/01wjejq96"},
    "Korea University": {"country": "South Korea", "country_code": "KR", "continent": "Asia", "city": "Seoul", "institution_type": "education", "ror_id": "https://ror.org/047dqcg40"},
    "POSTECH": {"country": "South Korea", "country_code": "KR", "continent": "Asia", "city": "Pohang", "institution_type": "education", "ror_id": "https://ror.org/04xysgw12"},
    "Sungkyunkwan University": {"country": "South Korea", "country_code": "KR", "continent": "Asia", "city": "Suwon", "institution_type": "education", "ror_id": "https://ror.org/04q78tk20"},
    "The University of Tokyo": {"country": "Japan", "country_code": "JP", "continent": "Asia", "city": "Tokyo", "institution_type": "education", "ror_id": "https://ror.org/057zh3y96"},
    "Mohamed bin Zayed University of Artificial Intelligence": {"country": "United Arab Emirates", "country_code": "AE", "continent": "Asia", "city": "Abu Dhabi", "institution_type": "education", "ror_id": "https://ror.org/0147t5g24"},
    "King Abdullah University of Science and Technology": {"country": "Saudi Arabia", "country_code": "SA", "continent": "Asia", "city": "Thuwal", "institution_type": "education", "ror_id": "https://ror.org/01q3tbs38"},
    "Technion - Israel Institute of Technology": {"country": "Israel", "country_code": "IL", "continent": "Asia", "city": "Haifa", "institution_type": "education", "ror_id": "https://ror.org/03qryx823"},
    "Tel Aviv University": {"country": "Israel", "country_code": "IL", "continent": "Asia", "city": "Tel Aviv", "institution_type": "education", "ror_id": "https://ror.org/04mhzgx49"},
    # US / Canada / UK / Europe / Australia
    "Stanford University": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Stanford", "institution_type": "education", "ror_id": "https://ror.org/00f54p054"},
    "Massachusetts Institute of Technology": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Cambridge", "institution_type": "education", "ror_id": "https://ror.org/042nb2s44"},
    "Carnegie Mellon University": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Pittsburgh", "institution_type": "education", "ror_id": "https://ror.org/05x2bcf33"},
    "University of California, Berkeley": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Berkeley", "institution_type": "education", "ror_id": "https://ror.org/01an7q238"},
    "University of California, San Diego": {"country": "United States", "country_code": "US", "continent": "North America", "city": "La Jolla", "institution_type": "education", "ror_id": "https://ror.org/0168r3w48"},
    "University of California, Los Angeles": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Los Angeles", "institution_type": "education", "ror_id": "https://ror.org/046rm7j60"},
    "University of California, Santa Barbara": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Santa Barbara", "institution_type": "education", "ror_id": "https://ror.org/02t274463"},
    "University of California, Irvine": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Irvine", "institution_type": "education", "ror_id": "https://ror.org/04gyf1771"},
    "University of California, Davis": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Davis", "institution_type": "education", "ror_id": "https://ror.org/05rrcem69"},
    "University of California, Santa Cruz": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Santa Cruz", "institution_type": "education", "ror_id": "https://ror.org/03s65by71"},
    "University of California, Riverside": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Riverside", "institution_type": "education", "ror_id": "https://ror.org/03nawhv43"},
    "University of California, Merced": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Merced", "institution_type": "education", "ror_id": "https://ror.org/00d9ah105"},
    "University of California, San Francisco": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Francisco", "institution_type": "education", "ror_id": "https://ror.org/043mz5j54"},
    "University of Illinois Urbana-Champaign": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Urbana", "institution_type": "education", "ror_id": "https://ror.org/047426m28"},
    "Georgia Institute of Technology": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Atlanta", "institution_type": "education", "ror_id": "https://ror.org/01zkghx44"},
    "New York University": {"country": "United States", "country_code": "US", "continent": "North America", "city": "New York", "institution_type": "education", "ror_id": "https://ror.org/0190ak572"},
    "Princeton University": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Princeton", "institution_type": "education", "ror_id": "https://ror.org/00hx57361"},
    "Harvard University": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Cambridge", "institution_type": "education", "ror_id": "https://ror.org/03vek6s52"},
    "Columbia University": {"country": "United States", "country_code": "US", "continent": "North America", "city": "New York", "institution_type": "education", "ror_id": "https://ror.org/00hj8s172"},
    "University of Washington": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Seattle", "institution_type": "education", "ror_id": "https://ror.org/00cvxb145"},
    "University of Michigan": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Ann Arbor", "institution_type": "education", "ror_id": "https://ror.org/00jmfr291"},
    "Cornell University": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Ithaca", "institution_type": "education", "ror_id": "https://ror.org/05bnh6r87"},
    "University of Pennsylvania": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Philadelphia", "institution_type": "education", "ror_id": "https://ror.org/00b30xv10"},
    "The University of Texas at Austin": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Austin", "institution_type": "education", "ror_id": "https://ror.org/00hj54h04"},
    "University of Southern California": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Los Angeles", "institution_type": "education", "ror_id": "https://ror.org/03taz7m60"},
    "Johns Hopkins University": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Baltimore", "institution_type": "education", "ror_id": "https://ror.org/00za53h95"},
    "Purdue University": {"country": "United States", "country_code": "US", "continent": "North America", "city": "West Lafayette", "institution_type": "education", "ror_id": "https://ror.org/02dqehb95"},
    "Yale University": {"country": "United States", "country_code": "US", "continent": "North America", "city": "New Haven", "institution_type": "education", "ror_id": "https://ror.org/03v76x132"},
    "University of Maryland, College Park": {"country": "United States", "country_code": "US", "continent": "North America", "city": "College Park", "institution_type": "education", "ror_id": "https://ror.org/047s2c258"},
    "University of Wisconsin-Madison": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Madison", "institution_type": "education", "ror_id": "https://ror.org/01y2jtd41"},
    "Texas A&M University": {"country": "United States", "country_code": "US", "continent": "North America", "city": "College Station", "institution_type": "education", "ror_id": "https://ror.org/01f5ytq51"},
    "The Ohio State University": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Columbus", "institution_type": "education", "ror_id": "https://ror.org/00rs6vg23"},
    "University of Chicago": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Chicago", "institution_type": "education", "ror_id": "https://ror.org/024mw5h28"},
    "Duke University": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Durham", "institution_type": "education", "ror_id": "https://ror.org/00py81415"},
    "Northwestern University": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Evanston", "institution_type": "education", "ror_id": "https://ror.org/000e0be47"},
    "University of North Carolina at Chapel Hill": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Chapel Hill", "institution_type": "education", "ror_id": "https://ror.org/0130frc33"},
    "University of Virginia": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Charlottesville", "institution_type": "education", "ror_id": "https://ror.org/0153tk833"},
    "Pennsylvania State University": {"country": "United States", "country_code": "US", "continent": "North America", "city": "University Park", "institution_type": "education", "ror_id": "https://ror.org/04p491231"},
    "Virginia Tech": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Blacksburg", "institution_type": "education", "ror_id": "https://ror.org/02smfhw86"},
    "California Institute of Technology": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Pasadena", "institution_type": "education", "ror_id": "https://ror.org/05dxps055"},
    "University of Massachusetts Amherst": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Amherst", "institution_type": "education", "ror_id": "https://ror.org/0072zz521"},
    "Rutgers University": {"country": "United States", "country_code": "US", "continent": "North America", "city": "New Brunswick", "institution_type": "education", "ror_id": "https://ror.org/05vt9qd57"},
    "Northeastern University": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Boston", "institution_type": "education", "ror_id": "https://ror.org/04t5xt781"},
    "University of Minnesota": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Minneapolis", "institution_type": "education", "ror_id": "https://ror.org/017zqws13"},
    "University of Toronto": {"country": "Canada", "country_code": "CA", "continent": "North America", "city": "Toronto", "institution_type": "education", "ror_id": "https://ror.org/03dbr7087"},
    "University of Waterloo": {"country": "Canada", "country_code": "CA", "continent": "North America", "city": "Waterloo", "institution_type": "education", "ror_id": "https://ror.org/01aff2v68"},
    "University of British Columbia": {"country": "Canada", "country_code": "CA", "continent": "North America", "city": "Vancouver", "institution_type": "education", "ror_id": "https://ror.org/03rmrcq20"},
    "McGill University": {"country": "Canada", "country_code": "CA", "continent": "North America", "city": "Montreal", "institution_type": "education", "ror_id": "https://ror.org/01pxwe438"},
    "Université de Montréal": {"country": "Canada", "country_code": "CA", "continent": "North America", "city": "Montreal", "institution_type": "education", "ror_id": "https://ror.org/0161xgx34"},
    "University of Alberta": {"country": "Canada", "country_code": "CA", "continent": "North America", "city": "Edmonton", "institution_type": "education", "ror_id": "https://ror.org/0160cpw27"},
    "University of Oxford": {"country": "United Kingdom", "country_code": "GB", "continent": "Europe", "city": "Oxford", "institution_type": "education", "ror_id": "https://ror.org/052gg0110"},
    "University of Cambridge": {"country": "United Kingdom", "country_code": "GB", "continent": "Europe", "city": "Cambridge", "institution_type": "education", "ror_id": "https://ror.org/013meh722"},
    "Imperial College London": {"country": "United Kingdom", "country_code": "GB", "continent": "Europe", "city": "London", "institution_type": "education", "ror_id": "https://ror.org/041kmwe10"},
    "University College London": {"country": "United Kingdom", "country_code": "GB", "continent": "Europe", "city": "London", "institution_type": "education", "ror_id": "https://ror.org/02jx3x895"},
    "University of Edinburgh": {"country": "United Kingdom", "country_code": "GB", "continent": "Europe", "city": "Edinburgh", "institution_type": "education", "ror_id": "https://ror.org/01nrxwf90"},
    "ETH Zurich": {"country": "Switzerland", "country_code": "CH", "continent": "Europe", "city": "Zurich", "institution_type": "education", "ror_id": "https://ror.org/05a28rw58"},
    "EPFL": {"country": "Switzerland", "country_code": "CH", "continent": "Europe", "city": "Lausanne", "institution_type": "education", "ror_id": "https://ror.org/02s376052"},
    "Technical University of Munich": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Munich", "institution_type": "education", "ror_id": "https://ror.org/02kkvpp62"},
    "LMU Munich": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Munich", "institution_type": "education", "ror_id": "https://ror.org/05591te55"},
    "University of Tübingen": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Tübingen", "institution_type": "education", "ror_id": "https://ror.org/03a1kwz48"},
    "Humboldt-Universität zu Berlin": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Berlin", "institution_type": "education", "ror_id": "https://ror.org/01hcx6992"},
    "Technical University of Berlin": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Berlin", "institution_type": "education", "ror_id": "https://ror.org/03v4gjf40"},
    "RWTH Aachen University": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Aachen", "institution_type": "education", "ror_id": "https://ror.org/04xfq0f34"},
    "Karlsruhe Institute of Technology": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Karlsruhe", "institution_type": "education", "ror_id": "https://ror.org/04t3en479"},
    "École Normale Supérieure": {"country": "France", "country_code": "FR", "continent": "Europe", "city": "Paris", "institution_type": "education", "ror_id": "https://ror.org/05a0dhs15"},
    "École Polytechnique": {"country": "France", "country_code": "FR", "continent": "Europe", "city": "Palaiseau", "institution_type": "education", "ror_id": "https://ror.org/05hy3tk52"},
    "Sorbonne University": {"country": "France", "country_code": "FR", "continent": "Europe", "city": "Paris", "institution_type": "education", "ror_id": "https://ror.org/02en5vm52"},
    "Université Paris-Saclay": {"country": "France", "country_code": "FR", "continent": "Europe", "city": "Gif-sur-Yvette", "institution_type": "education", "ror_id": "https://ror.org/03xjwb503"},
    "PSL University": {"country": "France", "country_code": "FR", "continent": "Europe", "city": "Paris", "institution_type": "education", "ror_id": "https://ror.org/013cjyk83"},
    "The University of Sydney": {"country": "Australia", "country_code": "AU", "continent": "Oceania", "city": "Sydney", "institution_type": "education", "ror_id": "https://ror.org/0384j8v12"},
    "University of Melbourne": {"country": "Australia", "country_code": "AU", "continent": "Oceania", "city": "Melbourne", "institution_type": "education", "ror_id": "https://ror.org/01ej9dk98"},
    "Monash University": {"country": "Australia", "country_code": "AU", "continent": "Oceania", "city": "Melbourne", "institution_type": "education", "ror_id": "https://ror.org/02bfwt286"},
    "University of New South Wales": {"country": "Australia", "country_code": "AU", "continent": "Oceania", "city": "Sydney", "institution_type": "education", "ror_id": "https://ror.org/03r8z3t63"},
    "Australian National University": {"country": "Australia", "country_code": "AU", "continent": "Oceania", "city": "Canberra", "institution_type": "education", "ror_id": "https://ror.org/019wvm592"},
    "Delft University of Technology": {"country": "Netherlands", "country_code": "NL", "continent": "Europe", "city": "Delft", "institution_type": "education", "ror_id": "https://ror.org/02e2c7k09"},
    "University of Amsterdam": {"country": "Netherlands", "country_code": "NL", "continent": "Europe", "city": "Amsterdam", "institution_type": "education", "ror_id": "https://ror.org/04dkp9463"},
    "Independent Researcher": {"country": None, "country_code": None, "continent": None, "city": None, "institution_type": "independent", "ror_id": None},
    "Unknown / Unaffiliated": {"country": None, "country_code": None, "continent": None, "city": None, "institution_type": "unknown", "ror_id": None},
    # Additional verified organizations surfaced in 2026 audit
    "Together AI": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Francisco", "institution_type": "company", "ror_id": None},
    "Capital One": {"country": "United States", "country_code": "US", "continent": "North America", "city": "McLean", "institution_type": "company", "ror_id": None},
    "appliedAI Institute": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Munich", "institution_type": "research_institute", "ror_id": None},
    "INSAIT": {"country": "Bulgaria", "country_code": "BG", "continent": "Europe", "city": "Sofia", "institution_type": "research_institute", "ror_id": None},
    "King's College London": {"country": "United Kingdom", "country_code": "GB", "continent": "Europe", "city": "London", "institution_type": "education", "ror_id": "https://ror.org/0220mzb33"},
    "Indian Institute of Science": {"country": "India", "country_code": "IN", "continent": "Asia", "city": "Bengaluru", "institution_type": "education", "ror_id": "https://ror.org/04dese585"},
    "HSE University": {"country": "Russia", "country_code": "RU", "continent": "Europe", "city": "Moscow", "institution_type": "education", "ror_id": "https://ror.org/055f7t516"},
    "University of Adelaide": {"country": "Australia", "country_code": "AU", "continent": "Oceania", "city": "Adelaide", "institution_type": "education", "ror_id": "https://ror.org/00892tw58"},
    "Sapienza University of Rome": {"country": "Italy", "country_code": "IT", "continent": "Europe", "city": "Rome", "institution_type": "education", "ror_id": "https://ror.org/02be6w209"},
    "AIRI (Artificial Intelligence Research Institute)": {"country": "Russia", "country_code": "RU", "continent": "Europe", "city": "Moscow", "institution_type": "research_institute", "ror_id": None},
    "Shanghai Academy of Artificial Intelligence for Science": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shanghai", "institution_type": "research_institute", "ror_id": None},
    "RMIT University": {"country": "Australia", "country_code": "AU", "continent": "Oceania", "city": "Melbourne", "institution_type": "education", "ror_id": "https://ror.org/04ttjf776"},
    "Lenovo": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "company", "ror_id": "https://ror.org/032h90b25"},
    "Pluralis Research": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Francisco", "institution_type": "company", "ror_id": None},
    "Yandex": {"country": "Netherlands", "country_code": "NL", "continent": "Europe", "city": "Amsterdam", "institution_type": "company", "ror_id": "https://ror.org/04dbm7r73"},
    "China University of Petroleum": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "education", "ror_id": "https://ror.org/041qf4r12"},
    "UK AI Security Institute": {"country": "United Kingdom", "country_code": "GB", "continent": "Europe", "city": "London", "institution_type": "government", "ror_id": None},
    "Morgan Stanley": {"country": "United States", "country_code": "US", "continent": "North America", "city": "New York", "institution_type": "company", "ror_id": None},
    "InstaDeep": {"country": "United Kingdom", "country_code": "GB", "continent": "Europe", "city": "London", "institution_type": "company", "ror_id": None},
    "University at Buffalo": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Buffalo", "institution_type": "education", "ror_id": "https://ror.org/01y64my43"},
    "University at Albany": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Albany", "institution_type": "education", "ror_id": "https://ror.org/012zs8222"},
    "Layer 6 AI": {"country": "Canada", "country_code": "CA", "continent": "North America", "city": "Toronto", "institution_type": "company", "ror_id": None},
    "Lambda": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Jose", "institution_type": "company", "ror_id": None},
    "International Digital Economy Academy": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shenzhen", "institution_type": "research_institute", "ror_id": None},
    "Politecnico di Milano": {"country": "Italy", "country_code": "IT", "continent": "Europe", "city": "Milan", "institution_type": "education", "ror_id": "https://ror.org/01nffqt88"},
    "Politecnico di Torino": {"country": "Italy", "country_code": "IT", "continent": "Europe", "city": "Turin", "institution_type": "education", "ror_id": "https://ror.org/00bgk9508"},
    "Accenture": {"country": "Ireland", "country_code": "IE", "continent": "Europe", "city": "Dublin", "institution_type": "company", "ror_id": None},
    "China University of Mining and Technology": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Xuzhou", "institution_type": "education", "ror_id": "https://ror.org/01xt2dr21"},
    "Earth Species Project": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Berkeley", "institution_type": "nonprofit", "ror_id": None},
    "Criteo": {"country": "France", "country_code": "FR", "continent": "Europe", "city": "Paris", "institution_type": "company", "ror_id": None},
    "SK Telecom": {"country": "South Korea", "country_code": "KR", "continent": "Asia", "city": "Seoul", "institution_type": "company", "ror_id": "https://ror.org/032q2b144"},
    "MATS (ML Alignment & Theory Scholars)": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Berkeley", "institution_type": "nonprofit", "ror_id": None},
    "Handshake": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Francisco", "institution_type": "company", "ror_id": None},
    "Hewlett Packard Enterprise": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Spring", "institution_type": "company", "ror_id": "https://ror.org/029d7e055"},
    "Forschungszentrum Jülich": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Jülich", "institution_type": "research_institute", "ror_id": "https://ror.org/02nv7yv05"},
    "Megvii": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "company", "ror_id": None},
    "United Imaging Intelligence": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Cambridge", "institution_type": "company", "ror_id": None},
    "Kyutai": {"country": "France", "country_code": "FR", "continent": "Europe", "city": "Paris", "institution_type": "nonprofit", "ror_id": None},
    "EleutherAI": {"country": "United States", "country_code": "US", "continent": "North America", "city": "New York", "institution_type": "nonprofit", "ror_id": None},
    "Visa": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Francisco", "institution_type": "company", "ror_id": None},
    "CEA": {"country": "France", "country_code": "FR", "continent": "Europe", "city": "Paris", "institution_type": "government", "ror_id": "https://ror.org/00jjx8s55"},
    "Qihoo 360": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "company", "ror_id": None},
    "AstraZeneca": {"country": "United Kingdom", "country_code": "GB", "continent": "Europe", "city": "Cambridge", "institution_type": "company", "ror_id": "https://ror.org/04r9x1a08"},
    "Lawrence Berkeley National Laboratory": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Berkeley", "institution_type": "research_institute", "ror_id": "https://ror.org/02jbv0t02"},
    "Lawrence Livermore National Laboratory": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Livermore", "institution_type": "research_institute", "ror_id": "https://ror.org/041nk4h53"},
    "Electronics and Telecommunications Research Institute": {"country": "South Korea", "country_code": "KR", "continent": "Asia", "city": "Daejeon", "institution_type": "research_institute", "ror_id": "https://ror.org/03ysstz10"},
    "Shenzhen Loop Area Institute": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shenzhen", "institution_type": "research_institute", "ror_id": None},
    "KTH Royal Institute of Technology": {"country": "Sweden", "country_code": "SE", "continent": "Europe", "city": "Stockholm", "institution_type": "education", "ror_id": "https://ror.org/026vcq606"},
    "Qatar Computing Research Institute": {"country": "Qatar", "country_code": "QA", "continent": "Asia", "city": "Doha", "institution_type": "research_institute", "ror_id": "https://ror.org/02f946848"},
    "Midea Group": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Foshan", "institution_type": "company", "ror_id": None},
    "Redwood Research": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Berkeley", "institution_type": "nonprofit", "ror_id": None},
    "Prior Labs": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Freiburg", "institution_type": "company", "ror_id": None},
    "Lila Sciences": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Cambridge", "institution_type": "company", "ror_id": None},
    "Gwangju Institute of Science and Technology": {"country": "South Korea", "country_code": "KR", "continent": "Asia", "city": "Gwangju", "institution_type": "education", "ror_id": "https://ror.org/024kbgz78"},
    "École de technologie supérieure": {"country": "Canada", "country_code": "CA", "continent": "North America", "city": "Montreal", "institution_type": "education", "ror_id": "https://ror.org/0020snb74"},
    "Thinking Machines Lab": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Francisco", "institution_type": "company", "ror_id": None},
    "University of Illinois Chicago": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Chicago", "institution_type": "education", "ror_id": "https://ror.org/02mpq6x41"},
    "Chan Zuckerberg Biohub": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Francisco", "institution_type": "nonprofit", "ror_id": "https://ror.org/00knt4f32"},
    "Meitu": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Xiamen", "institution_type": "company", "ror_id": None},
    "Nokia Bell Labs": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Murray Hill", "institution_type": "company", "ror_id": "https://ror.org/043188x04"},
    "University of Vienna": {"country": "Austria", "country_code": "AT", "continent": "Europe", "city": "Vienna", "institution_type": "education", "ror_id": "https://ror.org/03prydq77"},
    "Canva": {"country": "Australia", "country_code": "AU", "continent": "Oceania", "city": "Sydney", "institution_type": "company", "ror_id": None},
    "LY Corporation": {"country": "Japan", "country_code": "JP", "continent": "Asia", "city": "Tokyo", "institution_type": "company", "ror_id": None},
    "Vietnam National University": {"country": "Vietnam", "country_code": "VN", "continent": "Asia", "city": "Hanoi", "institution_type": "education", "ror_id": "https://ror.org/02j464713"},
    "Valeo": {"country": "France", "country_code": "FR", "continent": "Europe", "city": "Paris", "institution_type": "company", "ror_id": "https://ror.org/0078x4953"},
    "KT Corporation": {"country": "South Korea", "country_code": "KR", "continent": "Asia", "city": "Seongnam", "institution_type": "company", "ror_id": "https://ror.org/01e4q6v09"},
    "Bloomberg": {"country": "United States", "country_code": "US", "continent": "North America", "city": "New York", "institution_type": "company", "ror_id": None},
    "JetBrains": {"country": "Netherlands", "country_code": "NL", "continent": "Europe", "city": "Amsterdam", "institution_type": "company", "ror_id": None},
    "SISSA": {"country": "Italy", "country_code": "IT", "continent": "Europe", "city": "Trieste", "institution_type": "education", "ror_id": "https://ror.org/004fze387"},
    "XPeng Motors": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Guangzhou", "institution_type": "company", "ror_id": None},
    "SambaNova Systems": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Palo Alto", "institution_type": "company", "ror_id": None},
    "FAR.AI": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Berkeley", "institution_type": "nonprofit", "ror_id": None},
    "Zhongguancun Laboratory": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "research_institute", "ror_id": None},
    "Washington University in St. Louis": {"country": "United States", "country_code": "US", "continent": "North America", "city": "St. Louis", "institution_type": "education", "ror_id": "https://ror.org/01yc7t268"},
    "UiT The Arctic University of Norway": {"country": "Norway", "country_code": "NO", "continent": "Europe", "city": "Tromsø", "institution_type": "education", "ror_id": "https://ror.org/00wge5k78"},
    "Fundação Getulio Vargas": {"country": "Brazil", "country_code": "BR", "continent": "South America", "city": "Rio de Janeiro", "institution_type": "education", "ror_id": "https://ror.org/01evzkn27"},
    "UiPath": {"country": "United States", "country_code": "US", "continent": "North America", "city": "New York", "institution_type": "company", "ror_id": None},
    "Recursion": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Salt Lake City", "institution_type": "company", "ror_id": None},
    "DeepWisdom": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shenzhen", "institution_type": "company", "ror_id": None},
    "LawZero": {"country": "Canada", "country_code": "CA", "continent": "North America", "city": "Montreal", "institution_type": "nonprofit", "ror_id": None},
    "AMI Labs": {"country": "France", "country_code": "FR", "continent": "Europe", "city": "Paris", "institution_type": "company", "ror_id": None},
    "Guangdong Laboratory of Artificial Intelligence and Digital Economy (SZ)": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shenzhen", "institution_type": "research_institute", "ror_id": None},
    "Beijing Innovation Center of Humanoid Robotics": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "research_institute", "ror_id": None},
    "Changan Automobile": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Chongqing", "institution_type": "company", "ror_id": None},
    "AITRICS": {"country": "South Korea", "country_code": "KR", "continent": "Asia", "city": "Seoul", "institution_type": "company", "ror_id": None},
    "Zhongguancun Institute of Artificial Intelligence": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "research_institute", "ror_id": None},
    "NOVA University Lisbon": {"country": "Portugal", "country_code": "PT", "continent": "Europe", "city": "Lisbon", "institution_type": "education", "ror_id": "https://ror.org/02xankh89"},
    "Thoughtworks": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Chicago", "institution_type": "company", "ror_id": None},
    "AIG": {"country": "United States", "country_code": "US", "continent": "North America", "city": "New York", "institution_type": "company", "ror_id": None},
    "Terray Therapeutics": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Monrovia", "institution_type": "company", "ror_id": None},
    "BigHat Biosciences": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Mateo", "institution_type": "company", "ror_id": None},
    "Prolific": {"country": "United Kingdom", "country_code": "GB", "continent": "Europe", "city": "London", "institution_type": "company", "ror_id": None},
    "XTX Markets": {"country": "United Kingdom", "country_code": "GB", "continent": "Europe", "city": "London", "institution_type": "company", "ror_id": None},
    "Pruna AI": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Munich", "institution_type": "company", "ror_id": None},
    "Flower Labs": {"country": "United Kingdom", "country_code": "GB", "continent": "Europe", "city": "Cambridge", "institution_type": "company", "ror_id": None},
    "Neural Magic": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Somerville", "institution_type": "company", "ror_id": None},
    "Applied Intuition": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Mountain View", "institution_type": "company", "ror_id": None},
    "Eli Lilly": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Indianapolis", "institution_type": "company", "ror_id": "https://ror.org/01qat3289"},
    "Johnson & Johnson": {"country": "United States", "country_code": "US", "continent": "North America", "city": "New Brunswick", "institution_type": "company", "ror_id": "https://ror.org/03qd7en70"},
    "AT&T": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Dallas", "institution_type": "company", "ror_id": "https://ror.org/027m58r73"},
    "Zuse Institute Berlin": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Berlin", "institution_type": "research_institute", "ror_id": "https://ror.org/02hdfes51"},
    "University of Freiburg": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Freiburg", "institution_type": "education", "ror_id": "https://ror.org/0245cg223"},
    "University of Potsdam": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Potsdam", "institution_type": "education", "ror_id": "https://ror.org/03bnmw459"},
    "OpenEuroLLM": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Multiple locations (EU)", "institution_type": "research_institute", "ror_id": None},
    "Institute of Science Tokyo": {"country": "Japan", "country_code": "JP", "continent": "Asia", "city": "Tokyo", "institution_type": "education", "ror_id": "https://ror.org/0112mx960"},
    "Hanyang University": {"country": "South Korea", "country_code": "KR", "continent": "Asia", "city": "Seoul", "institution_type": "education", "ror_id": "https://ror.org/046865y68"},
    "Ben-Gurion University of the Negev": {"country": "Israel", "country_code": "IL", "continent": "Asia", "city": "Beersheba", "institution_type": "education", "ror_id": "https://ror.org/05tkyf982"},
    "Horizon Robotics": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Beijing", "institution_type": "company", "ror_id": "https://ror.org/02b4b0p81"},
    "Cerebras Systems": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Sunnyvale", "institution_type": "company", "ror_id": None},
    "Mitsubishi Electric": {"country": "Japan", "country_code": "JP", "continent": "Asia", "city": "Multiple locations (HQ: Tokyo)", "institution_type": "company", "ror_id": "https://ror.org/033357g95"},
    "Aleph Alpha": {"country": "Germany", "country_code": "DE", "continent": "Europe", "city": "Heidelberg", "institution_type": "company", "ror_id": None},
    "AgiBot": {"country": "China", "country_code": "CN", "continent": "Asia", "city": "Shanghai", "institution_type": "company", "ror_id": None},
    "Patronus AI": {"country": "United States", "country_code": "US", "continent": "North America", "city": "New York", "institution_type": "company", "ror_id": None},
    "Disney Research Studios": {"country": "Switzerland", "country_code": "CH", "continent": "Europe", "city": "Zurich", "institution_type": "company", "ror_id": None},
    "Liquid AI": {"country": "United States", "country_code": "US", "continent": "North America", "city": "Cambridge", "institution_type": "company", "ror_id": None},
    "Transluce": {"country": "United States", "country_code": "US", "continent": "North America", "city": "San Francisco", "institution_type": "nonprofit", "ror_id": None},
    "Capital Fund Management": {"country": "France", "country_code": "FR", "continent": "Europe", "city": "Paris", "institution_type": "company", "ror_id": None},
    "Skywork AI": {"country": "Singapore", "country_code": "SG", "continent": "Asia", "city": "Singapore", "institution_type": "company", "ror_id": None},
}

# ---------------------------------------------------------------------------
# Exact normalized alias -> canonical_name
# ---------------------------------------------------------------------------
CURATED_ALIASES = {}

def _add_aliases(canonical, aliases):
    CURATED_ALIASES[norm_key(canonical)] = canonical
    CURATED_ALIASES[strip_the(norm_key(canonical))] = canonical
    for a in aliases:
        k = norm_key(a)
        if k:
            CURATED_ALIASES[k] = canonical
            CURATED_ALIASES[strip_the(k)] = canonical

# Tech companies & their research labs
_add_aliases("Google", [
    "Google", "Google LLC", "Google Inc", "Google Research", "Google DeepMind",
    "DeepMind", "Google Brain", "Google Cloud", "Google Cloud AI", "Google Cloud AI Research",
    "Google AI", "Google Switzerland", "Google Zurich", "Google UK", "Google India",
    "Google Deepmind", "Alphabet", "Google X", "Google Labs", "Google Research India",
    "Google Research Zurich", "Google Research Brain Team", "Google NYC",
    "Google DeepMind London", "Google DeepMind Paris", "Google DeepMind Zurich",
    "Google DeepMind Mountain View", "Google DeepMind NYC", "DeepMind Technologies",
])
_add_aliases("Microsoft", [
    "Microsoft", "Microsoft Corporation", "Microsoft Corp", "Microsoft Research",
    "Microsoft Research Asia", "MSRA", "MSR", "Microsoft Research AI", "Microsoft Research NYC",
    "Microsoft Research Cambridge", "Microsoft Research Redmond", "Microsoft Research India",
    "Microsoft Research Montreal", "Microsoft Research New England", "Microsoft Research AI4Science",
    "Microsoft AI", "Microsoft Azure", "Microsoft Research Lab", "Microsoft Research - Asia",
    "Microsoft Research AI for Science", "Microsoft GenAI", "Microsoft Research Asia - Shanghai",
    "Microsoft Research Asia (MSRA)", "Microsoft Research, Redmond",
])
_add_aliases("Meta", [
    "Meta", "Meta AI", "Meta Platforms", "Meta Platforms Inc", "Meta FAIR", "FAIR",
    "Facebook", "Facebook AI", "Facebook AI Research", "Meta Research", "Meta Superintelligence Labs",
    "Meta GenAI", "Meta Reality Labs", "Reality Labs", "Meta AI Research", "Meta Fundamental AI Research",
    "Meta Platforms, Inc.", "Meta Platforms Technologies", "Instagram", "WhatsApp",
])
_add_aliases("NVIDIA", [
    "NVIDIA", "Nvidia", "NVIDIA Corporation", "NVIDIA Corp", "NVIDIA Research",
    "Nvidia Research", "NVIDIA AI", "NVIDIA Santa Clara", "NVIDIA Toronto", "NVIDIA Taipei",
    "NVIDIA Switzerland", "NVIDIA Israel", "NVIDIA Corporation, Santa Clara",
])
_add_aliases("Amazon", [
    "Amazon", "Amazon.com", "Amazon Inc", "AWS", "Amazon Web Services",
    "AWS AI", "AWS AI Labs", "Amazon Science", "Amazon Research", "Amazon AGI",
    "Amazon Alexa", "Amazon Alexa AI", "Amazon Prime Video", "Amazon Robotics",
    "Amazon Search", "Amazon Ads", "Amazon Web Services (AWS)", "Amazon Frontier AI",
    "Amazon FAR", "Amazon.com Inc", "Amazon Development Center",
])
_add_aliases("Apple", [
    "Apple", "Apple Inc", "Apple Inc.", "Apple Machine Learning Research", "Apple AI",
    "Apple AI/ML", "Apple MLR", "Apple Research", "Apple Zurich",
])
_add_aliases("IBM", [
    "IBM", "IBM Research", "International Business Machines", "IBM T.J. Watson Research Center",
    "IBM T J Watson Research Center", "IBM Thomas J Watson Research Center", "IBM Research AI",
    "IBM Research Europe", "IBM Research Zurich", "IBM Research India", "IBM Research Tokyo",
    "IBM Research - Zurich", "IBM Research - Tokyo", "IBM Research - India", "IBM Research - Almaden",
    "IBM Corporation", "IBM Corp", "MIT-IBM Watson AI Lab",
])
_add_aliases("Adobe", [
    "Adobe", "Adobe Inc", "Adobe Research", "Adobe Systems", "Adobe Systems Inc",
    "Adobe Systems Incorporated", "Adobe Research India",
])
_add_aliases("OpenAI", ["OpenAI", "Open AI", "OpenAI Inc", "OpenAI LP"])
_add_aliases("Anthropic", ["Anthropic", "Anthropic PBC", "Anthropic AI"])
_add_aliases("Scale AI", ["Scale AI", "Scale AI Research", "Scale", "ScaleAI"])
_add_aliases("Qualcomm", [
    "Qualcomm", "Qualcomm AI Research", "Qualcomm Technologies", "Qualcomm Technologies Inc",
    "Qualcomm Incorporated", "Qualcomm Research", "Qualcomm Inc", "Qualcomm AI",
])
_add_aliases("Intel", ["Intel", "Intel Labs", "Intel Corporation", "Intel Corp", "Intel AI", "Intel AI Lab"])
_add_aliases("Salesforce", ["Salesforce", "Salesforce Research", "Salesforce AI", "Salesforce AI Research", "Salesforce.com"])
_add_aliases("xAI", ["xAI", "X.AI", "x.ai"])
_add_aliases("Hugging Face", ["Hugging Face", "HuggingFace", "Hugging Face Inc"])
_add_aliases("Cohere", ["Cohere", "Cohere For AI", "Cohere Labs", "Cohere AI"])
_add_aliases("Mistral AI", ["Mistral AI", "Mistral"])
_add_aliases("Snap", ["Snap", "Snap Inc", "Snap Research", "Snapchat"])
_add_aliases("Netflix", ["Netflix", "Netflix Inc", "Netflix Research"])
_add_aliases("Uber", ["Uber", "Uber Technologies", "Uber AI", "Uber AI Labs"])
_add_aliases("Databricks", ["Databricks", "Databricks Mosaic Research", "MosaicML"])
_add_aliases("Snowflake", ["Snowflake", "Snowflake AI Research", "Snowflake Inc"])
_add_aliases("AMD", ["AMD", "AMD Research", "Advanced Micro Devices", "Advanced Micro Devices Inc"])
_add_aliases("Oracle", ["Oracle", "Oracle Labs", "Oracle Corporation", "Oracle Cloud"])
_add_aliases("Cisco", ["Cisco", "Cisco Systems", "Cisco Research"])
_add_aliases("JPMorgan Chase", ["JPMorgan", "JPMorgan Chase", "JPMorgan AI Research", "J.P. Morgan", "JP Morgan", "J.P. Morgan AI Research", "JP Morgan Chase"])
_add_aliases("Waymo", ["Waymo", "Waymo LLC", "Waymo Research"])
_add_aliases("Tesla", ["Tesla", "Tesla Inc", "Tesla AI"])
_add_aliases("LinkedIn", ["LinkedIn", "LinkedIn Corporation"])
_add_aliases("ServiceNow", ["ServiceNow", "ServiceNow Research"])
_add_aliases("Roblox", ["Roblox", "Roblox Corporation", "Roblox Research"])
_add_aliases("Spotify", ["Spotify", "Spotify Research"])
_add_aliases("SAP", ["SAP", "SAP SE", "SAP Labs", "SAP AI Research"])
_add_aliases("Bosch", ["Bosch", "Robert Bosch", "Robert Bosch GmbH", "Bosch Center for Artificial Intelligence", "BCAI", "Bosch Research", "Bosch AI"])
_add_aliases("Siemens", ["Siemens", "Siemens AG", "Siemens Healthineers", "Siemens Technology", "Siemens Research"])
_add_aliases("Samsung", [
    "Samsung", "Samsung Electronics", "Samsung Research", "Samsung AI Center", "SAIT",
    "Samsung Advanced Institute of Technology", "Samsung SDS", "Samsung Display",
    "Samsung Research America", "Samsung AI Center Cambridge", "Samsung AI Center Toronto",
    "Samsung AI Center Montreal", "Samsung AI Center New York", "Samsung Electronics Co Ltd",
])
_add_aliases("LG", ["LG", "LG AI Research", "LG Electronics", "LG CNS", "LG Energy Solution"])
_add_aliases("Naver", ["Naver", "NAVER", "NAVER Cloud", "NAVER AI Lab", "Naver Cloud", "Naver AI Lab", "NAVER LABS", "Naver Labs", "NAVER Corp", "NAVER Corporation", "NAVER WEBTOON", "NAVER LABS Europe"])
_add_aliases("Krafton", ["Krafton", "KRAFTON", "KRAFTON AI"])
_add_aliases("Sony", ["Sony", "Sony AI", "Sony Group Corporation", "Sony Research", "Sony Computer Science Laboratories", "Sony CSL", "Sony Corporation"])
_add_aliases("NEC", ["NEC", "NEC Laboratories", "NEC Laboratories America", "NEC Laboratories Europe", "NEC Corporation", "NEC Corp", "NEC Labs America", "NEC Labs Europe"])
_add_aliases("NTT", ["NTT", "NTT Research", "NTT Communication Science Laboratories", "NTT Corporation", "NTT DOCOMO"])
_add_aliases("Fujitsu", ["Fujitsu", "Fujitsu Research", "Fujitsu Limited", "Fujitsu Laboratories"])
_add_aliases("Toyota", ["Toyota", "Toyota Research Institute", "TRI", "Toyota Motor Corporation", "Toyota Technological Institute at Chicago"])  # wait: TTIC is a separate nonprofit grad school! Let's NOT alias TTIC to Toyota!
CURATED_ALIASES.pop(norm_key("Toyota Technological Institute at Chicago"), None)
_add_aliases("Sakana AI", ["Sakana AI", "Sakana.ai"])
_add_aliases("Preferred Networks", ["Preferred Networks", "Preferred Networks Inc", "PFN"])
_add_aliases("CyberAgent", ["CyberAgent", "CyberAgent AI Lab", "CyberAgent Inc"])

# Chinese Tech Companies
_add_aliases("Alibaba Group", [
    "Alibaba", "Alibaba Group", "Alibaba Inc", "Alibaba Cloud", "Alibaba DAMO Academy",
    "DAMO Academy", "DAMO Academy, Alibaba Group", "Alibaba International Digital Commerce",
    "Alibaba International Digital Commerce Group", "AIDC", "Alibaba Research", "Tongyi Lab",
    "Alibaba Tongyi Lab", "Qwen Team", "Alibaba Qwen", "Taobao", "Taobao & Tmall Group",
    "Alibaba Group Holding", "Alibaba Group Holding Limited", "Alibaba Group (U.S.) Inc",
    "Alibaba Group US", "Alibaba Group, China", "AMAP", "AutoNavi", "Alibaba Damo Academy",
    "Alibaba Cloud Computing", "Alibaba Cloud Intelligence", "Quark", "Alibaba Quark",
])
_add_aliases("ByteDance", [
    "ByteDance", "Bytedance", "ByteDance Inc", "ByteDance Inc.", "ByteDance Ltd",
    "ByteDance Research", "ByteDance Seed", "ByteDance Seed Team", "Seed, ByteDance",
    "ByteDance AI Lab", "ByteDance Intelligent Creation", "TikTok", "TikTok Inc",
    "TikTok Research", "Bytedance Inc", "Bytedance Research", "ByteDance China",
    "ByteDance US", "ByteDance Singapore", "ByteDance Technology", "Douyin",
    "ByteDance (China)", "ByteDance (US)", "ByteDance (Singapore)", "ByteDance Douyin",
    "Pico", "Volcano Engine", "ByteDance Volcano Engine", "ByteDance Flow",
])
_add_aliases("Tencent", [
    "Tencent", "Tencent Inc", "Tencent Holdings", "Tencent AI Lab", "Tencent Youtu Lab",
    "Youtu Lab", "Tencent Hunyuan", "Tencent Hunyuan Team", "Tencent ARC Lab", "ARC Lab, Tencent PCG",
    "Tencent PCG", "Tencent WeChat", "WeChat AI", "Tencent Robotics X", "Tencent Robotics X Lab",
    "Tencent Research", "Tencent Technology", "Tencent Cloud", "Tencent Games", "Tencent America",
    "Tencent Seattle AI Lab", "Tencent Lightspeed Studios", "Tencent IEG", "Tencent TEG",
    "Tencent Jarvis Lab", "Tencent YouTu Lab", "Tencent Quantum Lab", "Tencent Music",
    "Tencent Technologies", "Tencent Inc.", "Tencent (China)",
])
_add_aliases("Huawei", [
    "Huawei", "Huawei Technologies", "Huawei Technologies Ltd", "Huawei Technologies Ltd.",
    "Huawei Technologies Co Ltd", "Huawei Technologies Co., Ltd.", "Huawei Noah's Ark Lab",
    "Noah's Ark Lab", "Huawei Noahs Ark Lab", "Huawei Cloud", "Huawei Research",
    "Huawei 2012 Laboratories", "Huawei 2012 Lab", "Huawei Technologies Canada",
    "Huawei Munich Research Center", "Huawei Zurich Research Center", "Huawei Paris Research Center",
    "Huawei Hong Kong Research Center", "Huawei Taylor Lab", "Huawei HiSilicon", "HiSilicon",
    "Huawei Technologies Co", "Huawei Technologies (China)", "Huawei Technologies Germany",
    "Huawei Technologies France", "Huawei Technologies Sweden", "Huawei UK",
    "Huawei Noah's Ark Lab, Huawei Technologies", "Huawei Technologies Co., Ltd",
])
_add_aliases("Baidu", [
    "Baidu", "Baidu Inc", "Baidu Research", "Baidu Inc.", "Baidu AI", "Baidu VIS",
    "Baidu NLP", "Baidu Online Network Technology", "Baidu USA", "PaddlePaddle",
])
_add_aliases("Ant Group", ["Ant Group", "Ant Research", "Ant Financial", "Ant Group Research", "Alipay"])
_add_aliases("Kuaishou", [
    "Kuaishou", "Kuaishou Technology", "Kuaishou Tech", "Kuaishou- 快手科技",
    "Kuaishou - 快手科技", "Kuaishou Inc", "Kwai", "Kling Team", "Kuaishou Kling",
    "Kuaishou Technology Co Ltd", "快手科技", "Kuaishou AI",
])
_add_aliases("Meituan", ["Meituan", "Meituan Inc", "Meituan Research", "Meituan Dianping", "Meituan AI", "LongCat Team"])
_add_aliases("Xiaomi", ["Xiaomi", "Xiaomi Corporation", "Xiaomi Inc", "Xiaomi AI Lab", "Xiaomi EV", "Xiaomi Auto", "Xiaomi Research", "Xiaomi Group"])
_add_aliases("JD.com", ["JD.com", "JD", "Jingdong", "Jingdong (China)", "JD Explore Academy", "JD AI Research", "JD Logistics", "JD Retail", "JD Health", "JD.COM", "JD Technology"])
_add_aliases("Xiaohongshu", ["Xiaohongshu", "Xiaohongshu Inc", "RedNote", "XiaoHongShu", "Xiaohongshu Technology", "RED", "REDnote"])
_add_aliases("SenseTime", ["SenseTime", "Sensetime", "SenseTime Research", "SenseTime Group", "SenseTime Technology", "SenseAuto", "SenseTime International"])
_add_aliases("OPPO", [
    "OPPO", "Oppo", "OPPO Research", "OPPO Research Institute", "OPPO AI Center",
    "Guangdong OPPO Mobile Telecommunications Corp.,Ltd.", "Guangdong OPPO Mobile Telecommunications Corp Ltd",
    "Guangdong OPPO Mobile Telecommunications", "OPPO Mobile Telecommunications",
])
_add_aliases("Li Auto", ["Li Auto", "Li Auto Inc", "Li Auto Inc.", "LiAuto"])
_add_aliases("DeepSeek", ["DeepSeek", "DeepSeek-AI", "DeepSeek AI", "High-Flyer"])
_add_aliases("Zhipu AI", ["Zhipu AI", "Zhipu.AI", "ZhipuAI", "Zhipu", "Z.ai"])
_add_aliases("Moonshot AI", ["Moonshot AI", "Moonshot", "Kimi"])
_add_aliases("StepFun", ["StepFun", "StepFun AI", "Stepfun"])
_add_aliases("MiniMax", ["MiniMax", "Minimax", "MiniMax AI"])
_add_aliases("NetEase", ["NetEase", "NetEase Fuxi AI Lab", "NetEase Games", "NetEase Inc", "NetEase Youdao"])
_add_aliases("Didi Chuxing", ["Didi", "DiDi", "Didi Chuxing", "DiDi Global", "Didi Research"])
_add_aliases("iFLYTEK", ["iFLYTEK", "iFLYTEK Research", "Iflytek"])
_add_aliases("Vivo", ["Vivo", "vivo", "vivo AI Lab", "Vivo Mobile Communication"])
_add_aliases("Bilibili", ["Bilibili", "Bilibili Inc"])
_add_aliases("China Mobile", ["China Mobile", "China Mobile Research Institute", "CMRI"])
_add_aliases("China Telecom", ["China Telecom", "China Telecom AI", "TeleAI", "Institute of Artificial Intelligence (TeleAI), China Telecom"])
_add_aliases("Inclusion AI", ["Inclusion AI", "InclusionAI"])
_add_aliases("Sea AI Lab", ["Sea AI Lab", "SAIL", "Sea Group", "Sea Limited"])
_add_aliases("Shopee", ["Shopee", "Shopee Pte Ltd"])

# Major research institutes
_add_aliases("Shanghai Artificial Intelligence Laboratory", [
    "Shanghai Artificial Intelligence Laboratory", "Shanghai AI Laboratory", "Shanghai AI Lab",
    "SHLab", "Shanghai Artificial Intelligence Lab", "PJLab", "OpenGVLab",
    "Shanghai Artificial Intelligence Laboratory (Shanghai AI Lab)",
])
_add_aliases("Beijing Academy of Artificial Intelligence", [
    "Beijing Academy of Artificial Intelligence", "BAAI", "Beijing Academy of AI",
    "Beijing Academy of Artificial Intelligence (BAAI)",
])
_add_aliases("Peng Cheng Laboratory", ["Peng Cheng Laboratory", "Pengcheng Laboratory", "PCL", "Peng Cheng Lab"])
_add_aliases("Beijing Institute for General Artificial Intelligence", [
    "Beijing Institute for General Artificial Intelligence", "BIGAI",
    "Beijing Institute for General Artificial Intelligence (BIGAI)",
])
_add_aliases("Shanghai Innovation Institute", ["Shanghai Innovation Institute", "SII"])
_add_aliases("Zhongguancun Academy", ["Zhongguancun Academy", "Beijing Zhongguancun Academy"])
_add_aliases("Chinese Academy of Sciences", [
    "Chinese Academy of Sciences", "CAS", "Chinese Academy of Science",
    "Institute of Automation, Chinese Academy of Sciences",
    "Institute of automation, Chinese academy of science",
    "Institute of automation, Chinese academy of science, Chinese Academy of Sciences",
    "CASIA", "NLPR", "MAIS",
    "Institute of Computing Technology, Chinese Academy of Sciences", "ICT CAS", "ICT, CAS",
    "Institute of Software, Chinese Academy of Sciences", "ISCAS",
    "Institute of Information Engineering, Chinese Academy of Sciences", "IIE CAS",
    "Shenzhen Institute of Advanced Technology, Chinese Academy of Sciences",
    "Shenzhen Institutes of Advanced Technology, Chinese Academy of Sciences", "SIAT",
    "Academy of Mathematics and Systems Science, Chinese Academy of Sciences", "AMSS",
    "Aerospace Information Research Institute, Chinese Academy of Sciences",
    "Computer Network Information Center, Chinese Academy of Sciences",
    "Institute of Acoustics, Chinese Academy of Sciences",
    "Institute of Microelectronics, Chinese Academy of Sciences",
    "Shanghai Institute of Microsystem and Information Technology, Chinese Academy of Sciences",
    "Hefei Institutes of Physical Science, Chinese Academy of Sciences",
    "Institute of High Energy Physics, Chinese Academy of Sciences",
    "Institute of Physics, Chinese Academy of Sciences",
    "Institute of Biophysics, Chinese Academy of Sciences",
    "Ningbo Institute of Materials Technology and Engineering, Chinese Academy of Sciences",
    "Changchun Institute of Optics, Fine Mechanics and Physics, Chinese Academy of Sciences",
    "Shanghai Institute of Materia Medica, Chinese Academy of Sciences",
    "Center for Excellence in Brain Science and Intelligence Technology, Chinese Academy of Sciences",
])
_add_aliases("University of Chinese Academy of Sciences", [
    "University of Chinese Academy of Sciences", "University of the Chinese Academy of Sciences",
    "UCAS", "School of Artificial Intelligence, University of Chinese Academy of Sciences",
])
_add_aliases("Mila - Quebec AI Institute", [
    "Mila", "MILA", "Mila - Quebec AI Institute", "Mila Quebec AI Institute",
    "Mila - Quebec Artificial Intelligence Institute", "Montreal Institute for Learning Algorithms",
])
_add_aliases("Vector Institute", ["Vector Institute", "Vector Institute for Artificial Intelligence", "Vector"])
_add_aliases("Amii (Alberta Machine Intelligence Institute)", ["Amii", "AMII", "Alberta Machine Intelligence Institute"])
_add_aliases("Allen Institute for AI", ["Allen Institute for AI", "Allen Institute for Artificial Intelligence", "AI2", "Ai2"])
_add_aliases("Inria", [
    "Inria", "INRIA", "Inria Paris", "Inria Saclay", "Inria Grenoble", "Inria Sophia Antipolis",
    "Inria Rennes", "Inria Lille", "Inria Bordeaux", "Inria Nancy", "Inria Lyon",
    "Institut National de Recherche en Informatique et en Automatique",
])
_add_aliases("CNRS", ["CNRS", "Centre National de la Recherche Scientifique", "French National Centre for Scientific Research"])
_add_aliases("Max Planck Society", [
    "Max Planck Society", "Max Planck Institute", "Max Planck Institute for Intelligent Systems",
    "MPI-IS", "MPI for Intelligent Systems", "Max Planck Institute for Informatics", "MPI-INF",
    "Max Planck Institute for Software Systems", "MPI-SWS", "Max Planck Institute for Biological Cybernetics",
    "Max Planck Institute for Security and Privacy", "Max Planck Institute for Mathematics in the Sciences",
    "Max Planck Institute for Dynamics and Self-Organization", "Max Planck Institute for Human Development",
    "Max Planck Institute for Human Cognitive and Brain Sciences", "Max-Planck-Institut für Informatik",
    "Max-Planck-Institute for Intelligent Systems",
])
_add_aliases("CISPA Helmholtz Center for Information Security", [
    "CISPA", "CISPA Helmholtz Center for Information Security",
    "CISPA - Helmholtz Center for Information Security",
])
_add_aliases("ELLIS Institute Tübingen", ["ELLIS", "ELLIS Institute", "ELLIS Institute Tübingen", "ELLIS Institute Tuebingen", "ELLIS Unit"])
_add_aliases("ELLIS Institute Finland", ["ELLIS Institute Finland", "ELLIS Finland"])
_add_aliases("ELLIS Unit Linz", ["ELLIS Unit Linz"])
_add_aliases("RIKEN", ["RIKEN", "RIKEN AIP", "RIKEN Center for Advanced Intelligence Project", "RIKEN-AIP"])
_add_aliases("A*STAR", [
    "A*STAR", "ASTAR", "Agency for Science, Technology and Research",
    "CFAR, A*STAR", "I2R, A*STAR", "IHPC, A*STAR", "Institute for Infocomm Research, A*STAR",
    "Center for Frontier AI Research (CFAR), A*STAR", "Institute for Infocomm Research",
    "Agency for Science, Technology and Research (A*STAR)",
])
_add_aliases("Alan Turing Institute", ["Alan Turing Institute", "The Alan Turing Institute"])
_add_aliases("Technology Innovation Institute", ["Technology Innovation Institute", "TII"])
_add_aliases("Flatiron Institute", ["Flatiron Institute", "Center for Computational Mathematics, Flatiron Institute", "Simons Foundation"])
_add_aliases("Broad Institute", ["Broad Institute", "Broad Institute of MIT and Harvard"])
_add_aliases("CSIRO", ["CSIRO", "CSIRO Data61", "Data61", "CSIRO's Data61"])
_add_aliases("DFKI", ["DFKI", "German Research Center for Artificial Intelligence"])
_add_aliases("Fraunhofer Society", ["Fraunhofer", "Fraunhofer Society", "Fraunhofer IAIS", "Fraunhofer HHI", "Fraunhofer IKS", "Fraunhofer IOSB", "Fraunhofer Heinrich Hertz Institute"])
_add_aliases("Helmholtz Association", ["Helmholtz", "Helmholtz Munich", "Helmholtz Zentrum München", "Helmholtz AI", "Forschungszentrum Jülich", "Juelich Supercomputing Centre"])
_add_aliases("Istituto Italiano di Tecnologia", ["Istituto Italiano di Tecnologia", "IIT", "Italian Institute of Technology"])  # Note: remove IIT since IIT = Indian Institute of Technology!
CURATED_ALIASES.pop(norm_key("IIT"), None)
_add_aliases("Idiap Research Institute", ["Idiap", "Idiap Research Institute"])
_add_aliases("ISTA (Institute of Science and Technology Austria)", [
    "ISTA", "IST Austria", "Institute of Science and Technology Austria",
])

# Universities & their high-frequency variants/acronyms
_add_aliases("Tsinghua University", [
    "Tsinghua University", "THU", "Tsinghua", "Tsinghua Shenzhen International Graduate School",
    "Tsinghua SIGS", "IIIS, Tsinghua University", "Institute for Interdisciplinary Information Sciences, Tsinghua University",
    "AIR, Tsinghua University", "Institute for AI Industry Research, Tsinghua University",
])
_add_aliases("Peking University", ["Peking University", "PKU", "Peking Univ", "Beijing University", "Peking University Shenzhen Graduate School"])
_add_aliases("Zhejiang University", ["Zhejiang University", "ZJU", "Zhejiang Univ"])
_add_aliases("Shanghai Jiao Tong University", [
    "Shanghai Jiao Tong University", "Shanghai Jiaotong University", "SJTU",
    "Shanghai Jiao Tong Univ", "Shanghai JiaoTong University",
])
_add_aliases("University of Science and Technology of China", [
    "University of Science and Technology of China", "USTC", "Univ of Science and Technology of China",
])
_add_aliases("Fudan University", ["Fudan University", "FDU", "Fudan"])
_add_aliases("Nanjing University", ["Nanjing University", "NJU", "Nanjing Univ"])
_add_aliases("Harbin Institute of Technology", [
    "Harbin Institute of Technology", "HIT", "Harbin Institute of Technology, Shenzhen",
    "Harbin Institute of Technology (Shenzhen)", "Harbin Institute of Technology Shenzhen",
    "HITsz", "HITSZ", "Harbin Institute of Technology, Weihai", "Harbin Institute of Technology (Weihai)",
])
_add_aliases("Beihang University", [
    "Beihang University", "Beijing University of Aeronautics and Astronautics", "BUAA", "Beihang",
])
_add_aliases("Renmin University of China", ["Renmin University of China", "RUC", "Renmin University", "Gaoling School of Artificial Intelligence, Renmin University of China"])
_add_aliases("Huazhong University of Science and Technology", ["Huazhong University of Science and Technology", "HUST"])
_add_aliases("Wuhan University", ["Wuhan University", "WHU"])
_add_aliases("Xi'an Jiaotong University", ["Xi'an Jiaotong University", "Xian Jiaotong University", "Xi'an Jiao Tong University", "XJTU"])
_add_aliases("Sun Yat-sen University", ["Sun Yat-sen University", "Sun Yat-Sen University", "SUN YAT-SEN UNIVERSITY", "SYSU", "Sun Yatsen University"])
_add_aliases("University of Electronic Science and Technology of China", ["University of Electronic Science and Technology of China", "UESTC"])
_add_aliases("Beijing Institute of Technology", ["Beijing Institute of Technology", "BIT"])
_add_aliases("Beijing University of Posts and Telecommunications", [
    "Beijing University of Posts and Telecommunications",
    "Beijing University of Post and Telecommunications", "BUPT",
])
_add_aliases("Northwestern Polytechnical University", [
    "Northwestern Polytechnical University", "Northwest Polytechnical University",
    "Northwest Polytechnical University Xi'an", "Northwestern Polytechnical University Xi'an", "NWPU", "NPU",
])
_add_aliases("Tongji University", ["Tongji University"])
_add_aliases("Southeast University", ["Southeast University", "SEU"])
_add_aliases("Tianjin University", ["Tianjin University", "TJU"])
_add_aliases("East China Normal University", ["East China Normal University", "ECNU"])
_add_aliases("Xiamen University", ["Xiamen University", "XMU"])
_add_aliases("South China University of Technology", ["South China University of Technology", "SCUT"])
_add_aliases("National University of Defense Technology", ["National University of Defense Technology", "NUDT"])
_add_aliases("Westlake University", ["Westlake University"])
_add_aliases("ShanghaiTech University", ["ShanghaiTech University", "ShanghaiTech", "Shanghaitech University"])
_add_aliases("Southern University of Science and Technology", ["Southern University of Science and Technology", "SUSTech", "SUSTECH"])
_add_aliases("Xidian University", ["Xidian University"])
_add_aliases("Sichuan University", ["Sichuan University", "SCU"])
_add_aliases("Nankai University", ["Nankai University", "NKU"])
_add_aliases("The Hong Kong University of Science and Technology (Guangzhou)", [
    "The Hong Kong University of Science and Technology (Guangzhou)",
    "Hong Kong University of Science and Technology (Guangzhou)",
    "HKUST (Guangzhou)", "HKUST(GZ)", "HKUST-GZ", "HKUST Guangzhou",
    "The Hong Kong University of Science and Technology, Guangzhou",
])
_add_aliases("The Chinese University of Hong Kong, Shenzhen", [
    "The Chinese University of Hong Kong, Shenzhen",
    "Chinese University of Hong Kong, Shenzhen",
    "The Chinese University of Hong Kong (Shenzhen)",
    "Chinese University of Hong Kong (Shenzhen)",
    "CUHK-Shenzhen", "CUHK(SZ)", "CUHK (Shenzhen)", "CUHKSZ",
])
_add_aliases("The Chinese University of Hong Kong", [
    "The Chinese University of Hong Kong", "Chinese University of Hong Kong", "CUHK",
    "The Chinese University of Hong Kong (CUHK)",
])
_add_aliases("The Hong Kong University of Science and Technology", [
    "The Hong Kong University of Science and Technology",
    "Hong Kong University of Science and Technology", "HKUST",
    "The Hong Kong University of Science and Technology (HKUST)",
])
_add_aliases("The University of Hong Kong", ["The University of Hong Kong", "University of Hong Kong", "HKU"])
_add_aliases("City University of Hong Kong", ["City University of Hong Kong", "CityU", "CityUHK", "City University of Hong Kong (Dongguan)"])
_add_aliases("The Hong Kong Polytechnic University", ["The Hong Kong Polytechnic University", "Hong Kong Polytechnic University", "PolyU", "HKPolyU"])
_add_aliases("Hong Kong Baptist University", ["Hong Kong Baptist University", "HKBU"])
_add_aliases("National University of Singapore", ["National University of Singapore", "NUS"])
_add_aliases("Nanyang Technological University", ["Nanyang Technological University", "NTU", "Nanyang Technological University, Singapore", "NTU Singapore"])
_add_aliases("Singapore Management University", ["Singapore Management University", "SMU"])
_add_aliases("Singapore University of Technology and Design", ["Singapore University of Technology and Design", "SUTD"])
_add_aliases("KAIST", [
    "KAIST", "Korea Advanced Institute of Science & Technology",
    "Korea Advanced Institute of Science and Technology",
    "Korea Advanced Institute of Science and Technology (KAIST)",
    "KAIST AI", "Kim Jaechul Graduate School of AI, KAIST",
])
_add_aliases("Seoul National University", ["Seoul National University", "SNU"])
_add_aliases("Yonsei University", ["Yonsei University"])
_add_aliases("Korea University", ["Korea University"])
_add_aliases("POSTECH", ["POSTECH", "Pohang University of Science and Technology", "Pohang University of Science & Technology"])
_add_aliases("Sungkyunkwan University", ["Sungkyunkwan University", "SKKU"])
_add_aliases("The University of Tokyo", ["The University of Tokyo", "University of Tokyo", "UTokyo"])
_add_aliases("Mohamed bin Zayed University of Artificial Intelligence", [
    "Mohamed bin Zayed University of Artificial Intelligence", "MBZUAI",
    "Mohamed bin Zayed University of Artificial Intelligence (MBZUAI)",
])
_add_aliases("King Abdullah University of Science and Technology", [
    "King Abdullah University of Science and Technology", "KAUST",
    "King Abdullah University of Science and Technology (KAUST)",
])
_add_aliases("Technion - Israel Institute of Technology", [
    "Technion", "Technion - Israel Institute of Technology", "Technion Israel Institute of Technology",
])
_add_aliases("Tel Aviv University", ["Tel Aviv University", "TAU"])
_add_aliases("Stanford University", ["Stanford University", "Stanford", "Stanford Univ"])
_add_aliases("Massachusetts Institute of Technology", [
    "Massachusetts Institute of Technology", "MIT", "MIT CSAIL", "CSAIL, MIT",
    "Massachusetts Institute of Technology (MIT)", "MIT-IBM",
])
CURATED_ALIASES.pop(norm_key("MIT-IBM"), None)
_add_aliases("Carnegie Mellon University", [
    "Carnegie Mellon University", "CMU", "Carnegie Mellon",
    "Carnegie Mellon University (CMU)", "CMU LTI", "CMU Robotics Institute",
])
_add_aliases("University of California, Berkeley", [
    "University of California, Berkeley", "UC Berkeley", "UCB", "University of California Berkeley",
    "University of California at Berkeley", "Berkeley", "BAIR", "UC Berkeley BAIR",
    "University of California - Berkeley",
])
_add_aliases("University of California, San Diego", [
    "University of California, San Diego", "UC San Diego", "UCSD", "University of California San Diego",
    "University of California - San Diego", "University of California at San Diego",
])
_add_aliases("University of California, Los Angeles", [
    "University of California, Los Angeles", "UCLA", "UC Los Angeles", "University of California Los Angeles",
    "University of California - Los Angeles", "University of California at Los Angeles",
])
_add_aliases("University of California, Santa Barbara", [
    "University of California, Santa Barbara", "UCSB", "UC Santa Barbara", "University of California Santa Barbara",
    "University of California - Santa Barbara",
])
_add_aliases("University of California, Irvine", [
    "University of California, Irvine", "UCI", "UC Irvine", "University of California Irvine",
    "University of California - Irvine",
])
_add_aliases("University of California, Davis", [
    "University of California, Davis", "UC Davis", "UCD", "University of California Davis",
    "University of California - Davis",
])
_add_aliases("University of California, Santa Cruz", [
    "University of California, Santa Cruz", "UCSC", "UC Santa Cruz", "University of California Santa Cruz",
])
_add_aliases("University of California, Riverside", [
    "University of California, Riverside", "UCR", "UC Riverside", "University of California Riverside",
])
_add_aliases("University of California, Merced", [
    "University of California, Merced", "UC Merced", "University of California Merced",
])
_add_aliases("University of California, San Francisco", [
    "University of California, San Francisco", "UCSF", "UC San Francisco", "University of California San Francisco",
])
_add_aliases("University of Illinois Urbana-Champaign", [
    "University of Illinois Urbana-Champaign", "University of Illinois at Urbana-Champaign",
    "University of Illinois, Urbana-Champaign", "University of Illinois - Urbana-Champaign",
    "UIUC", "U of I Urbana-Champaign", "University of Illinois at Urbana Champaign",
])
_add_aliases("Georgia Institute of Technology", ["Georgia Institute of Technology", "Georgia Tech", "GaTech"])
_add_aliases("New York University", ["New York University", "NYU", "NYU Courant", "NYU Tandon", "New York University Abu Dhabi", "NYU Shanghai"])  # Keep Abu Dhabi / Shanghai? Actually NYU Abu Dhabi is in UAE - let's keep NYU Abu Dhabi & NYU Shanghai separate if ROR has them!
CURATED_ALIASES.pop(norm_key("New York University Abu Dhabi"), None)
CURATED_ALIASES.pop(norm_key("NYU Shanghai"), None)
_add_aliases("Princeton University", ["Princeton University", "Princeton"])
_add_aliases("Harvard University", ["Harvard University", "Harvard", "Harvard Medical School", "Harvard SEAS"])
_add_aliases("Columbia University", ["Columbia University", "Columbia University in the City of New York", "Columbia"])
_add_aliases("University of Washington", ["University of Washington", "UW", "UW Seattle", "University of Washington, Seattle", "University of Washington Seattle", "Paul G. Allen School of Computer Science & Engineering, University of Washington"])
_add_aliases("University of Michigan", [
    "University of Michigan", "University of Michigan - Ann Arbor", "University of Michigan, Ann Arbor",
    "University of Michigan Ann Arbor", "UMich", "U-M",
])
_add_aliases("Cornell University", ["Cornell University", "Cornell", "Cornell Tech"])
_add_aliases("University of Pennsylvania", ["University of Pennsylvania", "UPenn", "Penn", "University of Pennsylvania, Philadelphia"])
_add_aliases("The University of Texas at Austin", [
    "The University of Texas at Austin", "University of Texas at Austin", "UT Austin",
    "University of Texas, Austin", "UT-Austin", "University of Texas Austin",
])
_add_aliases("University of Southern California", ["University of Southern California", "USC", "USC Information Sciences Institute", "USC ISI"])
_add_aliases("Johns Hopkins University", ["Johns Hopkins University", "JHU", "Johns Hopkins"])
_add_aliases("Purdue University", ["Purdue University", "Purdue University, West Lafayette", "Purdue University West Lafayette", "Purdue"])
_add_aliases("Yale University", ["Yale University", "Yale"])
_add_aliases("University of Maryland, College Park", [
    "University of Maryland, College Park", "University of Maryland", "UMD",
    "University of Maryland at College Park", "University of Maryland - College Park", "UMD College Park",
])
_add_aliases("University of Wisconsin-Madison", [
    "University of Wisconsin-Madison", "University of Wisconsin - Madison", "University of Wisconsin, Madison",
    "University of Wisconsin Madison", "UW-Madison", "UW Madison",
])
_add_aliases("Texas A&M University", [
    "Texas A&M University", "Texas A&M University - College Station", "Texas A&M University, College Station",
    "Texas A&M", "TAMU", "Texas A&M University College Station",
])
_add_aliases("The Ohio State University", [
    "The Ohio State University", "Ohio State University", "Ohio State University, Columbus",
    "The Ohio State University, Columbus", "OSU", "Ohio State",
])
_add_aliases("University of Chicago", ["University of Chicago", "The University of Chicago", "UChicago"])
_add_aliases("Duke University", ["Duke University", "Duke"])
_add_aliases("Northwestern University", ["Northwestern University", "Northwestern University, Evanston"])
_add_aliases("University of North Carolina at Chapel Hill", [
    "University of North Carolina at Chapel Hill", "UNC Chapel Hill", "UNC-Chapel Hill", "UNC",
    "University of North Carolina, Chapel Hill", "The University of North Carolina at Chapel Hill",
])
_add_aliases("University of Virginia", ["University of Virginia", "University of Virginia, Charlottesville", "UVA", "University of Virginia - Charlottesville"])
_add_aliases("Pennsylvania State University", ["Pennsylvania State University", "Penn State University", "Penn State", "PSU", "The Pennsylvania State University", "Pennsylvania State University - University Park"])
_add_aliases("Virginia Tech", ["Virginia Tech", "Virginia Polytechnic Institute and State University", "Virginia Polytechnic Institute & State University"])
_add_aliases("California Institute of Technology", ["California Institute of Technology", "Caltech", "CalTech"])
_add_aliases("University of Massachusetts Amherst", [
    "University of Massachusetts Amherst", "University of Massachusetts at Amherst",
    "University of Massachusetts, Amherst", "UMass Amherst", "UMass", "University of Massachusetts - Amherst",
])
_add_aliases("Rutgers University", ["Rutgers University", "Rutgers, The State University of New Jersey", "Rutgers University - New Brunswick", "Rutgers University, New Brunswick", "Rutgers"])
_add_aliases("Northeastern University", ["Northeastern University", "Northeastern University, Boston"])
_add_aliases("University of Minnesota", ["University of Minnesota", "University of Minnesota, Twin Cities", "University of Minnesota - Twin Cities", "University of Minnesota Twin Cities", "UMN"])
_add_aliases("University of Toronto", ["University of Toronto", "UofT", "U of T"])
_add_aliases("University of Waterloo", ["University of Waterloo", "UWaterloo"])
_add_aliases("University of British Columbia", ["University of British Columbia", "The University of British Columbia", "UBC"])
_add_aliases("McGill University", ["McGill University", "McGill"])
_add_aliases("Université de Montréal", ["Université de Montréal", "Universite de Montreal", "University of Montreal", "UdeM"])
_add_aliases("University of Alberta", ["University of Alberta", "UAlberta"])
_add_aliases("University of Oxford", ["University of Oxford", "Oxford University", "Oxford"])
_add_aliases("University of Cambridge", ["University of Cambridge", "Cambridge University", "Cambridge"])
_add_aliases("Imperial College London", ["Imperial College London", "Imperial College", "Imperial College of Science, Technology and Medicine"])
_add_aliases("University College London", ["University College London", "UCL", "University College London, University of London", "UCL, University of London"])
_add_aliases("University of Edinburgh", ["University of Edinburgh", "The University of Edinburgh"])
_add_aliases("ETH Zurich", [
    "ETH Zurich", "ETH Zürich", "ETHZ", "ETHZ - ETH Zurich", "ETHZ - ETH Zürich",
    "ETH", "Swiss Federal Institute of Technology Zurich", "ETH Zurich - Swiss Federal Institute of Technology",
    "Eidgenössische Technische Hochschule Zürich", "ETH AI Center",
])
_add_aliases("EPFL", [
    "EPFL", "EPFL - EPF Lausanne", "EPF Lausanne", "École Polytechnique Fédérale de Lausanne",
    "Ecole Polytechnique Federale de Lausanne", "Swiss Federal Institute of Technology Lausanne",
    "Swiss Federal Institute of Technology in Lausanne",
])
_add_aliases("Technical University of Munich", [
    "Technical University of Munich", "Technical University Munich", "Technische Universität München", "Technische Universitat Munchen",
    "TU Munich", "TUM", "TU München", "Munich Center for Machine Learning",
])
CURATED_ALIASES.pop(norm_key("Munich Center for Machine Learning"), None)
_add_aliases("LMU Munich", [
    "LMU Munich", "Ludwig-Maximilians-Universität München", "Ludwig Maximilian University of Munich",
    "LMU München", "LMU", "Ludwig-Maximilians-Universitat Munchen",
])
_add_aliases("University of Tübingen", [
    "University of Tübingen", "University of Tuebingen", "University of Tubingen",
    "Eberhard Karls Universität Tübingen", "Eberhard Karls University of Tübingen",
    "Tübingen AI Center", "Tuebingen AI Center",
])
_add_aliases("Humboldt-Universität zu Berlin", [
    "Humboldt-Universität zu Berlin", "Humboldt University of Berlin", "Humboldt University Berlin",
    "Humboldt-Universitat zu Berlin", "HU Berlin",
])
_add_aliases("Technical University of Berlin", ["Technical University of Berlin", "Technische Universität Berlin", "TU Berlin"])
_add_aliases("RWTH Aachen University", ["RWTH Aachen University", "RWTH Aachen"])
_add_aliases("Karlsruhe Institute of Technology", ["Karlsruhe Institute of Technology", "KIT"])
_add_aliases("École Normale Supérieure", [
    "École Normale Supérieure", "Ecole Normale Superieure", "ENS Paris", "ENS",
    "École normale supérieure", "École Normale Supérieure - PSL", "ENS - PSL",
])
_add_aliases("École Polytechnique", ["École Polytechnique", "Ecole Polytechnique", "Institut Polytechnique de Paris"])
CURATED_ALIASES.pop(norm_key("Institut Polytechnique de Paris"), None)
_add_aliases("Sorbonne University", ["Sorbonne University", "Sorbonne Université", "Sorbonne Universite"])
_add_aliases("Université Paris-Saclay", ["Université Paris-Saclay", "Universite Paris-Saclay", "University of Paris-Saclay", "Paris-Saclay University"])
_add_aliases("PSL University", ["PSL University", "Université PSL", "PSL Research University", "Paris Sciences et Lettres"])
_add_aliases("The University of Sydney", ["The University of Sydney", "University of Sydney", "USYD"])
_add_aliases("University of Melbourne", ["University of Melbourne", "The University of Melbourne", "UniMelb"])
_add_aliases("Monash University", ["Monash University"])
_add_aliases("University of New South Wales", ["University of New South Wales", "UNSW", "UNSW Sydney", "University of New South Wales Sydney"])
_add_aliases("Australian National University", ["Australian National University", "The Australian National University", "ANU"])
_add_aliases("Delft University of Technology", ["Delft University of Technology", "TU Delft"])
_add_aliases("University of Amsterdam", ["University of Amsterdam", "UvA"])
_add_aliases("Independent Researcher", [
    "Independent", "Independent Researcher", "Independent researcher", "Self-employed",
    "Unaffiliated", "Freelance", "Personal", "None", "N/A", "Individual",
])
# Additional verified aliases from 2026 audit
_add_aliases("Xidian University", ["Xi'an University of Electronic Science and Technology", "Xidian Univ"])
_add_aliases("ETH Zurich", ["Swiss Federal Institute of Technology", "Swiss Federal Institute of Technology in Zurich"])
_add_aliases("Meta", ["FAIR at Meta", "Meta Inc", "Meta Inc."])
_add_aliases("Ant Group", ["Ant International"])
_add_aliases("ServiceNow", ["ServiceNow Inc", "ServiceNow Inc."])
_add_aliases("Didi Chuxing", ["Didi International Business Group"])
_add_aliases("China Mobile", ["China Mobile Communications Company Limited Research Institute", "China Mobile Research"])
_add_aliases("JPMorgan Chase", ["J.P. Morgan Chase", "JPMorganChase"])
_add_aliases("Tencent", ["LIGHTSPEED STUDIOS", "Lightspeed Studios", "WeChat", "WeChat AI"])
_add_aliases("CISPA Helmholtz Center for Information Security", ["CISPA Helmholtz Center", "CISPA Helmholtz"])
_add_aliases("DFKI", ["German Research Center for AI", "German Research Center for Artificial Intelligence (DFKI)"])
_add_aliases("Max Planck Society", ["MPI for Intelligent Systems Tübingen", "MPI for Intelligent Systems Tuebingen", "Max-Planck Institute", "Max Planck Institute for Intelligent Systems, Tübingen"])
_add_aliases("University of Pennsylvania", ["The Wharton School", "Wharton School", "The Wharton School, University of Pennsylvania"])
_add_aliases("University of California, Los Angeles", ["UCLA Computer Science Department"])
_add_aliases("Cornell University", ["Weill Cornell Medicine", "Weill Cornell Medicine, Cornell University"])
_add_aliases("Northwestern University", ["Northwestern"])
_add_aliases("Tsinghua University", ["Tsinghua Univ.", "Institute for AI Industry Research (AIR), Tsinghua University"])
_add_aliases("The Hong Kong Polytechnic University", ["The Hong Kong Polytechnic Univ", "The Hong Kong Polytechnic Univ."])
_add_aliases("Together AI", ["Together AI", "Together.ai", "Together Computer"])
_add_aliases("Capital One", ["Capital One", "CapitalOne", "Capital One Research"])
_add_aliases("appliedAI Institute", ["Applied AI Institute", "appliedAI", "appliedAI Institute for Europe"])
_add_aliases("INSAIT", [
    "INSAIT", "INSAIT Sofia", "INSAIT, Sofia University",
    "Institute for Computer Science, Artificial Intelligence and Technology",
    "INSAIT - Institute for Computer Science, Artificial Intelligence and Technology",
])
_add_aliases("King's College London", ["King's College London", "King's College London, University of London", "KCL"])
_add_aliases("Indian Institute of Science", ["Indian Institute of Science", "Indian Institute of Science Bangalore", "Indian Institute of Science, Bangalore", "IISc", "IISc Bangalore"])
_add_aliases("HSE University", ["HSE University", "Higher School of Economics", "National Research University Higher School of Economics", "HSE"])
_add_aliases("University of Adelaide", ["University of Adelaide", "The University of Adelaide"])
_add_aliases("Sapienza University of Rome", ["Sapienza University of Rome", "University of Roma \"La Sapienza\"", "University of Rome La Sapienza", "Sapienza Università di Roma"])
_add_aliases("AIRI (Artificial Intelligence Research Institute)", ["AIRI", "Moscow Independent Research Institute of Artificial Intelligence"])
_add_aliases("Shanghai Academy of Artificial Intelligence for Science", ["Shanghai Academy of Artificial Intelligence for Science", "SAIS"])
_add_aliases("RMIT University", ["RMIT University", "Royal Melbourne Institute of Technology", "RMIT"])
_add_aliases("Lenovo", ["Lenovo", "Lenovo Group Limited", "Lenovo Research", "Lenovo AI Lab"])
_add_aliases("Pluralis Research", ["Pluralis Research"])
_add_aliases("Yandex", ["Yandex", "Yandex Research"])
_add_aliases("China University of Petroleum", ["China University of Petroleum", "China University of Petroleum (Beijing)", "China University of Petroleum (East China)"])
_add_aliases("UK AI Security Institute", ["UK AI Security Institute", "UK AI Safety Institute", "AI Security Institute"])
_add_aliases("Morgan Stanley", ["Morgan Stanley"])
_add_aliases("InstaDeep", ["InstaDeep", "InstaDeep Ltd"])
_add_aliases("University at Buffalo", ["University at Buffalo", "State University of New York at Buffalo", "SUNY Buffalo", "University at Buffalo, SUNY"])
_add_aliases("University at Albany", ["University at Albany", "State University of New York at Albany", "SUNY Albany"])
_add_aliases("Layer 6 AI", ["Layer 6 AI", "Layer 6"])
_add_aliases("Lambda", ["Lambda", "Lambda Labs"])
_add_aliases("International Digital Economy Academy", ["International Digital Economy Academy", "IDEA", "IDEA Research"])
_add_aliases("Politecnico di Milano", ["Politecnico di Milano", "Polytechnic Institute of Milan", "Polytechnic University of Milan"])
_add_aliases("Politecnico di Torino", ["Politecnico di Torino", "Polytechnic Institute of Turin", "Polytechnic University of Turin"])
_add_aliases("Accenture", ["Accenture", "Accenture Labs"])
_add_aliases("China University of Mining and Technology", ["China University of Mining and Technology", "China University of Mining Technology - Xuzhou", "China University of Mining and Technology-Beijing"])
_add_aliases("Earth Species Project", ["Earth Species Project"])
_add_aliases("Criteo", ["Criteo", "Criteo AI Lab"])
_add_aliases("SK Telecom", ["SK Telecom", "SKT"])
_add_aliases("MATS (ML Alignment & Theory Scholars)", ["MATS", "MATS Research"])
_add_aliases("Handshake", ["Handshake", "Handshake AI"])
_add_aliases("Hewlett Packard Enterprise", ["Hewlett Packard Enterprise", "HPE", "Hewlett Packard Labs"])
_add_aliases("Forschungszentrum Jülich", ["Forschungszentrum Jülich", "Forschungszentrum Juelich", "Forschungszentrum Juelich GmbH"])
_add_aliases("Megvii", ["Megvii", "Megvii Technology", "Megvii Technology Inc.", "Megvii Research", "MEGVII"])
_add_aliases("United Imaging Intelligence", ["United Imaging Intelligence", "UII"])
_add_aliases("Kyutai", ["Kyutai"])
_add_aliases("EleutherAI", ["EleutherAI"])
_add_aliases("Visa", ["Visa", "VISA", "Visa Research"])
_add_aliases("CEA", ["CEA", "CEA List", "CEA-List", "Université Paris-Saclay, CEA"])
_add_aliases("Qihoo 360", ["Qihoo 360", "360 AI Research"])
_add_aliases("AstraZeneca", ["AstraZeneca"])
_add_aliases("Lawrence Berkeley National Laboratory", ["Lawrence Berkeley National Laboratory", "Lawrence Berkeley National Lab", "LBNL"])
_add_aliases("Lawrence Livermore National Laboratory", ["Lawrence Livermore National Laboratory", "Lawrence Livermore National Lab", "Lawrence Livermore National Labs", "LLNL"])
_add_aliases("Electronics and Telecommunications Research Institute", ["ETRI", "Electronics and Telecommunications Research Institute"])
_add_aliases("Shenzhen Loop Area Institute", ["Shenzhen Loop Area Institute"])
_add_aliases("KTH Royal Institute of Technology", ["KTH Royal Institute of Technology", "KTH"])
_add_aliases("Qatar Computing Research Institute", ["Qatar Computing Research Institute", "QCRI"])
_add_aliases("Midea Group", ["Midea Group", "Midea"])
_add_aliases("Redwood Research", ["Redwood Research"])
_add_aliases("Prior Labs", ["Prior Labs", "PriorLabs", "Prior Labs GmbH"])
_add_aliases("Lila Sciences", ["Lila Sciences"])
_add_aliases("Gwangju Institute of Science and Technology", ["Gwangju Institute of Science and Technology", "GIST"])
_add_aliases("École de technologie supérieure", ["École de technologie supérieure", "ETS Montreal", "ÉTS Montréal"])
_add_aliases("Thinking Machines Lab", ["Thinking Machines Lab"])
_add_aliases("University of Illinois Chicago", ["University of Illinois Chicago", "University of Illinois at Chicago", "UIC"])
_add_aliases("Chan Zuckerberg Biohub", ["Chan Zuckerberg Biohub", "Chan Zuckerberg Biohub Network", "Chan Zuckerberg Initiative"])
_add_aliases("Meitu", ["Meitu", "Meitu Inc", "Meitu Inc.", "Beijing Meitu Home Technology Co., Ltd."])
_add_aliases("Nokia Bell Labs", ["Nokia Bell Labs", "Bell Labs", "Nokia"])
_add_aliases("University of Vienna", ["University of Vienna", "Universität Wien", "Universität Vienna"])
_add_aliases("Canva", ["Canva"])
_add_aliases("LY Corporation", ["LY Corporation"])
_add_aliases("Vietnam National University", ["Vietnam National University", "VNU"])
_add_aliases("Valeo", ["Valeo", "Valeo.ai"])
_add_aliases("KT Corporation", ["KT Corporation", "Korea Telecom", "Korea Telecom Research"])
_add_aliases("Bloomberg", ["Bloomberg", "Bloomberg LP", "Bloomberg AI"])
_add_aliases("JetBrains", ["JetBrains", "JetBrains Research"])
_add_aliases("SISSA", ["SISSA", "International Higher School for Advanced Studies Trieste", "International School for Advanced Studies"])
_add_aliases("XPeng Motors", ["XPeng Motors", "XPeng", "Xpeng"])
_add_aliases("SambaNova Systems", ["SambaNova Systems", "Sambanova Systems", "SambaNova"])
_add_aliases("FAR.AI", ["FAR.AI", "FAR AI"])
_add_aliases("Zhongguancun Laboratory", ["Zhongguancun Laboratory"])
_add_aliases("Washington University in St. Louis", ["Washington University in St. Louis", "Washington University, Saint Louis", "Washington University in Saint Louis", "WashU", "WUSTL"])
_add_aliases("UiT The Arctic University of Norway", ["UiT The Arctic University of Norway", "University of Tromsø", "University of Tromso"])
_add_aliases("Fundação Getulio Vargas", ["Fundação Getulio Vargas", "FGV EMAp", "FGV"])
_add_aliases("UiPath", ["UiPath"])
_add_aliases("Recursion", ["Recursion", "Recursion Pharmaceuticals"])
_add_aliases("DeepWisdom", ["DeepWisdom"])
_add_aliases("LawZero", ["LawZero"])
_add_aliases("AMI Labs", ["AMI Labs", "AmiLabs", "Advanced Machine Intelligence"])
_add_aliases("Guangdong Laboratory of Artificial Intelligence and Digital Economy (SZ)", ["Guangdong Laboratory of Artificial Intelligence and Digital Economy (SZ)"])
_add_aliases("Beijing Innovation Center of Humanoid Robotics", ["Beijing Innovation Center of Humanoid Robotics"])
_add_aliases("Changan Automobile", ["Changan Automobile"])
_add_aliases("AITRICS", ["AITRICS"])
_add_aliases("Zhongguancun Institute of Artificial Intelligence", ["Zhongguancun Institute of Artificial Intelligence"])
_add_aliases("NOVA University Lisbon", ["NOVA University Lisbon", "NOVA School of Science and Technology"])
_add_aliases("Thoughtworks", ["Thoughtworks"])
_add_aliases("AIG", ["AIG"])
_add_aliases("Terray Therapeutics", ["Terray Therapeutics"])
_add_aliases("BigHat Biosciences", ["BigHat Biosciences"])
_add_aliases("Prolific", ["Prolific"])
_add_aliases("University of Toronto", ["UToronto", "U of Toronto"])
_add_aliases("Max Planck Society", ["MPI", "MPI Intelligent Systems", "Max Planck Research School for Intelligent Systems", "IMPRS-IS"])
_add_aliases("MATS (ML Alignment & Theory Scholars)", ["ML Alignment & Theory Scholars", "ML Alignment and Theory Scholars"])
_add_aliases("Technical University of Berlin", ["TUB", "TU-Berlin"])
_add_aliases("Zuse Institute Berlin", ["Zuse Institute Berlin", "ZIB"])
_add_aliases("University of Freiburg", ["University of Freiburg", "Uni Freiburg", "Albert-Ludwigs-Universität Freiburg", "University of Freiburg, Germany"])
_add_aliases("University of Potsdam", ["University of Potsdam", "Uni Potsdam", "Universität Potsdam"])
_add_aliases("OpenEuroLLM", ["OpenEuroLLM"])
_add_aliases("XTX Markets", ["XTX Markets"])
_add_aliases("Pruna AI", ["Pruna AI"])
_add_aliases("Flower Labs", ["Flower Labs"])
_add_aliases("Neural Magic", ["Neural Magic", "Neural Magic, Inc."])
_add_aliases("Applied Intuition", ["Applied Intuition", "Applied Intuition, Inc."])
_add_aliases("Eli Lilly", ["Eli Lilly", "Eli Lilly and Company"])
_add_aliases("Johnson & Johnson", ["Johnson & Johnson", "Johnson and Johnson"])
_add_aliases("AT&T", ["AT&T", "AT&T Labs", "AT&T Research"])
_add_aliases("Cisco", ["Cisco Foundation AI"])
_add_aliases("Vivo", ["vivo Mobile Communication Co., Ltd.", "vivo Mobile Communication Co., Ltd", "vivo Mobile Communication (Hangzhou) Co., Ltd.", "Hangzhou VIVO Information Technology Co., Ltd", "iQOO Software Technology (Shanghai) Co., Ltd."])
_add_aliases("NTT", ["NTT, Inc."])
_add_aliases("Lambda", ["Lambda, Inc"])
_add_aliases("Fujitsu", ["Fujitsu Research and Development Center Co. Ltm.", "Fujitsu Research and Development Center"])
_add_aliases("China Mobile", ["China Mobile Communications Group Co., Ltd", "China Mobile Communications Group"])
_add_aliases("China Telecom", ["China Telecom Corporation Ltd. Data&AI Technology Company"])
_add_aliases("Rutgers University", ["Rutgers University, Newark", "Rutgers University - Newark"])
_add_aliases("CISPA Helmholtz Center for Information Security", ["SprintML"])
_add_aliases("Institute of Science Tokyo", ["Institute of Science Tokyo", "Tokyo Institute of Technology", "Tokyo Tech"])
_add_aliases("Hanyang University", ["Hanyang University", "Hanyang Universty"])
_add_aliases("Ben-Gurion University of the Negev", ["Ben-Gurion University of the Negev", "Ben Gurion University", "Ben-Gurion University"])
_add_aliases("Horizon Robotics", ["Horizon Robotics", "Horizon Robotics (China)"])
_add_aliases("Cerebras Systems", ["Cerebras Systems", "Cerebras Systems (United States)", "Cerebras"])
_add_aliases("Mitsubishi Electric", ["Mitsubishi Electric", "Mitsubishi Electric Research Laboratories", "Mitsubishi Electric Research Laboratories (United States)", "MERL"])
_add_aliases("Toyota", ["Woven by Toyota"])
_add_aliases("Aleph Alpha", ["Aleph Alpha"])
_add_aliases("AgiBot", ["AgiBot"])
_add_aliases("Patronus AI", ["Patronus AI"])
_add_aliases("Disney Research Studios", ["Disney Research Studios"])
_add_aliases("Liquid AI", ["Liquid AI"])
_add_aliases("Transluce", ["Transluce"])
_add_aliases("Capital Fund Management", ["Capital Fund Management"])
_add_aliases("Skywork AI", ["Skywork AI"])
_add_aliases("Guangdong Laboratory of Artificial Intelligence and Digital Economy (SZ)", ["Guangdong Laboratory of Artificial Intelligence and Digital Economy (Shenzhen)"])

# Pure subunit / generic-only strings that must NEVER count as a separate affiliation
# when paired with a real institution (only become Unknown / Unaffiliated if nothing else resolves!)
NOISE_ONLY_FRAGMENTS = {
    "department of computer science",
    "computer science department",
    "electrical engineering and computer science department",
    "department of electrical engineering and computer science",
    "department of electrical and computer engineering",
    "department of mathematics",
    "department of statistics",
    "school of computer science",
    "school of artificial intelligence",
    "college of computing",
    "university",
    "institute",
    "research",
    "ai lab",
    "axxx",
    "anonymous",
    "n a",
    "none",
    "null",
    "unknown",
}

# Curated email domains for major tech companies, labs, and universities whose email domain
# differs from or isn't listed in ROR
CURATED_EMAIL_DOMAINS = {
    "google.com": "Google",
    "deepmind.com": "Google",
    "microsoft.com": "Microsoft",
    "meta.com": "Meta",
    "fb.com": "Meta",
    "amazon.com": "Amazon",
    "apple.com": "Apple",
    "nvidia.com": "NVIDIA",
    "ibm.com": "IBM",
    "adobe.com": "Adobe",
    "openai.com": "OpenAI",
    "anthropic.com": "Anthropic",
    "scale.com": "Scale AI",
    "qualcomm.com": "Qualcomm",
    "qti.qualcomm.com": "Qualcomm",
    "intel.com": "Intel",
    "salesforce.com": "Salesforce",
    "x.ai": "xAI",
    "huggingface.co": "Hugging Face",
    "cohere.com": "Cohere",
    "mistral.ai": "Mistral AI",
    "snap.com": "Snap",
    "netflix.com": "Netflix",
    "uber.com": "Uber",
    "databricks.com": "Databricks",
    "snowflake.com": "Snowflake",
    "amd.com": "AMD",
    "oracle.com": "Oracle",
    "cisco.com": "Cisco",
    "jpmchase.com": "JPMorgan Chase",
    "jpmorgan.com": "JPMorgan Chase",
    "waymo.com": "Waymo",
    "tesla.com": "Tesla",
    "linkedin.com": "LinkedIn",
    "servicenow.com": "ServiceNow",
    "roblox.com": "Roblox",
    "spotify.com": "Spotify",
    "sap.com": "SAP",
    "bosch.com": "Bosch",
    "siemens.com": "Siemens",
    "samsung.com": "Samsung",
    "lgresearch.ai": "LG",
    "lge.com": "LG",
    "navercorp.com": "Naver",
    "naverlabs.com": "Naver",
    "krafton.com": "Krafton",
    "sony.com": "Sony",
    "nec-labs.com": "NEC",
    "nec.com": "NEC",
    "ntt.com": "NTT",
    "ntt-research.com": "NTT",
    "fujitsu.com": "Fujitsu",
    "tri.global": "Toyota",
    "sakana.ai": "Sakana AI",
    "preferred.jp": "Preferred Networks",
    "cyberagent.co.jp": "CyberAgent",
    "alibaba-inc.com": "Alibaba Group",
    "alibabacloud.com": "Alibaba Group",
    "bytedance.com": "ByteDance",
    "tiktok.com": "ByteDance",
    "tencent.com": "Tencent",
    "huawei.com": "Huawei",
    "hisilicon.com": "Huawei",
    "baidu.com": "Baidu",
    "antgroup.com": "Ant Group",
    "kuaishou.com": "Kuaishou",
    "meituan.com": "Meituan",
    "xiaomi.com": "Xiaomi",
    "jd.com": "JD.com",
    "xiaohongshu.com": "Xiaohongshu",
    "sensetime.com": "SenseTime",
    "oppo.com": "OPPO",
    "lixiang.com": "Li Auto",
    "deepseek.com": "DeepSeek",
    "zhipuai.cn": "Zhipu AI",
    "moonshot.cn": "Moonshot AI",
    "stepfun.com": "StepFun",
    "minimax.io": "MiniMax",
    "netease.com": "NetEase",
    "didiglobal.com": "Didi Chuxing",
    "iflytek.com": "iFLYTEK",
    "vivo.com": "Vivo",
    "bilibili.com": "Bilibili",
    "chinamobile.com": "China Mobile",
    "chinatelecom.cn": "China Telecom",
    "sea.com": "Sea AI Lab",
    "shopee.com": "Shopee",
    "pjlab.org.cn": "Shanghai Artificial Intelligence Laboratory",
    "baai.ac.cn": "Beijing Academy of Artificial Intelligence",
    "pcl.ac.cn": "Peng Cheng Laboratory",
    "bigai.ai": "Beijing Institute for General Artificial Intelligence",
    "allenai.org": "Allen Institute for AI",
    "mila.quebec": "Mila - Quebec AI Institute",
    "vectorinstitute.ai": "Vector Institute",
    "inria.fr": "Inria",
    "cnrs.fr": "CNRS",
    "mpg.de": "Max Planck Society",
    "mpi-sws.org": "Max Planck Society",
    "mpi-inf.mpg.de": "Max Planck Society",
    "cispa.de": "CISPA Helmholtz Center for Information Security",
    "riken.jp": "RIKEN",
    "a-star.edu.sg": "A*STAR",
    "turing.ac.uk": "Alan Turing Institute",
    "tii.ae": "Technology Innovation Institute",
    "flatironinstitute.org": "Flatiron Institute",
    "broadinstitute.org": "Broad Institute",
    "csiro.au": "CSIRO",
    "dfki.de": "DFKI",
    "fraunhofer.de": "Fraunhofer Society",
    "idiap.ch": "Idiap Research Institute",
    "ist.ac.at": "ISTA (Institute of Science and Technology Austria)",
    "priorlabs.ai": "Prior Labs",
    "insait.ai": "INSAIT",
    "together.xyz": "Together AI",
    "together.ai": "Together AI",
    "capitalone.com": "Capital One",
    "instadeep.com": "InstaDeep",
    "criteo.com": "Criteo",
    "bloomberg.net": "Bloomberg",
    "jetbrains.com": "JetBrains",
    "sambanova.ai": "SambaNova Systems",
    "eleuther.ai": "EleutherAI",
    "kyutai.org": "Kyutai",
    "valeo.com": "Valeo",
    "canva.com": "Canva",
    "aleph-alpha.com": "Aleph Alpha",
    "liquid.ai": "Liquid AI",
    "ethz.ch": "ETH Zurich",
    "epfl.ch": "EPFL",
    "mit.edu": "Massachusetts Institute of Technology",
    "stanford.edu": "Stanford University",
    "cmu.edu": "Carnegie Mellon University",
    "berkeley.edu": "University of California, Berkeley",
    "ucla.edu": "University of California, Los Angeles",
    "ucsd.edu": "University of California, San Diego",
    "ucsb.edu": "University of California, Santa Barbara",
    "uci.edu": "University of California, Irvine",
    "ucdavis.edu": "University of California, Davis",
    "ucsc.edu": "University of California, Santa Cruz",
    "ucr.edu": "University of California, Riverside",
    "ucsf.edu": "University of California, San Francisco",
    "illinois.edu": "University of Illinois Urbana-Champaign",
    "gatech.edu": "Georgia Institute of Technology",
    "nyu.edu": "New York University",
    "princeton.edu": "Princeton University",
    "harvard.edu": "Harvard University",
    "columbia.edu": "Columbia University",
    "uw.edu": "University of Washington",
    "washington.edu": "University of Washington",
    "umich.edu": "University of Michigan",
    "cornell.edu": "Cornell University",
    "upenn.edu": "University of Pennsylvania",
    "utexas.edu": "The University of Texas at Austin",
    "usc.edu": "University of Southern California",
    "jhu.edu": "Johns Hopkins University",
    "purdue.edu": "Purdue University",
    "yale.edu": "Yale University",
    "umd.edu": "University of Maryland, College Park",
    "wisc.edu": "University of Wisconsin-Madison",
    "tamu.edu": "Texas A&M University",
    "osu.edu": "The Ohio State University",
    "uchicago.edu": "University of Chicago",
    "duke.edu": "Duke University",
    "northwestern.edu": "Northwestern University",
    "unc.edu": "University of North Carolina at Chapel Hill",
    "virginia.edu": "University of Virginia",
    "psu.edu": "Pennsylvania State University",
    "vt.edu": "Virginia Tech",
    "caltech.edu": "California Institute of Technology",
    "umass.edu": "University of Massachusetts Amherst",
    "rutgers.edu": "Rutgers University",
    "northeastern.edu": "Northeastern University",
    "umn.edu": "University of Minnesota",
    "ucf.edu": "University of Central Florida",
    "utoronto.ca": "University of Toronto",
    "toronto.edu": "University of Toronto",
    "uwaterloo.ca": "University of Waterloo",
    "ubc.ca": "University of British Columbia",
    "mcgill.ca": "McGill University",
    "umontreal.ca": "Université de Montréal",
    "ualberta.ca": "University of Alberta",
    "ox.ac.uk": "University of Oxford",
    "cam.ac.uk": "University of Cambridge",
    "imperial.ac.uk": "Imperial College London",
    "ucl.ac.uk": "University College London",
    "ed.ac.uk": "University of Edinburgh",
    "kcl.ac.uk": "King's College London",
    "tum.de": "Technical University of Munich",
    "lmu.de": "LMU Munich",
    "uni-tuebingen.de": "University of Tübingen",
    "uni-saarland.de": "Saarland University",
    "uni-freiburg.de": "University of Freiburg",
    "tu-berlin.de": "Technical University of Berlin",
    "hu-berlin.de": "Humboldt-Universität zu Berlin",
    "rwth-aachen.de": "RWTH Aachen University",
    "kit.edu": "Karlsruhe Institute of Technology",
    "u-tokyo.ac.jp": "The University of Tokyo",
    "nii.ac.jp": "National Institute of Informatics",
    "kaist.ac.kr": "KAIST",
    "snu.ac.kr": "Seoul National University",
    "yonsei.ac.kr": "Yonsei University",
    "korea.ac.kr": "Korea University",
    "postech.ac.kr": "POSTECH",
    "skku.edu": "Sungkyunkwan University",
    "nus.edu.sg": "National University of Singapore",
    "ntu.edu.sg": "Nanyang Technological University",
    "smu.edu.sg": "Singapore Management University",
    "sutd.edu.sg": "Singapore University of Technology and Design",
    "cuhk.edu.hk": "The Chinese University of Hong Kong",
    "cuhk.edu.cn": "The Chinese University of Hong Kong, Shenzhen",
    "ust.hk": "The Hong Kong University of Science and Technology",
    "hkust-gz.edu.cn": "The Hong Kong University of Science and Technology (Guangzhou)",
    "hku.hk": "The University of Hong Kong",
    "cityu.edu.hk": "City University of Hong Kong",
    "polyu.edu.hk": "The Hong Kong Polytechnic University",
    "hkbu.edu.hk": "Hong Kong Baptist University",
    "tsinghua.edu.cn": "Tsinghua University",
    "pku.edu.cn": "Peking University",
    "zju.edu.cn": "Zhejiang University",
    "sjtu.edu.cn": "Shanghai Jiao Tong University",
    "ustc.edu.cn": "University of Science and Technology of China",
    "fudan.edu.cn": "Fudan University",
    "nju.edu.cn": "Nanjing University",
    "hit.edu.cn": "Harbin Institute of Technology",
    "buaa.edu.cn": "Beihang University",
    "ruc.edu.cn": "Renmin University of China",
    "hust.edu.cn": "Huazhong University of Science and Technology",
    "whu.edu.cn": "Wuhan University",
    "xjtu.edu.cn": "Xi'an Jiaotong University",
    "sysu.edu.cn": "Sun Yat-sen University",
    "uestc.edu.cn": "University of Electronic Science and Technology of China",
    "bit.edu.cn": "Beijing Institute of Technology",
    "bupt.edu.cn": "Beijing University of Posts and Telecommunications",
    "nwpu.edu.cn": "Northwestern Polytechnical University",
    "tongji.edu.cn": "Tongji University",
    "seu.edu.cn": "Southeast University",
    "tju.edu.cn": "Tianjin University",
    "ecnu.edu.cn": "East China Normal University",
    "xmu.edu.cn": "Xiamen University",
    "scut.edu.cn": "South China University of Technology",
    "nudt.edu.cn": "National University of Defense Technology",
    "westlake.edu.cn": "Westlake University",
    "shanghaitech.edu.cn": "ShanghaiTech University",
    "sustech.edu.cn": "Southern University of Science and Technology",
    "xidian.edu.cn": "Xidian University",
    "scu.edu.cn": "Sichuan University",
    "nankai.edu.cn": "Nankai University",
    "bnu.edu.cn": "Beijing Normal University",
    "ucas.ac.cn": "University of Chinese Academy of Sciences",
    "ia.ac.cn": "Chinese Academy of Sciences",
    "ict.ac.cn": "Chinese Academy of Sciences",
    "iscas.ac.cn": "Chinese Academy of Sciences",
    "iie.ac.cn": "Chinese Academy of Sciences",
    "siat.ac.cn": "Chinese Academy of Sciences",
    "amss.ac.cn": "Chinese Academy of Sciences",
    "mbzuai.ac.ae": "Mohamed bin Zayed University of Artificial Intelligence",
    "kaust.edu.sa": "King Abdullah University of Science and Technology",
    "technion.ac.il": "Technion - Israel Institute of Technology",
    "tau.ac.il": "Tel Aviv University",
    "tauex.tau.ac.il": "Tel Aviv University",
}

GENERIC_EMAIL_PROVIDERS = {
    "gmail.com", "googlemail.com", "yahoo.com", "hotmail.com", "outlook.com", "live.com",
    "icloud.com", "me.com", "proton.me", "protonmail.com", "qq.com", "163.com", "126.com",
    "sina.com", "foxmail.com", "yeah.net", "aliyun.com", "naver.com", "daum.net", "hanmail.net",
    "yandex.ru", "mail.ru", "gmx.de", "web.de", "aol.com", "pm.me", "fastmail.com", "hey.com",
}
_add_aliases("Chinese Academy of Sciences", ["Shenzhen Institutes of Advanced Technology", "Shenzhen Institute of Advanced Technology", "Shenyang Institute of Automation", "Academy of Mathematics and Systems Science", "Institute of Software"])


# ---------------------------------------------------------------------------
# Geographic / pure sub-unit noise tokens to drop when split as comma fragments
# ---------------------------------------------------------------------------
GEO_NOISE = {
    # Countries
    "china", "p r china", "pr china", "prc", "peoples republic of china", "mainland china",
    "usa", "us", "u s a", "u s", "united states", "united states of america", "america",
    "uk", "u k", "united kingdom", "great britain", "england", "scotland", "wales",
    "germany", "deutschland", "france", "switzerland", "schweiz", "suisse",
    "canada", "australia", "japan", "south korea", "korea", "republic of korea",
    "singapore", "hong kong", "hong kong sar", "taiwan", "macau", "macao",
    "india", "israel", "italy", "italia", "spain", "espana", "netherlands", "the netherlands", "holland",
    "sweden", "norway", "denmark", "finland", "belgium", "austria", "ireland",
    "poland", "czech republic", "czechia", "portugal", "greece", "hungary", "romania", "turkey", "turkiye",
    "russia", "brazil", "mexico", "argentina", "chile", "colombia", "peru",
    "saudi arabia", "uae", "united arab emirates", "qatar", "iran", "egypt", "south africa",
    "new zealand", "vietnam", "thailand", "malaysia", "indonesia", "philippines", "pakistan", "luxembourg", "estonia", "iceland",
    # US States / abbreviations
    "al", "ak", "az", "ar", "ca", "co", "ct", "de", "fl", "ga", "hi", "id", "il", "in", "ia", "ks", "ky",
    "la", "me", "md", "ma", "mi", "mn", "ms", "mo", "mt", "ne", "nv", "nh", "nj", "nm", "ny", "nc", "nd",
    "oh", "ok", "or", "pa", "ri", "sc", "sd", "tn", "tx", "ut", "vt", "va", "wa", "wv", "wi", "wy", "dc",
    "california", "massachusetts", "new york", "texas", "illinois", "pennsylvania", "washington",
    "new jersey", "north carolina", "michigan", "ohio", "georgia", "maryland", "virginia",
    "colorado", "minnesota", "wisconsin", "indiana", "florida", "arizona", "connecticut", "oregon",
    "ontario", "quebec", "british columbia", "alberta", "nsw", "victoria", "queensland",
    # Major cities appearing as trailing location suffixes
    "beijing", "shanghai", "shenzhen", "hangzhou", "nanjing", "hefei", "wuhan", "chengdu",
    "xian", "xi an", "guangzhou", "tianjin", "harbin", "changsha", "suzhou", "xiamen", "dalian", "chongqing", "jinan", "ningbo", "qingdao", "fuzhou", "kunming", "zhuhai", "dongguan",
    "columbus", "charlottesville", "ann arbor", "college station", "college park", "chapel hill",
    "urbana", "champaign", "urbana champaign", "west lafayette", "new brunswick", "university park",
    "twin cities", "minneapolis", "madison", "boulder", "ithaca", "new haven", "palo alto",
    "mountain view", "menlo park", "redmond", "cupertino", "santa clara", "san francisco",
    "san jose", "san diego", "los angeles", "santa barbara", "irvine", "davis", "santa cruz",
    "riverside", "merced", "seattle", "boston", "pittsburgh", "philadelphia", "atlanta", "houston",
    "austin", "dallas", "chicago", "evanston", "durham", "blacksburg", "pasadena", "amherst",
    "london", "paris", "munich", "berlin", "zurich", "lausanne", "geneva", "tubingen", "tuebingen",
    "aachen", "karlsruhe", "saarbrucken", "amsterdam", "delft", "leuven", "stockholm", "copenhagen",
    "helsinki", "oslo", "vienna", "milan", "rome", "trento", "turin", "genoa", "madrid", "barcelona",
    "tokyo", "kyoto", "osaka", "seoul", "daejeon", "pohang", "suwon", "busan",
    "toronto", "montreal", "vancouver", "waterloo", "edmonton", "ottawa",
    "sydney", "melbourne", "canberra", "brisbane", "adelaide", "perth",
    "abu dhabi", "dubai", "tel aviv", "haifa", "jerusalem", "bangalore", "bengaluru", "mumbai", "new delhi", "hyderabad",
    "saint louis", "st louis", "st. louis", "sofia", "trieste",
    # Legal / junk suffixes
    "inc", "ltd", "llc", "corp", "co", "co ltd", "co., ltd", "corporation", "limited", "gmbh", "sa", "ag", "bv", "pte", "pte ltd", "plc",
}

SUBUNIT_PREFIX_RE = re.compile(
    r"^(?:the\s+)?(?:"
    r"department\s+of|dept\.?\s+of|school\s+of|college\s+of|faculty\s+of|division\s+of|"
    r"center\s+for|centre\s+for|laboratory\s+(?:of|for)|lab\s+(?:of|for)|"
    r"key\s+laboratory\s+of|state\s+key\s+laboratory\s+of|ministry\s+of\s+education\s+key\s+laboratory|"
    r"graduate\s+school\s+of|institute\s+(?:of|for)\s+(?:computer|artificial|data|machine|information|robotics|statistics|mathematics|electrical|software|automation|computing|intelligence|brain|biomedical|visual|language|cyber|network|systems|science|technology|research|interdisciplinary)"
    r")\b",
    re.IGNORECASE,
)

# Regex patterns for corporate research groups or CAS institutes not listed verbatim
REGEX_CANONICAL_RULES = [
    (re.compile(r"\bgoogle\s*(deepmind|research|brain|cloud|ai)\b", re.I), "Google"),
    (re.compile(r"\bdeepmind\b", re.I), "Google"),
    (re.compile(r"\bmicrosoft\s*(research|ai|azure|corp|genai)\b", re.I), "Microsoft"),
    (re.compile(r"\bmeta\s*(ai|fair|platforms|research|reality\s*labs|genai|superintelligence)\b", re.I), "Meta"),
    (re.compile(r"\bfacebook\s*(ai|research)?\b", re.I), "Meta"),
    (re.compile(r"\bbytedance\b|\btiktok\b", re.I), "ByteDance"),
    (re.compile(r"\balibaba\b|\bdamo\s*academy\b|\btongyi\s*lab\b", re.I), "Alibaba Group"),
    (re.compile(r"\btencent\b|\byoutu\s*lab\b|\bhunyuan\b", re.I), "Tencent"),
    (re.compile(r"\bhuawei\b|\bnoah'?s\s*ark\s*lab\b", re.I), "Huawei"),
    (re.compile(r"\bnvidia\b", re.I), "NVIDIA"),
    (re.compile(r"\bamazon\b|\baws\s*(ai|labs|research)?\b", re.I), "Amazon"),
    (re.compile(r"\bapple\s*(inc|research|ai|ml|mlr)?\b$", re.I), "Apple"),
    (re.compile(r"\bibm\s*(research|corp|t\.?j\.?\s*watson|thomas\s*j\.?\s*watson)\b", re.I), "IBM"),
    (re.compile(r"\badobe\s*(research|systems|inc)\b", re.I), "Adobe"),
    (re.compile(r"\bbaidu\b", re.I), "Baidu"),
    (re.compile(r"\bkuaishou\b|快手", re.I), "Kuaishou"),
    (re.compile(r"\bmeituan\b", re.I), "Meituan"),
    (re.compile(r"\bxiaomi\b", re.I), "Xiaomi"),
    (re.compile(r"\bsensetime\b", re.I), "SenseTime"),
    (re.compile(r"\bant\s*group\b|\bant\s*research\b", re.I), "Ant Group"),
    (re.compile(r"\bxiaohongshu\b|\brednote\b", re.I), "Xiaohongshu"),
    (re.compile(r"\boppo\b", re.I), "OPPO"),
    (re.compile(r"\bjd\.com\b|\bjd\s*(explore|ai|logistics|retail|health|technology)\b", re.I), "JD.com"),
    (re.compile(r"\bqualcomm\b", re.I), "Qualcomm"),
    (re.compile(r"\bsamsung\b", re.I), "Samsung"),
    (re.compile(r"\bnaver\b", re.I), "Naver"),
    (re.compile(r"\bnetease\b", re.I), "NetEase"),
    (re.compile(r"\bsalesforce\b", re.I), "Salesforce"),
    (re.compile(r"\bintel\s*(labs|corp|ai)\b", re.I), "Intel"),
    (re.compile(r"\bbosch\b", re.I), "Bosch"),
    (re.compile(r"\bsiemens\b", re.I), "Siemens"),
    (re.compile(r"\bsony\s*(ai|research|group|corp|csl)\b", re.I), "Sony"),
    (re.compile(r"\bnec\s*(lab|corp)\b", re.I), "NEC"),
    (re.compile(r"\bntt\s*(research|corp|comm|docomo)\b", re.I), "NTT"),
    (re.compile(r"\bmax[\s-]+planck[\s-]+institut", re.I), "Max Planck Society"),
    (re.compile(r"\bfraunhofer\b", re.I), "Fraunhofer Society"),
    (re.compile(r"\bshanghai\s*(artificial\s*intelligence|ai)\s*lab", re.I), "Shanghai Artificial Intelligence Laboratory"),
    (re.compile(r"\bbeijing\s*academy\s*of\s*(artificial\s*intelligence|ai)\b", re.I), "Beijing Academy of Artificial Intelligence"),
    (re.compile(r"\buniversity\s+of\s+(?:the\s+)?chinese\s+academy\s+of\s+sciences?\b", re.I), "University of Chinese Academy of Sciences"),
    (re.compile(r"\bchinese\s+academy\s+of\s+sciences?\b", re.I), "Chinese Academy of Sciences"),
    (re.compile(r"\bharbin\s+institute\s+of\s+technology\b", re.I), "Harbin Institute of Technology"),
    (re.compile(r"\bhk\s*ust\s*\(\s*gz\s*\)|\bhong\s+kong\s+university\s+of\s+science\s+and\s+technology\s*[\(,]\s*guangzhou", re.I), "The Hong Kong University of Science and Technology (Guangzhou)"),
    (re.compile(r"\bchinese\s+university\s+of\s+hong\s+kong\s*[\(,\-]\s*shenzhen", re.I), "The Chinese University of Hong Kong, Shenzhen"),
    (re.compile(r"\binria\b", re.I), "Inria"),
    (re.compile(r"\ba\*star\b|\bagency\s+for\s+science,?\s+technology\s+and\s+research\b", re.I), "A*STAR"),
    (re.compile(r"\briken\b", re.I), "RIKEN"),
]


# ---------------------------------------------------------------------------
# ROR v2.17 Loader & Matcher
# ---------------------------------------------------------------------------
class RORIndex:
    def __init__(self, ror_json_path: str):
        with open(ror_json_path, "r", encoding="utf-8") as f:
            records = json.load(f)

        # Prioritize active, education/facility/company/government/nonprofit over healthcare/archive
        type_priority = {
            "education": 1,
            "company": 2,
            "facility": 3,
            "government": 4,
            "nonprofit": 5,
            "funder": 6,
            "other": 7,
            "healthcare": 8,
            "archive": 9,
        }

        self.by_id = {}
        self.name_to_records = defaultdict(list)
        self.acronym_to_records = defaultdict(list)
        self.domain_to_records = defaultdict(list)

        for rec in records:
            if rec.get("status") != "active":
                continue
            ror_id = rec["id"]
            types = rec.get("types") or []
            prio = min((type_priority.get(t, 10) for t in types), default=10)
            # Determine primary display name
            display_name = None
            all_names = []
            acronyms = []
            for n in rec.get("names") or []:
                val = n.get("value", "")
                ntypes = n.get("types") or []
                if "ror_display" in ntypes:
                    display_name = val
                if "acronym" in ntypes:
                    acronyms.append(val)
                else:
                    all_names.append(val)
            if not display_name:
                display_name = all_names[0] if all_names else ror_id

            loc = (rec.get("locations") or [{}])[0].get("geonames_details") or {}
            website = None
            for lk in rec.get("links") or []:
                if lk.get("type") == "website":
                    website = lk.get("value")
                    break

            inst_type = self._map_type(types)
            meta = {
                "ror_id": ror_id,
                "canonical_name": display_name,
                "country": loc.get("country_name"),
                "country_code": loc.get("country_code"),
                "continent": loc.get("continent_name"),
                "city": loc.get("name"),
                "institution_type": inst_type,
                "website": website,
                "prio": prio,
                "num_names": len(all_names),
            }
            self.by_id[ror_id] = meta

            seen_k = set()
            for nm in all_names:
                k = norm_key(nm)
                if k and k not in seen_k:
                    seen_k.add(k)
                    self.name_to_records[k].append(meta)
                k2 = strip_the(k)
                if k2 and k2 not in seen_k:
                    seen_k.add(k2)
                    self.name_to_records[k2].append(meta)

            for ac in acronyms:
                ak = norm_key(ac)
                if ak and len(ak) >= 3:
                    self.acronym_to_records[ak].append(meta)

            for dom in rec.get("domains") or []:
                dclean = dom.strip().lower().lstrip("www.")
                if dclean:
                    self.domain_to_records[dclean].append(meta)

        # Pick best candidate for each exact name key
        self.exact_name_map = {}
        for k, recs in self.name_to_records.items():
            # Prefer education/company/facility, then more aliases (proxy for prominence)
            recs.sort(key=lambda r: (r["prio"], -r["num_names"], len(r["canonical_name"])))
            self.exact_name_map[k] = recs[0]

        # Only keep unambiguous acronyms (len >= 4 and single unique record in ROR)
        self.safe_acronym_map = {}
        for ak, recs in self.acronym_to_records.items():
            if len(ak) >= 4 and len(recs) == 1:
                self.safe_acronym_map[ak] = recs[0]

        # Best record per email/web domain
        self.domain_map = {}
        for dom, recs in self.domain_to_records.items():
            recs.sort(key=lambda r: (r["prio"], -r["num_names"], len(r["canonical_name"])))
            self.domain_map[dom] = recs[0]

        # Prepare list of keys for controlled fuzzy search (only keys len >= 14)
        self.fuzzy_keys = [k for k in self.exact_name_map.keys() if len(k) >= 14]
        self.fuzzy_cache = {}

    @staticmethod
    def _map_type(types):
        for t in ("education", "company", "facility", "government", "nonprofit", "healthcare"):
            if t in types:
                return "research_institute" if t == "facility" else t
        return "other"

    def lookup_domain(self, domain: str):
        """Resolve an email domain (e.g. 'inf.ethz.ch' or 'cs.toronto.edu') by peeling subdomains."""
        if not domain:
            return None
        dom = domain.strip().lower().rstrip(".,;)}>]\"'")
        if "@" in dom:
            dom = dom.rsplit("@", 1)[-1]
        if not dom or "." not in dom or dom in GENERIC_EMAIL_PROVIDERS:
            return None
        parts = dom.split(".")
        # Try full domain then progressively strip leading subdomains (keep at least 2 labels, or 3 for .ac.uk/.edu.cn/.co.jp etc.)
        for i in range(0, len(parts) - 1):
            cand = ".".join(parts[i:])
            if cand in GENERIC_EMAIL_PROVIDERS:
                return None
            if cand in CURATED_EMAIL_DOMAINS:
                return ("curated", CURATED_EMAIL_DOMAINS[cand])
            if cand in self.domain_map:
                return ("ror", self.domain_map[cand])
        return None

    def lookup_exact(self, text: str):
        k = norm_key(text)
        if not k or k in GEO_NOISE:
            return None
        if k in self.exact_name_map:
            return self.exact_name_map[k]
        k2 = strip_the(k)
        if k2 in self.exact_name_map:
            return self.exact_name_map[k2]
        if k in self.safe_acronym_map:
            return self.safe_acronym_map[k]
        return None

    def lookup_fuzzy(self, text: str, threshold: float = 95.0):
        k = norm_key(text)
        if len(k) < 14:
            return None
        if k in self.fuzzy_cache:
            return self.fuzzy_cache[k]
        res = process.extractOne(k, self.fuzzy_keys, scorer=fuzz.ratio, score_cutoff=threshold)
        if res:
            matched_key, score, _ = res
            if self._safe_fuzzy_pair(k, matched_key):
                meta = self.exact_name_map[matched_key]
                self.fuzzy_cache[k] = meta
                return meta
        self.fuzzy_cache[k] = None
        return None

    @staticmethod
    def _safe_fuzzy_pair(a: str, b: str) -> bool:
        generic = {"university", "institute", "college", "school", "academy", "center", "centre",
                   "laboratory", "research", "technology", "science", "sciences", "engineering",
                   "national", "international", "state", "polytechnic", "normal", "technical",
                   "of", "for", "and", "the", "in", "at", "de", "la", "di", "fur", "zu", "van"}
        sa = [w for w in a.split() if w not in generic and len(w) >= 2]
        sb = [w for w in b.split() if w not in generic and len(w) >= 2]
        if sa and sb:
            if fuzz.ratio(" ".join(sa), " ".join(sb)) < 82:
                return False
        conflict_sets = [
            {"north", "south", "east", "west", "central", "northern", "southern", "eastern", "western"},
            {"beijing", "shanghai", "nanjing", "tianjin", "wuhan", "xian", "shenzhen", "guangzhou", "hangzhou", "sichuan", "shandong", "shanxi", "hunan", "hubei", "henan", "hebei", "fujian", "zhejiang", "jiangsu", "anhui", "jilin", "liaoning", "harbin", "dalian", "xiamen", "chongqing", "chengdu", "hefei", "suzhou", "hanoi"},
            {"berkeley", "los angeles", "san diego", "irvine", "davis", "santa barbara", "santa cruz", "riverside", "merced", "san francisco"},
        ]
        wa, wb = set(a.split()), set(b.split())
        for cset in conflict_sets:
            if (wa & cset) != (wb & cset):
                return False
        return True


# ---------------------------------------------------------------------------
# Smart Multi-Affiliation Splitter & Resolver
# ---------------------------------------------------------------------------
# Comma-containing single institutions to protect before comma splitting
PROTECT_COMMA_PATTERNS = [
    # Corporate suffixes after comma
    (re.compile(r",\s*(Inc\.?|Ltd\.?|LLC|L\.L\.C\.|Corp\.?|Corporation|Co\.?,?\s*Ltd\.?|Limited|GmbH|S\.A\.|A\.G\.|Pte\.?\s*Ltd\.?|PLC)\b", re.I), lambda m: " __COMMA__ " + m.group(1)),
    # Known multi-campus universities written with commas
    (re.compile(r"\b(University of California),\s*(Berkeley|Los Angeles|San Diego|Santa Barbara|Irvine|Davis|Santa Cruz|Riverside|Merced|San Francisco)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of Illinois),\s*(Urbana[- ]Champaign|Chicago|Springfield)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of Texas),\s*(Austin|Dallas|Arlington|San Antonio|El Paso|Rio Grande Valley|Health)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of Massachusetts),\s*(Amherst|Boston|Lowell|Dartmouth|Chan)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of North Carolina),\s*(Chapel Hill|Charlotte|Greensboro|Wilmington)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of Wisconsin),\s*(Madison|Milwaukee)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of Maryland),\s*(College Park|Baltimore County|Baltimore)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of Michigan),\s*(Ann Arbor|Dearborn|Flint)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of Colorado),\s*(Boulder|Denver|Colorado Springs)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of Minnesota),\s*(Twin Cities|Duluth)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(Ohio State University),\s*(Columbus)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of Virginia),\s*(Charlottesville)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of Washington),\s*(Seattle|Bothell|Tacoma)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of Pennsylvania),\s*(Philadelphia)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(Rutgers University|Rutgers),\s*(New Brunswick|Newark|Camden|The State University of New Jersey)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(Indiana University),\s*(Bloomington|Indianapolis)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(Pennsylvania State University),\s*(University Park)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(Purdue University),\s*(West Lafayette)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(Texas A&M University),\s*(College Station)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(The Chinese University of Hong Kong|Chinese University of Hong Kong),\s*(Shenzhen)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(The Hong Kong University of Science and Technology|Hong Kong University of Science and Technology),\s*(Guangzhou)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(Harbin Institute of Technology),\s*(Shenzhen|Weihai)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University College London),\s*(University of London)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(King's College London),\s*(University of London)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(Queen Mary),\s*(University of London)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(Agency for Science),\s*(Technology and Research)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(Nanyang Technological University),\s*(Singapore)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of Missouri),\s*(Columbia|Kansas City|St\.?\s*Louis)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of Nebraska),\s*(Lincoln|Omaha)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of Tennessee),\s*(Knoxville)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of Alabama),\s*(Birmingham|Huntsville|Tuscaloosa)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of South Carolina),\s*(Columbia)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(State University of New York|SUNY),\s*(Stony Brook|Buffalo|Binghamton|Albany)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of New York),\s*(Stony Brook|Buffalo)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(University of Montreal),\s*(Montreal)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(Indian Institute of Technology),\s*([A-Za-z]+)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(Indian Institute of Science),\s*(Bangalore|Bengaluru)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(Washington University),\s*(Saint Louis|St\.?\s*Louis)\b", re.I), r"\1 __COMMA__ \2"),
    (re.compile(r"\b(Institute for Computer Science),\s*(Artificial Intelligence and Technology)\b", re.I), r"\1 __COMMA__ \2"),
]


class AffiliationResolver:
    def __init__(self, ror_index: RORIndex):
        self.ror = ror_index
        self.cache_fragment = {}
        self.cache_raw = {}

    def _resolve_single(self, frag: str, allow_fuzzy: bool = True):
        """Resolve a single candidate affiliation fragment -> (canonical_name, meta_dict, match_method)."""
        frag = basic_clean(frag).strip(" ,;|-/•·*")
        if not frag:
            return None
        k = norm_key(frag)
        if not k or k in GEO_NOISE or k in NOISE_ONLY_FRAGMENTS or len(k) <= 1:
            return None

        cache_key = (k, allow_fuzzy)
        if cache_key in self.cache_fragment:
            return self.cache_fragment[cache_key]

        res = self._resolve_single_uncached(frag, k, allow_fuzzy)
        self.cache_fragment[cache_key] = res
        return res

    def _canonicalize_ror_hit(self, ror_hit):
        """Map a ROR record through CURATED_ALIASES and REGEX_CANONICAL_RULES (including after stripping '(Country)' suffixes)."""
        cname_raw = ror_hit["canonical_name"]
        candidates = [cname_raw]
        no_paren = re.sub(r"\s*\([^)]*\)\s*$", "", cname_raw).strip()
        if no_paren and no_paren != cname_raw:
            candidates.append(no_paren)
        for cand in candidates:
            ck = norm_key(cand)
            if ck in CURATED_ALIASES:
                cname = CURATED_ALIASES[ck]
                return (cname, self._get_curated_meta(cname), "ror_to_curated")
            if strip_the(ck) in CURATED_ALIASES:
                cname = CURATED_ALIASES[strip_the(ck)]
                return (cname, self._get_curated_meta(cname), "ror_to_curated")
            for pat, cname in REGEX_CANONICAL_RULES:
                if pat.search(cand):
                    return (cname, self._get_curated_meta(cname), "ror_to_curated")
        return None

    def _resolve_single_uncached(self, frag: str, k: str, allow_fuzzy: bool):
        # 1. Curated exact alias
        if k in CURATED_ALIASES:
            cname = CURATED_ALIASES[k]
            return (cname, self._get_curated_meta(cname), "curated_exact")
        k_nothe = strip_the(k)
        if k_nothe in CURATED_ALIASES:
            cname = CURATED_ALIASES[k_nothe]
            return (cname, self._get_curated_meta(cname), "curated_exact")

        # 2. Check regex rules for corporate labs & CAS institutes so "Microsoft Research" -> "Microsoft"
        for pat, cname in REGEX_CANONICAL_RULES:
            if pat.search(frag):
                return (cname, self._get_curated_meta(cname), "curated_regex")

        # 3. Exact ROR match
        ror_hit = self.ror.lookup_exact(frag)
        if ror_hit:
            cur = self._canonicalize_ror_hit(ror_hit)
            if cur:
                return cur
            return (ror_hit["canonical_name"], ror_hit, "ror_exact")

        # 4. Try stripping parenthetical annotations like "(USA)", "(China)", "(PKU)", or trailing "- City" / "City"
        cleaned_variants = []
        # Strip trailing (...) e.g. "Peking University (PKU)" -> "Peking University"
        no_paren = re.sub(r"\s*\([^)]*\)\s*", " ", frag).strip()
        if no_paren and no_paren != frag:
            cleaned_variants.append(no_paren)
        # Also check inside parentheses if it's an acronym/english name e.g. "清华大学 (Tsinghua University)"
        for m in re.finditer(r"\(([^)]+)\)", frag):
            inner = m.group(1).strip()
            if len(inner) >= 2:
                cleaned_variants.append(inner)
        # Strip " - ..." suffix if prefix resolves (e.g. "ETHZ - ETH Zurich", "Kuaishou- 快手科技", "University of X - Campus")
        if " - " in frag or "- " in frag:
            parts = [p.strip() for p in re.split(r"\s+-\s+|-\s+", frag) if p.strip()]
            cleaned_variants.extend(parts)
        # Strip leading "The " or trailing ", Country/City"
        no_cjk = re.sub(r"[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]+", " ", frag).strip(" -,:;()")
        if no_cjk and no_cjk != frag:
            cleaned_variants.append(no_cjk)
        # Expand common abbreviations like "Univ." / "Uni " -> "University"
        exp = re.sub(r"\bUniv\.?\b", "University", frag, flags=re.I)
        exp = re.sub(r"\bUni\.?\s+of\b", "University of", exp, flags=re.I)
        exp = re.sub(r"\bUni\.?\s+([A-ZÄÖÜ][a-zäöüß]+)", r"University of \1", exp)
        exp = re.sub(r"\bInst\.?\b", "Institute", exp, flags=re.I)
        exp = re.sub(r"\bTech\.?\b", "Technology", exp, flags=re.I)
        if exp != frag:
            cleaned_variants.append(exp)
        # Strip trailing corporate legal suffixes (Inc., Ltd., Co., Ltd., LLC, Corp., GmbH)
        no_corp = re.sub(
            r",?\s*\b(?:Co\.?,?\s*Ltd\.?|Inc\.?|Ltd\.?|LLC|L\.L\.C\.|Corp\.?|Corporation|Limited|GmbH|AG|SE|Pte\.?\s*Ltd\.?|S\.A\.|PLC)\.?$",
            "",
            frag,
            flags=re.I,
        ).strip(" ,-")
        if no_corp and no_corp != frag and len(no_corp) >= 2:
            cleaned_variants.append(no_corp)

        for v in cleaned_variants:
            vk = norm_key(v)
            if not vk or vk in GEO_NOISE:
                continue
            if vk in CURATED_ALIASES:
                cname = CURATED_ALIASES[vk]
                return (cname, self._get_curated_meta(cname), "curated_variant")
            for pat, cname in REGEX_CANONICAL_RULES:
                if pat.search(v):
                    return (cname, self._get_curated_meta(cname), "curated_variant_regex")
            rh = self.ror.lookup_exact(v)
            if rh:
                cur = self._canonicalize_ror_hit(rh)
                if cur:
                    return (cur[0], cur[1], "ror_variant_curated")
                return (rh["canonical_name"], rh, "ror_variant")

        # 5. Controlled fuzzy ROR match
        if allow_fuzzy:
            rf = self.ror.lookup_fuzzy(frag, threshold=95.0)
            if rf:
                cur = self._canonicalize_ror_hit(rf)
                if cur:
                    return (cur[0], cur[1], "ror_fuzzy_curated")
                return (rf["canonical_name"], rf, "ror_fuzzy")
            if no_paren and no_paren != frag:
                rf2 = self.ror.lookup_fuzzy(no_paren, threshold=95.0)
                if rf2:
                    cur = self._canonicalize_ror_hit(rf2)
                    if cur:
                        return (cur[0], cur[1], "ror_fuzzy_curated")
                    return (rf2["canonical_name"], rf2, "ror_fuzzy")

        return None

    def _get_curated_meta(self, canonical_name: str):
        base = CURATED_METADATA[canonical_name]
        meta = dict(base)
        meta["canonical_name"] = canonical_name
        meta.setdefault("website", None)
        if meta.get("ror_id") and meta["ror_id"] in self.ror.by_id:
            rm = self.ror.by_id[meta["ror_id"]]
            if not meta.get("website"):
                meta["website"] = rm.get("website")
            if not meta.get("city"):
                meta["city"] = rm.get("city")
        return meta

    def parse_and_resolve(self, raw_inst: str):
        """
        Parse a raw author affiliation string into a deduplicated list of
        resolved canonical institutions:
          [(extracted_fragment, canonical_name, meta_dict, match_method), ...]
        """
        raw_clean = basic_clean(raw_inst)
        if not raw_clean:
            return [("", "Unknown / Unaffiliated", self._get_curated_meta("Unknown / Unaffiliated"), "missing")]

        if raw_clean in self.cache_raw:
            return self.cache_raw[raw_clean]

        result = self._parse_and_resolve_uncached(raw_clean)
        self.cache_raw[raw_clean] = result
        return result

    def _is_subunit_only(self, frag: str) -> bool:
        return bool(SUBUNIT_PREFIX_RE.match(frag.strip()))

    # Protected single-institution phrases that legitimately contain '&' or 'and'
    _PROTECTED_CONJ_RE = re.compile(
        r"(?:"
        r"\b(?:A&M|AT&T|R&D|P&G|S&P|L&T|H&M|T&T)\b|"
        r"\b(?:Science|Sciences|Arts|Posts|Post|Engineering|Computer\s+Science|Electrical\s+Engineering|"
        r"Weights|Data|Audio|Finance|Economics|Alignment|Health|Agriculture|Information|Electronics|"
        r"Mathematics|Computing|Technology|Research|Aeronautics|Architecture|Media|Water\s+Resources|"
        r"Artificial\s+Intelligence|Medicine|Law|Political\s+Science|Industry|Commerce|Management|"
        r"Johnson|Eli\s+Lilly|Procter|National|Systems|Control|Software|Communication|Communications|"
        r"Telecommunications|Design|Education|Security|Privacy|Robotics|Statistics|Forestry|Mining|"
        r"Petroleum|Aerospace|Astronautics|Metallurgy|Materials|Environment|Environmental|Energy|"
        r"Life|Brain|Cognitive|Behavioral|Social|Human|Public|International|Business|Trade|Hospitality)"
        r"\s*(?:&|and)\s*"
        r"(?:Technology|Technologies|Sciences|Science|Telecommunications|Engineering|Computer\s+Science|"
        r"Biases|AI|Video|Economics|Finance|Theory|Medicine|Forestry|Communication|Communications|"
        r"Statistics|Information|Research|Development|Astronautics|Design|Education|Robotics|"
        r"Johnson|Company|Gamble|Systems|Law|Business|Trade|Arts|Humanities|Management|Innovation|"
        r"Digital\s+Economy|Electric\s+Power|Automation|Control|Computing|Data|Security|Privacy|"
        r"Society|Policy|Health|Safety|Environment|Sustainability|Applications|Services|Industry)"
        r"\b)",
        re.I,
    )

    def _try_split_and_amp(self, frag: str):
        """
        Split multi-affiliations joined by '&' (including 3+ parts and tight 'A&B') or ' and ',
        while protecting legitimate single-entity phrases like 'Science & Technology', 'A&M', 'AT&T'.
        """
        # If the whole fragment already matches a curated alias or exact ROR org, don't split!
        fk = norm_key(frag)
        if fk in CURATED_ALIASES or strip_the(fk) in CURATED_ALIASES or self.ror.lookup_exact(frag):
            return [frag]

        # Protect known single-institution '&'/'and' phrases with placeholder
        def _protect(text):
            return self._PROTECTED_CONJ_RE.sub(
                lambda m: m.group(0).replace("&", "__AMP__").replace(" and ", " __AND__ ").replace(" AND ", " __AND__ "),
                text,
            )

        def _restore(text):
            return text.replace("__AMP__", "&").replace("__AND__", "and").strip()

        prot = _protect(frag)

        # 1. Split on '&' (both spaced ' & ' and tight 'A&B' like 'MBZUAI&CMU')
        if "&" in prot:
            parts = [_restore(p) for p in re.split(r"\s*&\s*", prot) if p.strip()]
            if len(parts) >= 2:
                # Split if at least one part resolves to a known org OR all parts look substantial (>= 2 chars)
                res_hits = [self._resolve_single(p, allow_fuzzy=False) is not None for p in parts]
                if any(res_hits):
                    # Recursively check each part for ' and ' too
                    out = []
                    for p in parts:
                        out.extend(self._try_split_and_amp(p))
                    return out

        # 2. Split on ' and ' (handles 2, 3+ parts whenever >= 1 part resolves AND not a protected phrase)
        if re.search(r"\s+and\s+", prot, re.I):
            parts = [_restore(p) for p in re.split(r"\s+and\s+", prot, flags=re.I) if p.strip()]
            if len(parts) >= 2:
                res_hits = [self._resolve_single(p, allow_fuzzy=False) is not None for p in parts]
                # Require at least one resolved org and all parts >= 2 chars (and if only 1 resolves, other part shouldn't be a tiny generic noun)
                generic_tail = {"technology", "science", "sciences", "engineering", "research", "development", "education", "design", "management", "economics", "finance", "medicine", "arts", "law", "company", "co", "sons", "associates", "partners"}
                if sum(res_hits) >= 2 or (
                    sum(res_hits) >= 1
                    and all(len(p) >= 2 and norm_key(p) not in generic_tail for p in parts)
                ):
                    return parts

        return [frag]

    def _parse_and_resolve_uncached(self, raw_clean: str):
        # Special protection for "DisneyResearch|Studios"
        s = raw_clean.replace("DisneyResearch|Studios", "Disney Research Studios")

        # Step 1: Does the ENTIRE string resolve cleanly WITHOUT splitting on strong separators?
        # Be careful: if there are strong multi-affiliation separators (;, |, / with spaces, ->), split first!
        has_strong_sep = bool(re.search(r";|\|\||\||->", s) or re.search(r"\s/\s", s))
        if not has_strong_sep:
            # Check if whole string matches a single known institution directly (NOT via broad regex if there is a comma with another institution!)
            # E.g. "Stanford University, Google" would match Google via regex if we weren't careful!
            # So for whole-string pre-check, only allow EXACT curated alias or EXACT ROR match (no regex)!
            k = norm_key(s)
            if k in CURATED_ALIASES:
                cname = CURATED_ALIASES[k]
                return [(s, cname, self._get_curated_meta(cname), "curated_exact")]
            if strip_the(k) in CURATED_ALIASES:
                cname = CURATED_ALIASES[strip_the(k)]
                return [(s, cname, self._get_curated_meta(cname), "curated_exact")]
            rh = self.ror.lookup_exact(s)
            if rh:
                cur = self._canonicalize_ror_hit(rh)
                if cur:
                    return [(s, cur[0], cur[1], cur[2])]
                return [(s, rh["canonical_name"], rh, "ror_exact")]

        # Step 2: Split on strong separators: ;, ||, |, ->, newline, " / "
        strong_parts = re.split(r"\s*(?:;|\|\||\||->|\n|\s+/\s+)\s*", s)
        # Also split tight "/" like "MIT/Stanford" or "PKU/ByteDance" when neither side is "AI"/"ML"/"S"
        expanded_strong = []
        for p in strong_parts:
            p = p.strip()
            if not p:
                continue
            if "/" in p and not re.search(r"\b(AI/ML|A/S|R/D|I/O|24/7|3D/2D)\b", p, re.I):
                sub = [x.strip() for x in p.split("/") if x.strip()]
                if len(sub) >= 2 and all(len(x) >= 2 for x in sub):
                    # Verify at least one side resolves or they look like two orgs
                    resolved_cnt = sum(1 for x in sub if self._resolve_single(x, allow_fuzzy=False) is not None)
                    if resolved_cnt >= 1:
                        expanded_strong.extend(sub)
                        continue
            expanded_strong.append(p)

        # Step 3: For each strong part, protect comma-containing single institutions, then split on commas
        raw_fragments = []
        for part in expanded_strong:
            # First check if this part itself is an exact curated alias or exact ROR match
            pk = norm_key(part)
            if pk in CURATED_ALIASES or strip_the(pk) in CURATED_ALIASES or self.ror.lookup_exact(part):
                raw_fragments.append(part)
                continue

            protected = part
            for pat, repl in PROTECT_COMMA_PATTERNS:
                protected = pat.sub(repl, protected)

            comma_pieces = [c.replace(" __COMMA__ ", ", ").strip() for c in protected.split(",") if c.strip()]
            # Re-attach "Department of X, University Y" when piece i is a pure subunit prefix and piece i+1 resolves
            # Also drop pure geo pieces
            filtered_pieces = []
            for cp in comma_pieces:
                ck = norm_key(cp)
                if not ck or ck in GEO_NOISE:
                    continue
                filtered_pieces.append(cp)

            if not filtered_pieces:
                continue

            # If multiple pieces remain, check if some are pure department/school/lab prefixes while another piece resolves to an institution
            resolved_flags = [self._resolve_single(cp, allow_fuzzy=False) is not None for cp in filtered_pieces]
            if len(filtered_pieces) > 1 and any(resolved_flags):
                cleaned = []
                for cp, is_res in zip(filtered_pieces, resolved_flags):
                    if not is_res and self._is_subunit_only(cp):
                        continue
                    cleaned.append(cp)
                filtered_pieces = cleaned if cleaned else filtered_pieces

            for fp in filtered_pieces:
                # Check safe ' & ' / ' and ' split
                raw_fragments.extend(self._try_split_and_amp(fp))

        # Step 4: Resolve each fragment and deduplicate per author
        resolved = []
        seen_canon = set()
        unmatched_frags = []
        for frag in raw_fragments:
            fk = norm_key(frag)
            if not fk or fk in GEO_NOISE or fk in NOISE_ONLY_FRAGMENTS or len(fk) <= 1:
                continue
            hit = self._resolve_single(frag, allow_fuzzy=True)
            if hit:
                cname, meta, method = hit
                if cname not in seen_canon:
                    seen_canon.add(cname)
                    resolved.append((frag, cname, meta, method))
            else:
                unmatched_frags.append(frag)

        # If we ALREADY resolved >= 1 real institution and the unmatched fragment looks like a subunit/lab/team name, drop the noise fragment!
        if resolved and unmatched_frags:
            kept_unmatched = []
            for uf in unmatched_frags:
                if self._is_subunit_only(uf):
                    continue
                if re.search(r"\b(department|dept\.?|school\s+of|college\s+of|faculty\s+of|graduate\s+school|research\s+group|ai\s+lab|nlp\s+group)\b", uf, re.I) and len(uf.split()) <= 8:
                    continue
                if re.search(r"^(?:ai|ml|nlp|cv|cs|ece|ee|eecs|robotics|vision|data science|computer science|electrical engineering|machine learning|deep learning|research|labs?|group|team|center|centre|department|school|college|faculty|institute|air)\b", uf, re.I) and len(uf.split()) <= 5:
                    continue
                kept_unmatched.append(uf)
            unmatched_frags = kept_unmatched

        # Collapse CAS sub-institutes when Chinese Academy of Sciences is also present in the same author string
        if len(resolved) > 1 and any(x[1] == "Chinese Academy of Sciences" for x in resolved):
            cas_sub_pat = re.compile(r"\b(institute\s+of|institutes\s+of|academy\s+of|center\s+for|key\s+lab|laboratory\s+of)\b", re.I)
            filtered_res = []
            for item in resolved:
                frag, cname, meta, method = item
                if cname != "Chinese Academy of Sciences" and cname != "University of Chinese Academy of Sciences" and cas_sub_pat.search(cname) and meta.get("country_code") == "CN":
                    continue
                filtered_res.append(item)
            if filtered_res:
                resolved = filtered_res

        # For any genuinely remaining unmatched fragments, keep cleaned title/original string as an unmatched institution
        for uf in unmatched_frags:
            cname = uf.strip()
            if cname not in seen_canon:
                seen_canon.add(cname)
                meta = {
                    "canonical_name": cname,
                    "ror_id": None,
                    "country": None,
                    "country_code": None,
                    "continent": None,
                    "city": None,
                    "institution_type": "other",
                    "website": None,
                }
                resolved.append((uf, cname, meta, "unmatched"))

        if not resolved:
            return [(raw_clean, "Unknown / Unaffiliated", self._get_curated_meta("Unknown / Unaffiliated"), "unresolvable_noise")]

        return resolved
