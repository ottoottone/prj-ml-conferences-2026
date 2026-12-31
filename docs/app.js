(() => {
  "use strict";

  let DATA = null;
  let DETAILS = null;
  let DETAILS_PROMISE = null;
  let COUNTRY_NAME_BY_CC = {};

  const state = {
    view: "institutions", // "institutions" | "countries"
    search: "",
    region: "ALL",        // ALL | EU27 | EUROPE_ALL | EUROPE_NON_EU | CONT:<name> | CC:<code>
    type: "ALL",
    minPapers: 0,
    hideUnknown: false,
    groupEuBloc: true,
    confs: new Set([0, 1, 2, 3, 4]),
    tracks: new Set([0, 1, 2]),
    tiers: new Set([0, 1, 2]),
    sortBy: "fp",
    sortDir: "desc",
    csortBy: "fp",
    csortDir: "desc",
    page: 1,
    pageSize: 100,
  };

  // Cached computed rows for current filter state
  let currentInstRows = [];
  let currentCountryRows = [];
  let currentScopePapers = 0;

  const $ = (id) => document.getElementById(id);

  const fmtNum = (v, d = 2) =>
    Number(v || 0).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  const fmtInt = (v) => Math.round(Number(v || 0)).toLocaleString("en-US");
  const escHtml = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  const TYPE_LABELS = {
    education: "University / Education",
    company: "Company",
    research_institute: "Research Institute",
    government: "Government",
    nonprofit: "Nonprofit",
    healthcare: "Healthcare",
    independent: "Independent",
    other: "Other / Unmatched",
    unknown: "Unknown",
  };

  async function init() {
    try {
      const resp = await fetch("data/data_2026.json");
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      DATA = await resp.json();
      setupControls();
      bindEvents();
      recomputeAndRender();
    } catch (err) {
      $("inst-tbody").innerHTML = `<tr><td colspan="12" class="loading-cell">Failed to load dataset: ${escHtml(err.message)}</td></tr>`;
    }
  }

  function setupControls() {
    const meta = DATA.meta;
    COUNTRY_NAME_BY_CC = {};
    meta.countries.forEach((c) => { COUNTRY_NAME_BY_CC[c.cc] = c.name; });

    // Region / Country select
    const regSel = $("region-select");
    const addOpt = (parent, val, label) => {
      const o = document.createElement("option");
      o.value = val;
      o.textContent = label;
      parent.appendChild(o);
    };

    const gBlocs = document.createElement("optgroup");
    gBlocs.label = "Blocs & Regions";
    addOpt(gBlocs, "EU27", "EU-27 (European Union Member States)");
    addOpt(gBlocs, "EUROPE_ALL", "Europe (All — EU + UK, CH, NO, etc.)");
    addOpt(gBlocs, "EUROPE_NON_EU", "Europe (Non-EU: UK, CH, NO, etc.)");
    regSel.appendChild(gBlocs);

    const gCont = document.createElement("optgroup");
    gCont.label = "Continents";
    meta.continents
      .filter((c) => c !== "Unknown")
      .sort()
      .forEach((c) => addOpt(gCont, `CONT:${c}`, c));
    regSel.appendChild(gCont);

    const gCountries = document.createElement("optgroup");
    gCountries.label = "Individual Countries";
    meta.countries.forEach((c) => {
      const suffix = c.eu ? " [EU]" : "";
      addOpt(gCountries, `CC:${c.cc}`, `${c.name} (${c.cc})${suffix}`);
    });
    regSel.appendChild(gCountries);

    // Institution type select
    const typeSel = $("type-select");
    meta.types.forEach((t) => {
      const o = document.createElement("option");
      o.value = t;
      o.textContent = TYPE_LABELS[t] || t;
      typeSel.appendChild(o);
    });

    // Checkboxes for Conferences, Tracks, Decision Tiers
    const renderChecks = (containerId, names, targetSet) => {
      const wrap = $(containerId);
      wrap.innerHTML = "";
      names.forEach((label, idx) => {
        const lbl = document.createElement("label");
        lbl.className = "check-pill";
        const cb = document.createElement("input");
        cb.type = "checkbox";
        cb.checked = targetSet.has(idx);
        cb.addEventListener("change", () => {
          if (cb.checked) targetSet.add(idx);
          else targetSet.delete(idx);
          state.page = 1;
          recomputeAndRender();
        });
        lbl.appendChild(cb);
        lbl.appendChild(document.createTextNode(label));
        wrap.appendChild(lbl);
      });
    };

    renderChecks("conf-checks", meta.conf_names.map((c) => `${c} 2026`), state.confs);
    renderChecks("track-checks", meta.track_names, state.tracks);
    renderChecks("tier-checks", meta.tier_names, state.tiers);
  }

  function bindEvents() {
    // View tabs
    document.querySelectorAll(".tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.view = btn.dataset.view;
        document.querySelectorAll(".tab").forEach((b) => {
          const active = b.dataset.view === state.view;
          b.classList.toggle("active", active);
          b.setAttribute("aria-selected", active ? "true" : "false");
        });
        $("view-institutions").style.display = state.view === "institutions" ? "" : "none";
        $("view-countries").style.display = state.view === "countries" ? "" : "none";
        $("eu-bloc-toggle-wrap").style.display = state.view === "countries" ? "inline-flex" : "none";
        renderActiveView();
      });
    });

    // Quick region pills
    document.querySelectorAll(".pill").forEach((pill) => {
      pill.addEventListener("click", () => {
        setRegion(pill.dataset.region);
      });
    });

    $("region-select").addEventListener("change", (e) => setRegion(e.target.value));
    $("type-select").addEventListener("change", (e) => {
      state.type = e.target.value;
      state.page = 1;
      recomputeAndRender();
    });

    let searchTimer = null;
    $("search-input").addEventListener("input", (e) => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        state.search = e.target.value.trim().toLowerCase();
        state.page = 1;
        recomputeAndRender();
      }, 100);
    });

    $("min-papers-input").addEventListener("input", (e) => {
      state.minPapers = Math.max(0, parseFloat(e.target.value) || 0);
      state.page = 1;
      recomputeAndRender();
    });

    $("hide-unknown").addEventListener("change", (e) => {
      state.hideUnknown = e.target.checked;
      state.page = 1;
      recomputeAndRender();
    });

    $("group-eu-bloc").addEventListener("change", (e) => {
      state.groupEuBloc = e.target.checked;
      recomputeAndRender();
    });

    $("page-size-select").addEventListener("change", (e) => {
      state.pageSize = parseInt(e.target.value, 10) || 100;
      state.page = 1;
      renderInstitutionsTable();
    });

    $("prev-page").addEventListener("click", () => {
      if (state.page > 1) {
        state.page--;
        renderInstitutionsTable();
      }
    });

    $("next-page").addEventListener("click", () => {
      const totalPages = Math.max(1, Math.ceil(currentInstRows.length / state.pageSize));
      if (state.page < totalPages) {
        state.page++;
        renderInstitutionsTable();
      }
    });

    // Sortable headers (Institutions)
    document.querySelectorAll("#inst-table thead th.sortable").forEach((th) => {
      th.addEventListener("click", () => {
        const key = th.dataset.sort;
        if (state.sortBy === key) {
          state.sortDir = state.sortDir === "desc" ? "asc" : "desc";
        } else {
          state.sortBy = key;
          state.sortDir = key === "name" || key === "country" || key === "type" ? "asc" : "desc";
        }
        state.page = 1;
        updateSortIcons("#inst-table", "sort", state.sortBy, state.sortDir);
        sortInstRows();
        renderInstitutionsTable();
      });
    });

    // Sortable headers (Countries)
    document.querySelectorAll("#country-table thead th.sortable").forEach((th) => {
      th.addEventListener("click", () => {
        const key = th.dataset.csort;
        if (state.csortBy === key) {
          state.csortDir = state.csortDir === "desc" ? "asc" : "desc";
        } else {
          state.csortBy = key;
          state.csortDir = key === "name" || key === "continent" ? "asc" : "desc";
        }
        updateSortIcons("#country-table", "csort", state.csortBy, state.csortDir);
        sortCountryRows();
        renderCountriesTable();
      });
    });

    $("reset-btn").addEventListener("click", resetFilters);
    $("export-csv-btn").addEventListener("click", exportCurrentCSV);

    // Modal close
    $("modal-close").addEventListener("click", closeModal);
    $("detail-modal").addEventListener("click", (e) => {
      if (e.target === $("detail-modal")) closeModal();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeModal();
    });
  }

  function setRegion(val) {
    state.region = val;
    $("region-select").value = val;
    document.querySelectorAll(".pill").forEach((p) => {
      p.classList.toggle("active", p.dataset.region === val);
    });
    state.page = 1;
    recomputeAndRender();
  }

  function resetFilters() {
    state.search = "";
    state.region = "ALL";
    state.type = "ALL";
    state.minPapers = 0;
    state.hideUnknown = false;
    state.confs = new Set([0, 1, 2, 3, 4]);
    state.tracks = new Set([0, 1, 2]);
    state.tiers = new Set([0, 1, 2]);
    state.page = 1;

    $("search-input").value = "";
    $("region-select").value = "ALL";
    $("type-select").value = "ALL";
    $("min-papers-input").value = "0";
    $("hide-unknown").checked = false;
    document.querySelectorAll(".pill").forEach((p) => p.classList.toggle("active", p.dataset.region === "ALL"));
    document.querySelectorAll("#conf-checks input, #track-checks input, #tier-checks input").forEach((cb) => {
      cb.checked = true;
    });

    recomputeAndRender();
  }

  function matchesRegion(inst, regionVal) {
    if (regionVal === "ALL") return true;
    const cc = inst[1];
    const cont = DATA.meta.continents[inst[2]];
    const isEu = inst[5] === 1;
    if (regionVal === "EU27") return isEu;
    if (regionVal === "EUROPE_ALL") return cont === "Europe";
    if (regionVal === "EUROPE_NON_EU") return cont === "Europe" && !isEu;
    if (regionVal.startsWith("CONT:")) return cont === regionVal.slice(5);
    if (regionVal.startsWith("CC:")) return cc === regionVal.slice(3);
    return true;
  }

  function recomputeAndRender() {
    const { institutions, cells, meta } = DATA;
    const n = institutions.length;

    // 1. Scope total papers for selected conf x track x tier
    let scopePapers = 0;
    let scopeAuthors = 0;
    for (let i = 0; i < meta.paper_totals.length; i++) {
      const pt = meta.paper_totals[i];
      if (state.confs.has(pt[0]) && state.tracks.has(pt[1]) && state.tiers.has(pt[2])) {
        scopePapers += pt[3];
        scopeAuthors += pt[4];
      }
    }
    currentScopePapers = scopePapers;

    // 2. Aggregate selected cells per institution index
    const fpArr = new Float64Array(n);
    const waArr = new Float64Array(n);
    const pcArr = new Int32Array(n);
    const iclrArr = new Float64Array(n);
    const cvprArr = new Float64Array(n);
    const aclArr = new Float64Array(n);
    const icmlArr = new Float64Array(n);
    const neuripsArr = new Float64Array(n);

    for (let i = 0; i < cells.length; i++) {
      const c = cells[i];
      const ci = c[1], ti = c[2], di = c[3];
      if (!state.confs.has(ci) || !state.tracks.has(ti) || !state.tiers.has(di)) continue;
      const idx = c[0];
      const fp = c[4];
      fpArr[idx] += fp;
      waArr[idx] += c[5];
      pcArr[idx] += c[6];
      if (ci === 0) iclrArr[idx] += fp;
      else if (ci === 1) cvprArr[idx] += fp;
      else if (ci === 2) aclArr[idx] += fp;
      else if (ci === 3) icmlArr[idx] += fp;
      else if (ci === 4) neuripsArr[idx] += fp;
    }

    // 3. Filter institutions & also accumulate country/bloc rollups
    const q = state.search;
    const instRows = [];
    const countryMap = new Map();

    for (let idx = 0; idx < n; idx++) {
      const fp = fpArr[idx];
      if (fp <= 0) continue;

      const inst = institutions[idx];
      const isKnown = inst[6] === 1;
      if (state.hideUnknown && !isKnown) continue;

      const typeKey = meta.types[inst[3]];
      if (state.type !== "ALL" && typeKey !== state.type) continue;

      const cc = inst[1];
      const countryName = COUNTRY_NAME_BY_CC[cc] || cc;
      const continent = meta.continents[inst[2]];
      const isEu = inst[5] === 1;

      // Country table respects conf/track/tier/type/hideUnknown/region filters
      if (matchesRegion(inst, state.region)) {
        const useEuBloc = state.groupEuBloc && isEu && !state.region.startsWith("CC:");
        const cKey = useEuBloc ? "EU27" : cc;
        let crec = countryMap.get(cKey);
        if (!crec) {
          crec = {
            key: cKey,
            filterRegion: useEuBloc ? "EU27" : `CC:${cc}`,
            name: useEuBloc ? "European Union (EU-27)" : countryName,
            cc: useEuBloc ? "EU" : cc,
            isEu: useEuBloc || isEu,
            continent: useEuBloc ? "Europe" : continent,
            fp: 0,
            iclr: 0,
            cvpr: 0,
            acl: 0,
            icml: 0,
            neurips: 0,
            wa: 0,
            insts: 0,
          };
          countryMap.set(cKey, crec);
        }
        crec.fp += fp;
        crec.iclr += iclrArr[idx];
        crec.cvpr += cvprArr[idx];
        crec.acl += aclArr[idx];
        crec.icml += icmlArr[idx];
        crec.neurips += neuripsArr[idx];
        crec.wa += waArr[idx];
        crec.insts += 1;
      }

      if (!matchesRegion(inst, state.region)) continue;
      if (fp < state.minPapers) continue;

      if (q) {
        const hay = `${inst[0]} ${inst[4]} ${countryName} ${cc} ${typeKey}`.toLowerCase();
        if (!hay.includes(q)) continue;
      }

      const pc = pcArr[idx];
      instRows.push({
        idx,
        name: inst[0],
        cc,
        country: countryName,
        continent,
        city: inst[4],
        type: typeKey,
        isEu,
        ror: inst[7],
        website: inst[8],
        fp,
        share: scopePapers > 0 ? (100 * fp) / scopePapers : 0,
        iclr: iclrArr[idx],
        cvpr: cvprArr[idx],
        acl: aclArr[idx],
        icml: icmlArr[idx],
        neurips: neuripsArr[idx],
        wa: waArr[idx],
        pc,
        avg: pc > 0 ? fp / pc : 0,
      });
    }

    currentInstRows = instRows;
    currentCountryRows = Array.from(countryMap.values()).map((r) => ({
      ...r,
      share: scopePapers > 0 ? (100 * r.fp) / scopePapers : 0,
    }));

    // Filter country rows by search too if in countries view
    if (q) {
      currentCountryRows = currentCountryRows.filter((r) =>
        `${r.name} ${r.cc} ${r.continent}`.toLowerCase().includes(q)
      );
    }

    sortInstRows();
    sortCountryRows();

    // Update tab badges & KPIs
    $("tab-inst-count").textContent = fmtInt(currentInstRows.length);
    $("tab-country-count").textContent = fmtInt(currentCountryRows.length);

    const totalFilteredFp = currentInstRows.reduce((acc, r) => acc + r.fp, 0);
    const totalFilteredWa = currentInstRows.reduce((acc, r) => acc + r.wa, 0);
    const sharePct = scopePapers > 0 ? (100 * totalFilteredFp) / scopePapers : 0;

    $("kpi-1-val").textContent = fmtInt(currentInstRows.length);
    $("kpi-1-sub").textContent = `out of ${fmtInt(meta.total_institutions)} canonical institutions`;
    $("kpi-2-val").textContent = fmtNum(totalFilteredFp, 2);
    $("kpi-2-sub").textContent = `${fmtNum(sharePct, 2)}% of selected scope`;
    $("kpi-3-val").textContent = fmtNum(totalFilteredWa, 1);
    $("kpi-3-sub").textContent = `out of ${fmtInt(scopeAuthors)} author-slots in scope`;
    $("kpi-4-val").textContent = fmtInt(scopePapers);
    $("kpi-4-sub").textContent = `${state.confs.size} conf · ${state.tracks.size} track · ${state.tiers.size} tier`;

    renderActiveView();
  }

  function sortInstRows() {
    const key = state.sortBy;
    const dir = state.sortDir === "asc" ? 1 : -1;
    currentInstRows.sort((a, b) => {
      const av = a[key], bv = b[key];
      if (typeof av === "string") return dir * av.localeCompare(bv);
      return dir * (av - bv);
    });
  }

  function sortCountryRows() {
    const key = state.csortBy;
    const dir = state.csortDir === "asc" ? 1 : -1;
    currentCountryRows.sort((a, b) => {
      const av = a[key], bv = b[key];
      if (typeof av === "string") return dir * av.localeCompare(bv);
      return dir * (av - bv);
    });
  }

  function updateSortIcons(tableSel, dataAttr, activeKey, dir) {
    document.querySelectorAll(`${tableSel} thead th.sortable`).forEach((th) => {
      th.classList.remove("active-asc", "active-desc");
      if (th.dataset[dataAttr] === activeKey) {
        th.classList.add(dir === "asc" ? "active-asc" : "active-desc");
      }
    });
  }

  function renderActiveView() {
    if (state.view === "institutions") renderInstitutionsTable();
    else renderCountriesTable();
  }

  function renderInstitutionsTable() {
    const tbody = $("inst-tbody");
    const total = currentInstRows.length;
    const totalPages = Math.max(1, Math.ceil(total / state.pageSize));
    if (state.page > totalPages) state.page = totalPages;

    const start = (state.page - 1) * state.pageSize;
    const end = Math.min(total, start + state.pageSize);
    const slice = currentInstRows.slice(start, end);

    $("inst-table-info").textContent =
      total === 0
        ? "No institutions match the current filters."
        : `Showing ${fmtInt(start + 1)}–${fmtInt(end)} of ${fmtInt(total)} institutions (click any row for breakdown & aliases)`;
    $("page-indicator").textContent = `${state.page} / ${totalPages}`;
    $("prev-page").disabled = state.page <= 1;
    $("next-page").disabled = state.page >= totalPages;

    if (slice.length === 0) {
      tbody.innerHTML = `<tr><td colspan="14" class="loading-cell">No matching institutions. Try loosening filters or resetting.</td></tr>`;
      return;
    }

    const maxFp = currentInstRows.reduce((m, r) => (r.fp > m ? r.fp : m), 0.001);
    const htmlParts = new Array(slice.length);
    for (let i = 0; i < slice.length; i++) {
      const r = slice[i];
      const rank = start + i + 1;
      const barW = Math.max(1.5, Math.min(100, (r.fp / maxFp) * 100));
      const euBadge = r.isEu ? `<span class="badge badge-eu">EU</span>` : "";
      const citySub = r.city ? `<div class="inst-sub">${escHtml(r.city)}</div>` : "";
      const typeNice = (TYPE_LABELS[r.type] || r.type).split(" / ")[0];
      htmlParts[i] = `<tr data-inst-idx="${r.idx}">
        <td class="col-rank">${rank}</td>
        <td><div class="inst-name">${escHtml(r.name)}</div>${citySub}</td>
        <td>${escHtml(r.country)}${euBadge}</td>
        <td><span class="badge badge-type badge-${escHtml(r.type)}">${escHtml(typeNice)}</span></td>
        <td class="num"><div class="fp-cell"><div class="bar-wrap"><div class="bar-fill" style="width:${barW.toFixed(1)}%"></div></div><span class="fp-num">${fmtNum(r.fp, 2)}</span></div></td>
        <td class="num">${fmtNum(r.share, 2)}%</td>
        <td class="num">${r.iclr > 0 ? fmtNum(r.iclr, 2) : "—"}</td>
        <td class="num">${r.cvpr > 0 ? fmtNum(r.cvpr, 2) : "—"}</td>
        <td class="num">${r.acl > 0 ? fmtNum(r.acl, 2) : "—"}</td>
        <td class="num">${r.icml > 0 ? fmtNum(r.icml, 2) : "—"}</td>
        <td class="num">${r.neurips > 0 ? fmtNum(r.neurips, 2) : "—"}</td>
        <td class="num">${fmtNum(r.wa, 1)}</td>
        <td class="num">${fmtInt(r.pc)}</td>
        <td class="num">${fmtNum(r.avg, 2)}</td>
      </tr>`;
    }
    tbody.innerHTML = htmlParts.join("");

    tbody.querySelectorAll("tr[data-inst-idx]").forEach((tr) => {
      tr.addEventListener("click", () => openDetailModal(parseInt(tr.dataset.instIdx, 10)));
    });
  }

  function renderCountriesTable() {
    const tbody = $("country-tbody");
    const rows = currentCountryRows;
    $("country-table-info").textContent = `${fmtInt(rows.length)} countries / blocs matching current scope`;

    if (rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="12" class="loading-cell">No matching countries.</td></tr>`;
      return;
    }

    const maxFp = rows.reduce((m, r) => (r.fp > m ? r.fp : m), 0.001);
    tbody.innerHTML = rows
      .map((r, i) => {
        const barW = Math.max(1.5, Math.min(100, (r.fp / maxFp) * 100));
        const euBadge = r.isEu ? `<span class="badge badge-eu">EU-27</span>` : "";
        return `<tr data-filter-region="${escHtml(r.filterRegion)}">
          <td class="col-rank">${i + 1}</td>
          <td><span class="inst-name">${escHtml(r.name)}</span> ${euBadge}</td>
          <td>${escHtml(r.continent)}</td>
          <td class="num"><div class="fp-cell"><div class="bar-wrap"><div class="bar-fill" style="width:${barW.toFixed(1)}%"></div></div><span class="fp-num">${fmtNum(r.fp, 2)}</span></div></td>
          <td class="num">${fmtNum(r.share, 2)}%</td>
          <td class="num">${fmtNum(r.iclr, 2)}</td>
          <td class="num">${fmtNum(r.cvpr, 2)}</td>
          <td class="num">${fmtNum(r.acl, 2)}</td>
          <td class="num">${fmtNum(r.icml, 2)}</td>
          <td class="num">${fmtNum(r.neurips, 2)}</td>
          <td class="num">${fmtNum(r.wa, 1)}</td>
          <td class="num">${fmtInt(r.insts)}</td>
        </tr>`;
      })
      .join("");

    tbody.querySelectorAll("tr[data-filter-region]").forEach((tr) => {
      tr.addEventListener("click", () => {
        const targetRegion = tr.dataset.filterRegion;
        state.view = "institutions";
        document.querySelectorAll(".tab").forEach((b) => {
          const active = b.dataset.view === "institutions";
          b.classList.toggle("active", active);
          b.setAttribute("aria-selected", active ? "true" : "false");
        });
        $("view-institutions").style.display = "";
        $("view-countries").style.display = "none";
        $("eu-bloc-toggle-wrap").style.display = "none";
        setRegion(targetRegion);
      });
    });
  }

  async function ensureDetailsLoaded() {
    if (DETAILS) return DETAILS;
    if (!DETAILS_PROMISE) {
      DETAILS_PROMISE = fetch("data/details_2026.json")
        .then((r) => (r.ok ? r.json() : {}))
        .catch(() => ({}));
    }
    DETAILS = await DETAILS_PROMISE;
    return DETAILS;
  }

  async function openDetailModal(instIdx) {
    const inst = DATA.institutions[instIdx];
    const meta = DATA.meta;
    const cc = inst[1];
    const countryName = COUNTRY_NAME_BY_CC[cc] || cc;
    const cont = meta.continents[inst[2]];
    const typeKey = meta.types[inst[3]];
    const city = inst[4];
    const isEu = inst[5] === 1;
    const ror = inst[7];
    const website = inst[8];

    $("modal-title").textContent = inst[0];
    const metaBits = [
      `<span>${escHtml(city ? `${city}, ${countryName}` : countryName)}${isEu ? ' <span class="badge badge-eu">EU-27</span>' : ""}</span>`,
      `<span>${escHtml(cont)}</span>`,
      `<span class="badge badge-type badge-${escHtml(typeKey)}">${escHtml(TYPE_LABELS[typeKey] || typeKey)}</span>`,
    ];
    if (ror) metaBits.push(`<a href="https://ror.org/${escHtml(ror)}" target="_blank" rel="noopener">ROR: ${escHtml(ror)}</a>`);
    if (website) metaBits.push(`<a href="${escHtml(website)}" target="_blank" rel="noopener">Website ↗</a>`);
    $("modal-meta").innerHTML = metaBits.join("");

    // Breakdown by conference / track / tier from DATA.cells
    const instCells = DATA.cells.filter((c) => c[0] === instIdx);
    instCells.sort((a, b) => b[4] - a[4]);
    const totalFp = instCells.reduce((s, c) => s + c[4], 0);
    const totalWa = instCells.reduce((s, c) => s + c[5], 0);
    const totalPc = instCells.reduce((s, c) => s + c[6], 0);

    let html = `<div class="detail-section">
      <h3>2026 Breakdown by Conference, Track &amp; Decision Tier</h3>
      <table class="detail-table">
        <thead><tr><th>Conference</th><th>Track</th><th>Tier</th><th class="num">Frac. Papers</th><th class="num">Weighted Authors</th><th class="num">Papers (Any)</th></tr></thead>
        <tbody>
          ${instCells
            .map(
              (c) => `<tr>
                <td>${escHtml(meta.conf_names[c[1]])} 2026</td>
                <td>${escHtml(meta.track_names[c[2]])}</td>
                <td>${escHtml(meta.tier_names[c[3]])}</td>
                <td class="num"><strong>${fmtNum(c[4], 2)}</strong></td>
                <td class="num">${fmtNum(c[5], 1)}</td>
                <td class="num">${fmtInt(c[6])}</td>
              </tr>`
            )
            .join("")}
          <tr style="background:#f8fafc;font-weight:700;">
            <td colspan="3">Total (All 2026 Proceedings)</td>
            <td class="num">${fmtNum(totalFp, 2)}</td>
            <td class="num">${fmtNum(totalWa, 1)}</td>
            <td class="num">${fmtInt(totalPc)}</td>
          </tr>
        </tbody>
      </table>
    </div>`;

    $("modal-body").innerHTML = html + `<div id="modal-lazy" class="detail-section"><p class="hint-text">Loading research areas &amp; mapped raw aliases…</p></div>`;
    $("detail-modal").classList.add("open");
    $("detail-modal").setAttribute("aria-hidden", "false");

    const allDetails = await ensureDetailsLoaded();
    const instMap = allDetails.inst || allDetails;
    const osPapersCatalog = allDetails.papers || [];
    const det = instMap[String(instIdx)];
    let extra = "";

    // Collapsible card for Oral & Spotlight papers
    if (det && det.p && det.p.length > 0) {
      const paperEntries = det.p.map(([pIdx, af, wa]) => {
        const p = osPapersCatalog[pIdx];
        return {
          title: p[0],
          conf: meta.conf_names[p[1]],
          tier: meta.tier_names[p[2]],
          track: meta.track_names[p[3]],
          url: p[4],
          numAuthors: p[5],
          area: p[6],
          af,
          wa,
        };
      });
      const oralCount = paperEntries.filter((x) => x.tier === "Oral").length;
      const spotCount = paperEntries.filter((x) => x.tier === "Spotlight").length;
      const summaryBadges = [];
      if (oralCount > 0) summaryBadges.push(`<span class="badge badge-oral">${oralCount} Oral</span>`);
      if (spotCount > 0) summaryBadges.push(`<span class="badge badge-spotlight">${spotCount} Spotlight</span>`);

      const filterBar =
        oralCount > 0 && spotCount > 0
          ? `<div class="os-filter-bar">
              <button type="button" class="os-filter-btn active" data-os-tier="ALL">All (${paperEntries.length})</button>
              <button type="button" class="os-filter-btn" data-os-tier="Oral">Oral (${oralCount})</button>
              <button type="button" class="os-filter-btn" data-os-tier="Spotlight">Spotlight (${spotCount})</button>
            </div>`
          : "";

      const rowsHtml = paperEntries
        .map((x) => {
          const titleEl = x.url
            ? `<a href="${escHtml(x.url)}" target="_blank" rel="noopener" class="paper-link">${escHtml(x.title)} ↗</a>`
            : `<span class="paper-title-plain">${escHtml(x.title)}</span>`;
          const tierClass = x.tier === "Oral" ? "badge-oral" : "badge-spotlight";
          const trackNote = x.track !== "Main Conference" ? ` · ${escHtml(x.track)}` : "";
          const areaNote = x.area ? ` · ${escHtml(x.area)}` : "";
          return `<tr data-tier="${escHtml(x.tier)}">
            <td>
              <div class="paper-row-badges">
                <span class="badge ${tierClass}">${escHtml(x.tier)}</span>
                <span class="badge badge-conf">${escHtml(x.conf)} 2026</span>
                <span class="paper-meta-inline">${trackNote}${areaNote}</span>
              </div>
              <div class="paper-row-title">${titleEl}</div>
            </td>
            <td class="num" style="white-space:nowrap;">
              <strong>${fmtNum(x.af, 2)}</strong>
              <div class="inst-sub">${fmtNum(x.wa, 1)}/${x.numAuthors} auth</div>
            </td>
          </tr>`;
        })
        .join("");

      extra += `<details class="collapsible-card detail-section">
        <summary class="collapsible-summary">
          <div class="collapsible-title-wrap">
            <span class="collapsible-chevron" aria-hidden="true">▸</span>
            <span class="collapsible-title">Oral &amp; Spotlight Papers</span>
            <span class="collapsible-badges">${summaryBadges.join(" ")}</span>
          </div>
          <span class="collapsible-hint">Click to expand (${paperEntries.length})</span>
        </summary>
        <div class="collapsible-content">
          ${filterBar}
          <div class="os-table-wrap">
            <table class="detail-table os-table">
              <thead><tr><th>Paper</th><th class="num">Credit</th></tr></thead>
              <tbody>${rowsHtml}</tbody>
            </table>
          </div>
        </div>
      </details>`;
    } else {
      extra += `<div class="detail-section"><p class="hint-text">No Oral or Spotlight papers for this institution in 2026.</p></div>`;
    }

    if (det && det.r && det.r.length > 0) {
      extra += `<div class="detail-section">
        <h3>Top Primary Research Areas (Fractional Papers)</h3>
        <table class="detail-table">
          <thead><tr><th>Research Area</th><th class="num">Fractional Papers</th></tr></thead>
          <tbody>
            ${det.r.map(([area, fp]) => `<tr><td>${escHtml(area)}</td><td class="num"><strong>${fmtNum(fp, 2)}</strong></td></tr>`).join("")}
          </tbody>
        </table>
      </div>`;
    }
    if (det && det.a && det.a.length > 0) {
      extra += `<div class="detail-section">
        <h3>Top Raw Affiliation Strings Merged Into This Institution</h3>
        <div class="alias-list">
          ${det.a.map(([alias, cnt]) => `<span class="alias-chip">${escHtml(alias)} <strong>(${fmtInt(cnt)})</strong></span>`).join("")}
        </div>
      </div>`;
    }
    const lazyEl = $("modal-lazy");
    if (lazyEl) {
      lazyEl.innerHTML = extra;
      lazyEl.querySelectorAll(".os-filter-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          const target = btn.dataset.osTier;
          lazyEl.querySelectorAll(".os-filter-btn").forEach((b) => b.classList.toggle("active", b === btn));
          lazyEl.querySelectorAll(".os-table tbody tr").forEach((tr) => {
            tr.style.display = target === "ALL" || tr.dataset.tier === target ? "" : "none";
          });
        });
      });
    }
  }

  function closeModal() {
    $("detail-modal").classList.remove("open");
    $("detail-modal").setAttribute("aria-hidden", "true");
  }

  function exportCurrentCSV() {
    const csvEsc = (v) => {
      const s = String(v ?? "");
      return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    let lines = [];
    let filename = "";
    if (state.view === "institutions") {
      filename = `ml_2026_institutions_${state.region.replace(/[^a-zA-Z0-9_-]/g, "_")}.csv`;
      lines.push(
        ["rank", "institution", "country", "country_code", "is_eu27", "continent", "city", "type",
         "fractional_papers", "share_pct", "iclr_fractional_papers", "cvpr_fractional_papers", "acl_fractional_papers",
         "icml_fractional_papers", "neurips_fractional_papers",
         "weighted_authors", "papers_any_author", "avg_share_per_paper", "ror_id"].join(",")
      );
      currentInstRows.forEach((r, i) => {
        lines.push([
          i + 1, r.name, r.country, r.cc, r.isEu ? 1 : 0, r.continent, r.city, r.type,
          r.fp.toFixed(4), r.share.toFixed(4), r.iclr.toFixed(4), r.cvpr.toFixed(4), r.acl.toFixed(4),
          r.icml.toFixed(4), r.neurips.toFixed(4),
          r.wa.toFixed(4), r.pc, r.avg.toFixed(4), r.ror ? `https://ror.org/${r.ror}` : "",
        ].map(csvEsc).join(","));
      });
    } else {
      filename = `ml_2026_countries_${state.region.replace(/[^a-zA-Z0-9_-]/g, "_")}.csv`;
      lines.push(
        ["rank", "country_or_bloc", "code", "is_eu27", "continent", "fractional_papers", "share_pct",
         "iclr_fractional_papers", "cvpr_fractional_papers", "acl_fractional_papers",
         "icml_fractional_papers", "neurips_fractional_papers", "weighted_authors", "num_institutions"].join(",")
      );
      currentCountryRows.forEach((r, i) => {
        lines.push([
          i + 1, r.name, r.cc, r.isEu ? 1 : 0, r.continent, r.fp.toFixed(4), r.share.toFixed(4),
          r.iclr.toFixed(4), r.cvpr.toFixed(4), r.acl.toFixed(4), r.icml.toFixed(4), r.neurips.toFixed(4), r.wa.toFixed(4), r.insts,
        ].map(csvEsc).join(","));
      });
    }

    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }

  init();
})();
