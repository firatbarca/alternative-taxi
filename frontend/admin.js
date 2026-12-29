/**
 * Administrator Control Plane JS — Zero innerHTML, Trusted-Types Safe
 */

const TOKEN_STORAGE_KEY = "alt_taxi_admin_token";

const adminState = {
  token: "",
  markets: [],
  providers: [],
  editingPack: null,
};

const el = {
  authGate: document.getElementById("auth-gate"),
  authForm: document.getElementById("auth-form"),
  authTokenInput: document.getElementById("admin-token-input"),
  authError: document.getElementById("auth-error"),
  console: document.getElementById("admin-console"),
  refreshBtn: document.getElementById("refresh-all-btn"),
  logoutBtn: document.getElementById("logout-btn"),
  kpiActiveMarkets: document.getElementById("kpi-active-markets"),
  kpiBlockedMarkets: document.getElementById("kpi-blocked-markets"),
  kpiTotalProviders: document.getElementById("kpi-total-providers"),
  kpiBlockedProviders: document.getElementById("kpi-blocked-providers"),
  kpiCalibrations: document.getElementById("kpi-calibrations"),
  marketsTbody: document.getElementById("markets-tbody"),
  catalogTbody: document.getElementById("catalog-tbody"),
  regionImportBtns: document.getElementById("region-import-btns"),
  jsonImportForm: document.getElementById("json-import-form"),
  jsonImportTextarea: document.getElementById("json-import-textarea"),
  providersTbody: document.getElementById("providers-tbody"),
  calibrationsTbody: document.getElementById("calibrations-tbody"),
  auditTbody: document.getElementById("audit-tbody"),
  settingsForm: document.getElementById("settings-form"),
  addCityBtn: document.getElementById("add-city-btn"),
  cityDialog: document.getElementById("city-dialog"),
  cityDialogTitle: document.getElementById("city-dialog-title"),
  cityForm: document.getElementById("city-form"),
  cancelCityBtn: document.getElementById("cancel-city-btn"),
  provDialog: document.getElementById("provider-dialog"),
  provDialogTitle: document.getElementById("prov-dialog-title"),
  provForm: document.getElementById("provider-form"),
  cancelProvBtn: document.getElementById("cancel-prov-btn"),
  toast: document.getElementById("toast"),
};

function clearNode(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}

let toastTimer = null;
function showToast(msg) {
  el.toast.textContent = msg;
  el.toast.hidden = false;
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.toast.hidden = true;
  }, 3200);
}

async function adminFetch(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      "X-Admin-Token": adminState.token,
      ...(options.headers || {}),
    },
  });
  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || data.error || `HTTP ${response.status}`);
  }
  return data;
}

function makeCell(text, label) {
  const td = document.createElement("td");
  td.dataset.label = label;
  td.textContent = String(text);
  return td;
}

function makeBadge(text, variant) {
  const span = document.createElement("span");
  span.className = `badge badge-${variant}`;
  span.textContent = text;
  return span;
}

// ---------- Renderers ----------
function renderMarkets(markets) {
  adminState.markets = markets;
  clearNode(el.marketsTbody);

  for (const m of markets) {
    const tr = document.createElement("tr");

    const th = document.createElement("th");
    th.scope = "row";
    th.textContent = m.city_name + (m.is_custom ? " ★" : "");
    tr.appendChild(th);

    tr.appendChild(makeCell(m.country_code, "Country"));
    tr.appendChild(makeCell(m.currency, "Currency"));
    tr.appendChild(makeCell(m.provider_count, "Providers"));
    tr.appendChild(makeCell(m.airport_codes.join(", ") || "—", "Airports"));

    const statusTd = document.createElement("td");
    statusTd.dataset.label = "Status";
    statusTd.appendChild(makeBadge(m.is_blocked ? "Blocked" : "Active", m.is_blocked ? "danger" : "good"));
    tr.appendChild(statusTd);

    const actionsTd = document.createElement("td");
    actionsTd.dataset.label = "Actions";
    const wrap = document.createElement("div");
    wrap.className = "row-actions";

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "btn btn-ghost btn-xs";
    editBtn.textContent = "Edit";
    editBtn.addEventListener("click", () => openEditCityDialog(m));
    wrap.appendChild(editBtn);

    const addProvBtn = document.createElement("button");
    addProvBtn.type = "button";
    addProvBtn.className = "btn btn-ghost btn-xs";
    addProvBtn.textContent = "+ Provider";
    addProvBtn.addEventListener("click", () => openAddProviderDialog(m));
    wrap.appendChild(addProvBtn);

    const blockBtn = document.createElement("button");
    blockBtn.type = "button";
    blockBtn.className = m.is_blocked ? "btn btn-primary btn-xs" : "btn btn-danger-ghost btn-xs";
    blockBtn.textContent = m.is_blocked ? "Unblock" : "Block";
    blockBtn.addEventListener("click", async () => {
      try {
        await adminFetch(`/v1/admin/markets/${encodeURIComponent(m.city_slug)}/block`, {
          method: "PATCH",
          body: JSON.stringify({ is_blocked: !m.is_blocked }),
        });
        showToast(`${m.city_name} ${!m.is_blocked ? "blocked" : "unblocked"}.`);
        await refreshAll();
      } catch (err) {
        showToast(err.message);
      }
    });
    wrap.appendChild(blockBtn);

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "btn btn-ghost btn-xs";
    delBtn.textContent = m.has_base_pack ? "Reset" : "Delete";
    delBtn.addEventListener("click", async () => {
      try {
        const res = await adminFetch(`/v1/admin/markets/${encodeURIComponent(m.city_slug)}`, {
          method: "DELETE",
        });
        showToast(`${m.city_name}: ${res.status}.`);
        await refreshAll();
      } catch (err) {
        showToast(err.message);
      }
    });
    wrap.appendChild(delBtn);

    actionsTd.appendChild(wrap);
    tr.appendChild(actionsTd);
    el.marketsTbody.appendChild(tr);
  }
}

function renderProviders(providers) {
  adminState.providers = providers;
  clearNode(el.providersTbody);

  for (const p of providers) {
    const tr = document.createElement("tr");

    const th = document.createElement("th");
    th.scope = "row";
    th.textContent = p.provider_name;
    tr.appendChild(th);

    tr.appendChild(makeCell(p.provider_id, "ID"));
    tr.appendChild(makeCell(`${p.cities.length} cities`, "Coverage"));
    tr.appendChild(makeCell(p.product_count, "Products"));

    const statusTd = document.createElement("td");
    statusTd.dataset.label = "Status";
    statusTd.appendChild(
      makeBadge(p.is_blocked ? "Blocked Globally" : "Active", p.is_blocked ? "danger" : "good")
    );
    tr.appendChild(statusTd);

    const actTd = document.createElement("td");
    actTd.dataset.label = "Action";
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = p.is_blocked ? "btn btn-primary btn-xs" : "btn btn-danger-ghost btn-xs";
    btn.textContent = p.is_blocked ? "Unblock Globally" : "Block Globally";
    btn.addEventListener("click", async () => {
      try {
        await adminFetch(`/v1/admin/providers/${encodeURIComponent(p.provider_id)}/block`, {
          method: "PATCH",
          body: JSON.stringify({
            is_blocked: !p.is_blocked,
            reason: !p.is_blocked ? "Blocked via Admin Dashboard" : "",
          }),
        });
        showToast(`${p.provider_name} ${!p.is_blocked ? "blocked" : "unblocked"} globally.`);
        await refreshAll();
      } catch (err) {
        showToast(err.message);
      }
    });
    actTd.appendChild(btn);
    tr.appendChild(actTd);
    el.providersTbody.appendChild(tr);
  }
}

function renderCalibrations(rows) {
  clearNode(el.calibrationsTbody);
  if (!rows.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 7;
    td.textContent = "No anonymous user fare reports submitted yet.";
    tr.appendChild(td);
    el.calibrationsTbody.appendChild(tr);
    return;
  }
  for (const r of rows) {
    const tr = document.createElement("tr");
    const th = document.createElement("th");
    th.scope = "row";
    th.textContent = `#${r.id}`;
    tr.appendChild(th);
    tr.appendChild(makeCell(r.city_slug, "City"));
    tr.appendChild(makeCell(r.provider_id, "Provider"));
    tr.appendChild(makeCell(`${r.distance_km} km`, "Distance"));
    tr.appendChild(makeCell(`${r.paid_amount} ${r.currency}`, "Paid"));
    tr.appendChild(makeCell(`${r.origin_geohash} → ${r.destination_geohash}`, "Geohash"));

    const actTd = document.createElement("td");
    actTd.dataset.label = "Action";
    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "btn btn-danger-ghost btn-xs";
    delBtn.textContent = "Delete";
    delBtn.addEventListener("click", async () => {
      try {
        await adminFetch(`/v1/admin/calibrations/${r.id}`, { method: "DELETE" });
        showToast(`Deleted fare report #${r.id}.`);
        await refreshAll();
      } catch (err) {
        showToast(err.message);
      }
    });
    actTd.appendChild(delBtn);
    tr.appendChild(actTd);
    el.calibrationsTbody.appendChild(tr);
  }
}

function renderAudit(rows) {
  clearNode(el.auditTbody);
  if (!rows.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 4;
    td.textContent = "No administrative actions recorded yet.";
    tr.appendChild(td);
    el.auditTbody.appendChild(tr);
    return;
  }
  for (const r of rows) {
    const tr = document.createElement("tr");
    const th = document.createElement("th");
    th.scope = "row";
    th.textContent = r.created_at.replace("T", " ").slice(0, 19);
    tr.appendChild(th);
    tr.appendChild(makeCell(r.action, "Action"));
    tr.appendChild(makeCell(r.target, "Target"));
    tr.appendChild(makeCell(r.details || "—", "Details"));
    el.auditTbody.appendChild(tr);
  }
}

function renderSettings(s) {
  el.settingsForm.elements.offline_mode.checked = Boolean(s.offline_mode);
  el.settingsForm.elements.default_display_currency.value = s.default_display_currency;
  el.settingsForm.elements.rate_limit_per_minute.value = s.rate_limit_per_minute;
  el.settingsForm.elements.surge_warning_multiplier.value = s.surge_warning_multiplier;
  el.settingsForm.elements.maintenance_banner.value = s.maintenance_banner || "";
}

function renderCatalog(items) {
  clearNode(el.catalogTbody);
  for (const item of items) {
    const tr = document.createElement("tr");
    const th = document.createElement("th");
    th.scope = "row";
    th.textContent = `${item.city_name} (${item.country_code})`;
    tr.appendChild(th);

    tr.appendChild(makeCell(item.region, "Region"));
    const apText = item.airport_flat_rate
      ? `${item.airport_code} (Flat ${item.airport_flat_rate} ${item.currency})`
      : item.airport_code;
    tr.appendChild(makeCell(apText, "Airport"));
    tr.appendChild(
      makeCell(`${item.transit_line} (${item.transit_price} ${item.currency})`, "Transit Benchmark")
    );
    tr.appendChild(makeCell(item.providers.join(", "), "Providers"));

    const stTd = document.createElement("td");
    stTd.dataset.label = "Status";
    stTd.appendChild(
      makeBadge(item.installed ? "Installed" : "Available", item.installed ? "good" : "warn")
    );
    tr.appendChild(stTd);

    const actTd = document.createElement("td");
    actTd.dataset.label = "Action";
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = item.installed ? "btn btn-ghost btn-xs" : "btn btn-primary btn-xs";
    btn.textContent = item.installed ? "Re-Import" : "Import";
    btn.addEventListener("click", async () => {
      try {
        await adminFetch("/v1/admin/open-data/import", {
          method: "POST",
          body: JSON.stringify({ city_slugs: [item.city_slug] }),
        });
        showToast(`Imported ${item.city_name} into live map!`);
        await refreshAll();
      } catch (err) {
        showToast(err.message);
      }
    });
    actTd.appendChild(btn);
    tr.appendChild(actTd);
    el.catalogTbody.appendChild(tr);
  }
}

async function refreshAll() {
  const [overview, markets, catalog, providers, calibrations] = await Promise.all([
    adminFetch("/v1/admin/overview"),
    adminFetch("/v1/admin/markets"),
    adminFetch("/v1/admin/open-data/catalog"),
    adminFetch("/v1/admin/providers"),
    adminFetch("/v1/admin/calibrations"),
  ]);

  el.kpiActiveMarkets.textContent = String(overview.active_markets);
  el.kpiBlockedMarkets.textContent = String(overview.blocked_markets);
  el.kpiTotalProviders.textContent = String(overview.total_providers);
  el.kpiBlockedProviders.textContent = String(overview.blocked_providers);
  el.kpiCalibrations.textContent = String(overview.calibrations_count);

  renderMarkets(markets);
  renderCatalog(catalog);
  renderProviders(providers);
  renderSettings(overview.runtime_settings);
  renderCalibrations(calibrations);
  renderAudit(overview.recent_audit || []);
}

// ---------- Modals ----------
function openCreateCityDialog() {
  adminState.editingPack = null;
  document.getElementById("city-mode").value = "create";
  el.cityDialogTitle.textContent = "Add New Global City Market";
  el.cityForm.reset();
  document.getElementById("city-slug").readOnly = false;
  el.cityDialog.showModal();
}

function openEditCityDialog(marketRow) {
  const pack = marketRow.pack;
  adminState.editingPack = pack;
  document.getElementById("city-mode").value = "edit";
  el.cityDialogTitle.textContent = `Edit ${pack.city_name}`;
  document.getElementById("city-slug").value = pack.city_slug;
  document.getElementById("city-slug").readOnly = true;
  document.getElementById("city-name").value = pack.city_name;
  document.getElementById("city-country").value = pack.country_code;
  document.getElementById("city-currency").value = pack.currency;
  document.getElementById("city-tz").value = pack.timezone;
  document.getElementById("city-unit").value = pack.distance_unit;
  document.getElementById("city-lat").value = pack.center_lat;
  document.getElementById("city-lon").value = pack.center_lon;
  if (pack.regulated_taxi) {
    document.getElementById("city-flag").value = pack.regulated_taxi.flag_drop;
    document.getElementById("city-t1").value = pack.regulated_taxi.t1_per_km;
    document.getElementById("city-t2").value = pack.regulated_taxi.t2_per_km;
    document.getElementById("city-wait").value = pack.regulated_taxi.waiting_per_hour;
  }
  el.cityDialog.showModal();
}

function openAddProviderDialog(marketRow) {
  document.getElementById("prov-city-slug").value = marketRow.city_slug;
  el.provDialogTitle.textContent = `Add Provider to ${marketRow.city_name}`;
  el.provForm.reset();
  el.provDialog.showModal();
}

// ---------- Accessible Tabs Wiring ----------
function initTabs() {
  const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
  const panels = Array.from(document.querySelectorAll('[role="tabpanel"]'));

  const activate = (targetTab) => {
    for (const tab of tabs) {
      tab.setAttribute("aria-selected", String(tab === targetTab));
    }
    for (const panel of panels) {
      panel.hidden = panel.id !== targetTab.dataset.panel;
    }
  };

  for (const tab of tabs) {
    tab.addEventListener("click", () => activate(tab));
    tab.addEventListener("keydown", (e) => {
      const idx = tabs.indexOf(tab);
      if (e.key === "ArrowRight") {
        const next = tabs[(idx + 1) % tabs.length];
        next.focus();
        activate(next);
      } else if (e.key === "ArrowLeft") {
        const prev = tabs[(idx - 1 + tabs.length) % tabs.length];
        prev.focus();
        activate(prev);
      }
    });
  }
}

function installDialogFallbacks() {
  if (!("closedBy" in HTMLDialogElement.prototype)) {
    const isOutside = (e, d) => {
      const r = d.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    for (const d of document.querySelectorAll('dialog[closedby="any"]')) {
      let downOut = false;
      d.addEventListener("pointerdown", (e) => { downOut = isOutside(e, d); });
      d.addEventListener("pointerup", (e) => { if (downOut && isOutside(e, d)) d.close(); });
    }
  }
  for (const d of [el.cityDialog, el.provDialog]) {
    d.addEventListener("close", () => { d.returnValue = ""; });
  }
}

async function unlockWithToken(token) {
  adminState.token = token.trim();
  await refreshAll();
  try {
    sessionStorage.setItem(TOKEN_STORAGE_KEY, adminState.token);
  } catch {}
  el.authGate.hidden = true;
  el.console.hidden = false;
}

function lockSession() {
  adminState.token = "";
  try {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {}
  el.console.hidden = true;
  el.authGate.hidden = false;
  el.authTokenInput.value = "";
}

async function init() {
  initTabs();
  installDialogFallbacks();

  el.authForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    el.authError.hidden = true;
    try {
      await unlockWithToken(el.authTokenInput.value);
      showToast("Admin console unlocked.");
    } catch (err) {
      el.authError.textContent = err.message;
      el.authError.hidden = false;
    }
  });

  el.refreshBtn.addEventListener("click", async () => {
    try {
      await refreshAll();
      showToast("Dashboard refreshed.");
    } catch (err) {
      showToast(err.message);
    }
  });

  el.logoutBtn.addEventListener("click", lockSession);
  el.addCityBtn.addEventListener("click", openCreateCityDialog);
  el.cancelCityBtn.addEventListener("click", () => el.cityDialog.close("cancel"));
  el.cancelProvBtn.addEventListener("click", () => el.provDialog.close("cancel"));

  el.regionImportBtns.addEventListener("click", async (e) => {
    const btn = e.target.closest("button[data-region]");
    if (!btn) return;
    const region = btn.dataset.region;
    btn.disabled = true;
    try {
      const res = await adminFetch("/v1/admin/open-data/import", {
        method: "POST",
        body: JSON.stringify({ region }),
      });
      showToast(`Imported ${res.imported_count} cities from ${region}!`);
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    } finally {
      btn.disabled = false;
    }
  });

  el.jsonImportForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const raw = el.jsonImportTextarea.value.trim();
    if (!raw) return;
    try {
      const parsed = JSON.parse(raw);
      const records = Array.isArray(parsed) ? parsed : [parsed];
      const res = await adminFetch("/v1/admin/open-data/import-json", {
        method: "POST",
        body: JSON.stringify({ records }),
      });
      el.jsonImportTextarea.value = "";
      showToast(`Imported ${res.imported_count} custom city pack(s)!`);
      await refreshAll();
    } catch (err) {
      showToast(`Import failed: ${err.message}`);
    }
  });

  el.cityForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const mode = document.getElementById("city-mode").value;
    const slug = document.getElementById("city-slug").value.trim().toLowerCase();
    const cityName = document.getElementById("city-name").value.trim();
    const country = document.getElementById("city-country").value.trim().toUpperCase();
    const currency = document.getElementById("city-currency").value.trim().toUpperCase();
    const tz = document.getElementById("city-tz").value.trim();
    const unit = document.getElementById("city-unit").value;
    const lat = Number(document.getElementById("city-lat").value);
    const lon = Number(document.getElementById("city-lon").value);
    const flagDrop = document.getElementById("city-flag").value;
    const t1 = document.getElementById("city-t1").value;
    const t2 = document.getElementById("city-t2").value;
    const wait = document.getElementById("city-wait").value;

    const basePack = adminState.editingPack || {
      schema_version: "1.0",
      city_zone_radius_km: 14.0,
      metro_radius_km: 45.0,
      airports: [],
      traveler_tips: [],
      providers: [
        {
          provider_id: "uber",
          provider_name: "Uber",
          product_name: "UberX",
          vehicle_category: "economy",
          base_fare: flagDrop,
          per_km: t1,
          per_min: "0.35",
          min_fare: flagDrop,
          booking_fee: "0.00",
          airport_surcharge: "0.00",
          typical_eta_min: 5,
          features: ["cashless", "fixed_price"],
          booking_mode: "deep_link",
          source_type: "algorithmic_estimate",
          confidence_score: 0.72,
        },
      ],
    };

    const payload = {
      ...basePack,
      country_code: country,
      city_slug: slug,
      city_name: cityName,
      timezone: tz,
      currency,
      distance_unit: unit,
      center_lat: lat,
      center_lon: lon,
      regulated_taxi: {
        ...(basePack.regulated_taxi || {
          authority_name: `${cityName} Municipal Authority`,
          included_distance_km: 0.0,
          night_start_hour: 22,
          night_end_hour: 6,
          sunday_uses_night_tariff: true,
          holiday_uses_night_tariff: true,
          unified_city_zone: true,
          source_citation: "Configured via Administrator Control Plane",
          last_verified: null,
        }),
        flag_drop: flagDrop,
        t1_per_km: t1,
        t2_per_km: t2,
        waiting_per_hour: wait,
      },
    };

    try {
      if (mode === "create") {
        await adminFetch("/v1/admin/markets", { method: "POST", body: JSON.stringify(payload) });
        showToast(`Created city market '${cityName}'.`);
      } else {
        await adminFetch(`/v1/admin/markets/${encodeURIComponent(slug)}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        showToast(`Updated '${cityName}'.`);
      }
      el.cityDialog.close("saved");
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  el.provForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const citySlug = document.getElementById("prov-city-slug").value;
    const card = {
      provider_id: document.getElementById("prov-id").value.trim().toLowerCase(),
      provider_name: document.getElementById("prov-name").value.trim(),
      product_name: document.getElementById("prov-product").value.trim(),
      vehicle_category: document.getElementById("prov-category").value,
      base_fare: document.getElementById("prov-base").value,
      per_km: document.getElementById("prov-km").value,
      per_min: document.getElementById("prov-min").value,
      min_fare: document.getElementById("prov-minfare").value,
      typical_eta_min: 5,
      features: ["cashless", "fixed_price"],
      booking_mode: "deep_link",
      source_type: "algorithmic_estimate",
      confidence_score: 0.75,
    };
    try {
      await adminFetch(`/v1/admin/markets/${encodeURIComponent(citySlug)}/providers`, {
        method: "POST",
        body: JSON.stringify(card),
      });
      el.provDialog.close("saved");
      showToast(`Added ${card.product_name} to ${citySlug}.`);
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  el.settingsForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      offline_mode: el.settingsForm.elements.offline_mode.checked,
      default_display_currency: el.settingsForm.elements.default_display_currency.value,
      rate_limit_per_minute: Number(el.settingsForm.elements.rate_limit_per_minute.value),
      surge_warning_multiplier: el.settingsForm.elements.surge_warning_multiplier.value,
      maintenance_banner: el.settingsForm.elements.maintenance_banner.value.trim(),
    };
    try {
      await adminFetch("/v1/admin/settings", { method: "PUT", body: JSON.stringify(payload) });
      showToast("Live platform settings updated.");
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  });

  // Auto-restore token within active tab session if present
  try {
    const existing = sessionStorage.getItem(TOKEN_STORAGE_KEY);
    if (existing && existing.length >= 32) {
      await unlockWithToken(existing);
    }
  } catch {
    lockSession();
  }
}

init();
