const API_BASE = ""; 
const ORG_ID = 1;    

const state = {
  page: 1,
  pageSize: 50,
  q: "",
  includeTerminated: false,

  status: new Set(["Active", "Not started"]),
  locations: new Set(),
  companies: new Set(),
  departments: new Set(),
  positions: new Set(),

  total: 0,
  columns: [],
  items: [],
  range_text: "0-0 of 0",
};

function qs(id) { return document.getElementById(id); }
function esc(s) { return (s ?? "").toString(); }

async function apiGet(path) {
  const res = await fetch(API_BASE + path, {
    headers: { "X-Org-Id": String(ORG_ID) }
  });
  if (!res.ok) throw new Error(await res.text());
  return await res.json();
}

function buildUrl() {
  const p = new URLSearchParams();
  if (state.q) p.set("q", state.q);
  p.set("page", String(state.page));
  p.set("page_size", String(state.pageSize));
  p.set("include_terminated", state.includeTerminated ? "true" : "false");

  for (const s of state.status) p.append("status", s);
  for (const v of state.locations) p.append("locations", v);
  for (const v of state.companies) p.append("companies", v);
  for (const v of state.departments) p.append("departments", v);
  for (const v of state.positions) p.append("positions", v);

  return `/employees/search?${p.toString()}`;
}


function badgeClass(status) {
  if (status === "Not started") return "badge notstarted";
  if (status === "Terminated") return "badge terminated";
  return "badge";
}

function renderTable() {
  const thead = qs("thead");
  const tbody = qs("tbody");
  thead.innerHTML = "";
  tbody.innerHTML = "";

  const headers = ["", ...state.columns.map(c => c.toUpperCase().replaceAll("_", " "))];
  for (const h of headers) {
    const th = document.createElement("th");
    th.textContent = h;
    thead.appendChild(th);
  }

  for (const row of state.items) {
    const tr = document.createElement("tr");

    const tdA = document.createElement("td");
    const av = document.createElement("div");
    av.className = "avatar";
    av.textContent = esc(row.initials || "");
    tdA.appendChild(av);
    tr.appendChild(tdA);

    for (const col of state.columns) {
      const td = document.createElement("td");

      if (col === "contact_info") {
        const wrap = document.createElement("div");
        wrap.className = "contact";

        const email = row.contact_info?.email || "";
        const phone = row.contact_info?.phone || "";

        const a1 = document.createElement("a");
        a1.className = "cicon";
        a1.href = email ? `mailto:${email}` : "javascript:void(0)";
        a1.title = email || "No email";
        a1.textContent = "✉";

        const a2 = document.createElement("a");
        a2.className = "cicon";
        a2.href = phone ? `tel:${phone}` : "javascript:void(0)";
        a2.title = phone || "No phone";
        a2.textContent = "☎";

        wrap.appendChild(a1);
        wrap.appendChild(a2);
        td.appendChild(wrap);
      } else if (col === "status") {
        const b = document.createElement("span");
        b.className = badgeClass(row.status);
        b.textContent = (row.status || "").toUpperCase();
        td.appendChild(b);
      } else {
        let v = row[col];
        if (v === null || v === undefined || String(v).trim() === "") {
          v = "No " + col.replaceAll("_", " ");
        }
        td.textContent = esc(v);
      }

      tr.appendChild(td);
    }

    tbody.appendChild(tr);
  }

  qs("rangeText").textContent = state.range_text || "0-0 of 0";
}

function renderPages() {
  const pages = qs("pages");
  pages.innerHTML = "";

  const totalPages = Math.max(1, Math.ceil(state.total / state.pageSize));
  const cur = state.page;

  const start = Math.max(1, cur - 2);
  const end = Math.min(totalPages, cur + 3);

  for (let p = start; p <= end; p++) {
    const btn = document.createElement("button");
    btn.className = "pagebtn" + (p === cur ? " active" : "");
    btn.textContent = String(p);
    btn.onclick = () => { state.page = p; load(); };
    pages.appendChild(btn);
  }

  qs("prev").disabled = cur <= 1;
  qs("next").disabled = cur >= totalPages;
}

async function load() {
  const data = await apiGet(buildUrl());
  state.items = data.items || [];
  state.columns = data.columns || [];
  state.total = data.total || 0;
  state.range_text = data.range_text || "0-0 of 0";

  renderTable();
  renderPages();
}


function openDrawer() {
  qs("overlay").classList.remove("hidden");
  qs("drawer").classList.remove("hidden");
}
function closeDrawer() {
  qs("overlay").classList.add("hidden");
  qs("drawer").classList.add("hidden");
  closeAllMenus();
}

function setButtonText(key, placeholder) {
  const btn = qs("dd-" + key);
  if (!btn) return;

  const selected = state[key];
  const textEl = btn.querySelector(".dd-text");
  if (!selected || selected.size === 0) {
    textEl.textContent = placeholder;
    btn.classList.remove("open");
  } else {
    textEl.textContent = `${selected.size} selected`;
    btn.classList.add("open");
  }
}

function buildDropdown(key, placeholder, values) {
  const menu = qs("menu-" + key);
  if (!menu) return;
  menu.innerHTML = "";

  for (const v of values) {
    const row = document.createElement("label");
    row.className = "dd-item";

    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.value = v;
    cb.checked = state[key].has(v);

    cb.onchange = () => {
      if (cb.checked) state[key].add(v);
      else state[key].delete(v);
      setButtonText(key, placeholder);
    };

    const sp = document.createElement("span");
    sp.textContent = v;

    row.appendChild(cb);
    row.appendChild(sp);
    menu.appendChild(row);
  }

  setButtonText(key, placeholder);
}

function toggleMenu(key) {
  const menu = qs("menu-" + key);
  if (!menu) return;

  const opened = menu.classList.contains("open");

  document.querySelectorAll(".dd-menu").forEach(m => m.classList.remove("open"));

  if (!opened) menu.classList.add("open");
}

function closeAllMenus() {
  document.querySelectorAll(".dd-menu").forEach(m => m.classList.remove("open"));
}

async function loadFilterOptions() {
  const data = await apiGet(`/employees/filters?include_terminated=${state.includeTerminated ? "true" : "false"}`);

  buildDropdown("locations", "Locations", data.locations || []);
  buildDropdown("companies", "Companies", data.companies || []);
  buildDropdown("departments", "Departments", data.departments || []);
  buildDropdown("positions", "Positions", data.positions || []);
}

function bind() {
  qs("q").addEventListener("input", (e) => {
    state.q = e.target.value;
    state.page = 1;
    clearTimeout(window.__t);
    window.__t = setTimeout(() => load().catch(console.error), 250);
  });

  qs("pageSize").addEventListener("change", (e) => {
    state.pageSize = parseInt(e.target.value, 10);
    state.page = 1;
    load().catch(console.error);
  });

  qs("includeTerminated").addEventListener("change", async (e) => {
    state.includeTerminated = !!e.target.checked;
    state.page = 1;
    await loadFilterOptions();
    await load();
  });

  qs("prev").onclick = () => {
    if (state.page > 1) {
      state.page -= 1;
      load().catch(console.error);
    }
  };
  qs("next").onclick = () => {
    state.page += 1;
    load().catch(console.error);
  };

  qs("openFilters").onclick = async () => {
    await loadFilterOptions();
    openDrawer();
  };
  qs("closeFilters").onclick = closeDrawer;
  qs("overlay").onclick = closeDrawer;

  ["locations", "companies", "departments", "positions"].forEach((key) => {
    const btn = qs("dd-" + key);
    if (!btn) return;
    btn.onclick = (e) => {
      e.preventDefault();
      e.stopPropagation();
      toggleMenu(key);
    };
  });

  document.addEventListener("click", () => closeAllMenus());

  qs("applyFilters").onclick = async () => {
    state.status = new Set(Array.from(document.querySelectorAll(".st"))
      .filter(x => x.checked)
      .map(x => x.value)
    );

    state.page = 1;
    closeDrawer();
    await load();
  };

  qs("clearFilters").onclick = () => {
    document.querySelectorAll(".st").forEach(x => {
      x.checked = (x.value !== "Terminated");
    });
    state.status = new Set(["Active", "Not started"]);

    ["locations", "companies", "departments", "positions"].forEach((k) => {
      state[k].clear();

      const menu = qs("menu-" + k);
      if (menu) {
        Array.from(menu.querySelectorAll("input[type=checkbox]")).forEach(cb => cb.checked = false);
      }
      const placeholder = k.charAt(0).toUpperCase() + k.slice(1);
      setButtonText(k, placeholder);
    });
  };
}

bind();
load().catch(console.error);