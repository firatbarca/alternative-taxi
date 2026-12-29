/**
 * Alternative Taxi Global — Map-First Consumer UX
 * Powered by self-hosted Leaflet 1.9.4 + zero-innerHTML DOM rendering.
 */

const CITY_PRESETS = {
  warsaw: [
    {
      label: "Central → Chopin (WAW)",
      origin: "Warsaw Central Station (Warszawa Centralna)",
      origin_coords: { lat: 52.2288, lon: 21.0033 },
      destination: "Warsaw Chopin Airport (WAW)",
      destination_coords: { lat: 52.1657, lon: 20.9671 },
    },
    {
      label: "Central → Modlin (WMI)",
      origin: "Warsaw Central Station (Warszawa Centralna)",
      origin_coords: { lat: 52.2288, lon: 21.0033 },
      destination: "Warsaw Modlin Airport (WMI)",
      destination_coords: { lat: 52.4511, lon: 20.6518 },
    },
  ],
  krakow: [
    {
      label: "Rynek → Balice (KRK)",
      origin: "Kraków Main Square (Rynek Główny)",
      origin_coords: { lat: 50.0619, lon: 19.9368 },
      destination: "Kraków Airport (KRK), Balice",
      destination_coords: { lat: 50.0777, lon: 19.7848 },
    },
  ],
  wroclaw: [
    {
      label: "Rynek → Airport (WRO)",
      origin: "Wrocław Market Square (Rynek)",
      origin_coords: { lat: 51.1097, lon: 17.0319 },
      destination: "Copernicus Airport Wrocław (WRO)",
      destination_coords: { lat: 51.1027, lon: 16.8858 },
    },
  ],
  gdansk: [
    {
      label: "Długi Targ → Airport (GDN)",
      origin: "Gdańsk Main Town (Długi Targ)",
      origin_coords: { lat: 54.3485, lon: 18.6532 },
      destination: "Gdańsk Lech Wałęsa Airport (GDN)",
      destination_coords: { lat: 54.3776, lon: 18.4662 },
    },
  ],
  poznan: [
    {
      label: "Główny → Ławica (POZ)",
      origin: "Poznań Główny",
      origin_coords: { lat: 52.4021, lon: 16.912 },
      destination: "Poznań–Ławica Airport (POZ)",
      destination_coords: { lat: 52.421, lon: 16.8263 },
    },
  ],
  london: [
    {
      label: "Trafalgar → Heathrow (LHR)",
      origin: "Trafalgar Square, London",
      origin_coords: { lat: 51.508, lon: -0.1281 },
      destination: "London Heathrow Airport (LHR)",
      destination_coords: { lat: 51.47, lon: -0.4543 },
    },
  ],
  berlin: [
    {
      label: "Alexanderplatz → BER",
      origin: "Alexanderplatz, Berlin",
      origin_coords: { lat: 52.5219, lon: 13.4132 },
      destination: "Berlin Brandenburg Airport (BER)",
      destination_coords: { lat: 52.3667, lon: 13.5033 },
    },
  ],
  paris: [
    {
      label: "Eiffel Tower → CDG",
      origin: "Eiffel Tower, Paris",
      origin_coords: { lat: 48.8584, lon: 2.2945 },
      destination: "Paris Charles de Gaulle Airport (CDG)",
      destination_coords: { lat: 49.0097, lon: 2.5479 },
    },
  ],
  rome: [
    {
      label: "Termini → Fiumicino (FCO)",
      origin: "Roma Termini Station, Rome",
      origin_coords: { lat: 41.9009, lon: 12.502 },
      destination: "Rome Fiumicino Airport (FCO)",
      destination_coords: { lat: 41.8003, lon: 12.2389 },
    },
  ],
  "new-york": [
    {
      label: "Times Sq → JFK Airport",
      origin: "Times Square, Manhattan, New York",
      origin_coords: { lat: 40.758, lon: -73.9855 },
      destination: "JFK International Airport, New York",
      destination_coords: { lat: 40.6413, lon: -73.7781 },
    },
  ],
  dubai: [
    {
      label: "Burj Khalifa → DXB",
      origin: "Burj Khalifa, Downtown Dubai",
      origin_coords: { lat: 25.1972, lon: 55.2744 },
      destination: "Dubai International Airport (DXB)",
      destination_coords: { lat: 25.2532, lon: 55.3657 },
    },
  ],
  tokyo: [
    {
      label: "Shibuya → Haneda (HND)",
      origin: "Shibuya Crossing (渋谷駅), Tokyo",
      origin_coords: { lat: 35.6595, lon: 139.7004 },
      destination: "Tokyo Haneda Airport (HND)",
      destination_coords: { lat: 35.5494, lon: 139.7798 },
    },
  ],
  istanbul: [
    {
      label: "Sultanahmet → IST Airport",
      origin: "Sultanahmet Square, Istanbul",
      origin_coords: { lat: 41.0054, lon: 28.9768 },
      destination: "Istanbul Airport (IST)",
      destination_coords: { lat: 41.2753, lon: 28.7519 },
    },
  ],
};

const PROVIDER_COLORS = {
  uber: "#111827",
  bolt: "#16a34a",
  freenow: "#dc2626",
  itaxi: "#d97706",
  ecocar: "#0d9488",
  taxi_polska: "#2563eb",
  optitaxi: "#4f46e5",
  mojataxi: "#7c3aed",
  cab4you: "#0284c7",
  zamiast_taksometru: "#059669",
  vooom: "#0891b2",
  lyft: "#db2777",
  curb: "#ca8a04",
  careem: "#15803d",
  yango: "#ea580c",
  g7: "#1e3a8a",
  addison_lee: "#334155",
  ittaxi: "#0f766e",
  go_japan: "#1d4ed8",
  bitaksi: "#b45309",
  mozio: "#6d28d9",
};

const FAIR_STATUS_META = {
  below_cap: { label: "Below Cap", cls: "badge-good" },
  within_cap: { label: "Fair Price", cls: "badge-good" },
  above_cap: { label: "Above Cap", cls: "badge-warn" },
  surge_warning: { label: "Surge", cls: "badge-danger" },
  reference_cap: { label: "Est. Max", cls: "badge-info" },
  unknown: { label: "Estimate", cls: "badge-neutral" },
};

const state = {
  markets: [],
  activeMarketPack: null,
  originCoords: null,
  destCoords: null,
  activeFilters: new Set(),
  preferredProviders: [],
  lastResponse: null,
  pinMode: null, // null | "pickup" | "dropoff"
  showZones: true,
  map: null,
  tileLayer: null,
  routeLayer: null,
  zoneLayer: null,
};

const el = {
  maintenanceBanner: document.getElementById("maintenance-banner"),
  marketStatusSub: document.getElementById("market-status-sub"),
  citySelect: document.getElementById("city-select"),
  presetStrip: document.getElementById("preset-strip"),
  routeForm: document.getElementById("route-form"),
  originInput: document.getElementById("origin-input"),
  destInput: document.getElementById("destination-input"),
  originSuggestions: document.getElementById("origin-suggestions"),
  destSuggestions: document.getElementById("destination-suggestions"),
  gpsBtn: document.getElementById("gps-btn"),
  swapBtn: document.getElementById("swap-btn"),
  optionsSummary: document.getElementById("options-summary"),
  timeScenario: document.getElementById("time-scenario"),
  currencySelect: document.getElementById("currency-select"),
  passengersInput: document.getElementById("passengers-input"),
  formError: document.getElementById("form-error"),
  compareBtn: document.getElementById("compare-btn"),
  routeTelemetry: document.getElementById("route-telemetry"),
  shieldBanner: document.getElementById("shield-banner"),
  shieldTariffSub: document.getElementById("shield-tariff-sub"),
  shieldCapPill: document.getElementById("shield-cap-pill"),
  shieldAdvisory: document.getElementById("shield-advisory"),
  shieldMeta: document.getElementById("shield-meta"),
  transitStrip: document.getElementById("transit-strip"),
  filterChips: document.getElementById("filter-chips"),
  sortSelect: document.getElementById("sort-select"),
  resultsCount: document.getElementById("results-count"),
  offersList: document.getElementById("offers-list"),
  pinPickupBtn: document.getElementById("pin-pickup-btn"),
  pinDropoffBtn: document.getElementById("pin-dropoff-btn"),
  toggleZonesBtn: document.getElementById("toggle-zones-btn"),
  recenterBtn: document.getElementById("recenter-btn"),
  openPrefsBtn: document.getElementById("open-prefs-btn"),
  prefsDialog: document.getElementById("preferences-dialog"),
  prefsForm: document.getElementById("preferences-form"),
  cancelPrefsBtn: document.getElementById("cancel-prefs-btn"),
  erasePrefsBtn: document.getElementById("erase-prefs-btn"),
  themeSystemLabel: document.getElementById("theme-system-label"),
  calDialog: document.getElementById("calibration-dialog"),
  calForm: document.getElementById("calibration-form"),
  cancelCalBtn: document.getElementById("cancel-cal-btn"),
  toast: document.getElementById("toast"),
};

function clearElement(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}

let toastTimer = null;
function showToast(message) {
  el.toast.textContent = message;
  el.toast.hidden = false;
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.toast.hidden = true;
  }, 3000);
}

function isDarkTheme() {
  const meta = document.querySelector('meta[name="color-scheme"]')?.content;
  if (meta === "dark") return true;
  if (meta === "light") return false;
  return window.matchMedia("(prefers-color-scheme: dark)").matches;
}

// ---------- Interactive Leaflet Map ----------
function initMap() {
  if (typeof window.L === "undefined") return;
  const L = window.L;
  state.map = L.map("map", {
    zoomControl: false,
    attributionControl: true,
  }).setView([52.2297, 21.0122], 12);

  L.control.zoom({ position: "bottomright" }).addTo(state.map);
  state.zoneLayer = L.layerGroup().addTo(state.map);
  state.routeLayer = L.layerGroup().addTo(state.map);
  refreshMapTiles();

  state.map.on("click", async (e) => {
    if (!state.pinMode) return;
    const coords = {
      lat: Number(e.latlng.lat.toFixed(6)),
      lon: Number(e.latlng.lng.toFixed(6)),
    };
    const label = `Pinned (${coords.lat.toFixed(4)}, ${coords.lon.toFixed(4)})`;
    if (state.pinMode === "pickup") {
      state.originCoords = coords;
      el.originInput.value = label;
      showToast("Pickup pinned on map.");
    } else {
      state.destCoords = coords;
      el.destInput.value = label;
      showToast("Dropoff pinned on map.");
    }
    setPinMode(null);
    if (state.originCoords && state.destCoords) {
      await runComparison();
    } else {
      drawMapOverlays(state.activeMarketPack, null);
    }
  });
}

function refreshMapTiles() {
  if (!state.map || typeof window.L === "undefined") return;
  const L = window.L;
  if (!state.tileLayer) {
    state.tileLayer = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "© OpenStreetMap contributors",
    }).addTo(state.map);
  }
  const mapEl = document.getElementById("map");
  if (mapEl) mapEl.classList.toggle("map-dark-tiles", isDarkTheme());
}

// Decode OSRM Google-encoded polyline into [[lat, lon], ...]
function decodePolyline(encoded) {
  const points = [];
  let index = 0;
  let lat = 0;
  let lng = 0;
  while (index < encoded.length) {
    let b = 0;
    let shift = 0;
    let result = 0;
    do {
      b = encoded.charCodeAt(index++) - 63;
      result |= (b & 0x1f) << shift;
      shift += 5;
    } while (b >= 0x20);
    lat += result & 1 ? ~(result >> 1) : result >> 1;

    shift = 0;
    result = 0;
    do {
      b = encoded.charCodeAt(index++) - 63;
      result |= (b & 0x1f) << shift;
      shift += 5;
    } while (b >= 0x20);
    lng += result & 1 ? ~(result >> 1) : result >> 1;

    points.push([lat / 1e5, lng / 1e5]);
  }
  return points;
}

function drawMapOverlays(pack, route, fitToRoute = true) {
  if (!state.map || typeof window.L === "undefined") return;
  const L = window.L;
  state.zoneLayer.clearLayers();
  state.routeLayer.clearLayers();

  if (pack && state.showZones) {
    // Zone I Municipal Tariff Boundary
    L.circle([pack.center_lat, pack.center_lon], {
      radius: pack.city_zone_radius_km * 1000,
      color: "#2563eb",
      weight: 1.5,
      dashArray: "6 6",
      fillColor: "#2563eb",
      fillOpacity: 0.06,
      interactive: false,
    }).addTo(state.zoneLayer);

    // Airport Geofence Zones
    for (const ap of pack.airports || []) {
      const circle = L.circle([ap.center_lat, ap.center_lon], {
        radius: ap.radius_km * 1000,
        color: "#d97706",
        weight: 2,
        fillColor: "#f59e0b",
        fillOpacity: 0.16,
      }).addTo(state.zoneLayer);
      const flatText = ap.flat_rate_to_center
        ? ` · Flat rate ${ap.flat_rate_to_center} ${pack.currency}`
        : "";
      circle.bindTooltip(`${ap.code} — ${ap.name}${flatText}`, { direction: "top" });
    }
  }

  const origin = route?.origin_coords || state.originCoords;
  const dest = route?.destination_coords || state.destCoords;
  const boundsPts = [];

  if (origin && dest) {
    let latLngs;
    let dashed = true;
    if (route?.polyline) {
      latLngs = decodePolyline(route.polyline);
      dashed = false;
    } else {
      latLngs = [
        [origin.lat, origin.lon],
        [dest.lat, dest.lon],
      ];
    }

    L.polyline(latLngs, {
      color: isDarkTheme() ? "#2dd4bf" : "#0f766e",
      weight: 4.5,
      opacity: 0.9,
      dashArray: dashed ? "8 8" : null,
    }).addTo(state.routeLayer);
    boundsPts.push(...latLngs);
  }

  if (origin) {
    L.circleMarker([origin.lat, origin.lon], {
      radius: 8,
      color: "#ffffff",
      weight: 3,
      fillColor: "#10b981",
      fillOpacity: 1,
    })
      .bindTooltip("Pickup", { direction: "top" })
      .addTo(state.routeLayer);
    boundsPts.push([origin.lat, origin.lon]);
  }

  if (dest) {
    L.circleMarker([dest.lat, dest.lon], {
      radius: 8,
      color: "#ffffff",
      weight: 3,
      fillColor: "#ef4444",
      fillOpacity: 1,
    })
      .bindTooltip("Dropoff", { direction: "top" })
      .addTo(state.routeLayer);
    boundsPts.push([dest.lat, dest.lon]);
  }

  if (fitToRoute && boundsPts.length >= 2) {
    state.map.fitBounds(boundsPts, { padding: [70, 70], maxZoom: 14 });
  } else if (fitToRoute && pack) {
    state.map.setView([pack.center_lat, pack.center_lon], 11);
  }
}

function setPinMode(mode) {
  state.pinMode = state.pinMode === mode ? null : mode;
  el.pinPickupBtn.setAttribute("aria-pressed", String(state.pinMode === "pickup"));
  el.pinDropoffBtn.setAttribute("aria-pressed", String(state.pinMode === "dropoff"));
  const host = document.getElementById("map");
  host.style.cursor = state.pinMode ? "crosshair" : "";
  if (state.pinMode) {
    showToast(`Tap anywhere on the map to set ${state.pinMode}.`);
  }
}

// ---------- Modern Web Guidance: Dialog Fallbacks & 3-State Theme ----------
function installDialogFallbacks() {
  if (!("closedBy" in HTMLDialogElement.prototype)) {
    const isOutside = (event, dialog) => {
      const r = dialog.getBoundingClientRect();
      return (
        event.clientX < r.left ||
        event.clientX > r.right ||
        event.clientY < r.top ||
        event.clientY > r.bottom
      );
    };
    for (const dialog of document.querySelectorAll('dialog[closedby="any"]')) {
      let pressedOutside = false;
      dialog.addEventListener("pointerdown", (e) => {
        pressedOutside = isOutside(e, dialog);
      });
      dialog.addEventListener("pointerup", (e) => {
        if (pressedOutside && isOutside(e, dialog)) dialog.close();
      });
    }
  }
  for (const dialog of [el.prefsDialog, el.calDialog]) {
    dialog.addEventListener("close", () => {
      dialog.returnValue = "";
    });
  }
}

function applyThemeMeta(mode) {
  const meta = document.querySelector('meta[name="color-scheme"]');
  if (meta) meta.content = mode === "light" || mode === "dark" ? mode : "light dark";
  refreshMapTiles();
  if (state.activeMarketPack) drawMapOverlays(state.activeMarketPack, state.lastResponse?.route, false);
}

function syncThemeControls() {
  const sys = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  el.themeSystemLabel.textContent = `System (${sys})`;
  let saved = null;
  try {
    saved = localStorage.getItem("color-scheme");
  } catch {
    saved = null;
  }
  const active = saved === "light" || saved === "dark" ? saved : "system";
  applyThemeMeta(active);
  const radio = el.prefsForm.querySelector(`input[name="theme_mode"][value="${active}"]`);
  if (radio) radio.checked = true;
}

function setThemePreference(mode) {
  try {
    if (mode === "light" || mode === "dark") localStorage.setItem("color-scheme", mode);
    else localStorage.removeItem("color-scheme");
  } catch {}
  applyThemeMeta(mode);
}

// ---------- Helpers ----------
async function apiFetch(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || data.error || `Request failed (${response.status})`);
  }
  return data;
}

function updateOptionsSummary() {
  const timeText = el.timeScenario.selectedOptions[0]?.textContent?.split("(")[0].trim() || "Now";
  const curr = el.currencySelect.value || "Local currency";
  const pax = Number(el.passengersInput.value) || 1;
  el.optionsSummary.textContent = `${timeText} · ${curr} · ${pax} passenger${pax === 1 ? "" : "s"}`;
}

function buildDepartureIso() {
  const mode = el.timeScenario.value;
  if (mode === "weekday_day") return "2026-06-16T11:00:00Z";
  if (mode === "late_night") return "2026-06-16T22:30:00Z";
  if (mode === "holiday") return "2026-11-11T12:00:00Z";
  return null;
}

const BASE32 = "0123456789bcdefghjkmnpqrstuvwxyz";
function encodeCoarseGeohash(lat, lon, precision = 5) {
  let latMin = -90, latMax = 90, lonMin = -180, lonMax = 180;
  let hash = "", bit = 0, ch = 0, isLon = true;
  while (hash.length < precision) {
    if (isLon) {
      const mid = (lonMin + lonMax) / 2;
      if (lon >= mid) { ch = (ch << 1) | 1; lonMin = mid; } else { ch = ch << 1; lonMax = mid; }
    } else {
      const mid = (latMin + latMax) / 2;
      if (lat >= mid) { ch = (ch << 1) | 1; latMin = mid; } else { ch = ch << 1; latMax = mid; }
    }
    isLon = !isLon;
    if (++bit === 5) { hash += BASE32[ch]; bit = 0; ch = 0; }
  }
  return hash;
}

function formatHeadlinePrice(offer) {
  const minNum = Number(offer.price_min);
  const maxNum =
    offer.price_max !== null && offer.price_max !== undefined ? Number(offer.price_max) : minNum;
  const currency = offer.currency;

  if (offer.source_type === "live_bookable" || offer.source_type === "live_quote") {
    const digits = currency === "JPY" ? 0 : 2;
    return `${minNum.toFixed(digits)} ${currency}`;
  }
  if (offer.source_type === "regulated_cap") {
    return `≤ ${Math.round(maxNum)} ${currency}`;
  }
  const mid = Math.round((minNum + maxNum) / 2);
  return `~${mid} ${currency}`;
}

function formatHeadlineFx(offer) {
  const minNum = Number(offer.display_price_min);
  const maxNum =
    offer.display_price_max !== null && offer.display_price_max !== undefined
      ? Number(offer.display_price_max)
      : minNum;
  const currency = offer.display_currency;
  if (offer.source_type === "live_bookable" || offer.source_type === "live_quote") {
    const digits = currency === "JPY" ? 0 : 2;
    return `≈ ${minNum.toFixed(digits)} ${currency}`;
  }
  if (offer.source_type === "regulated_cap") {
    return `≤ ${Math.round(maxNum)} ${currency}`;
  }
  const mid = Math.round((minNum + maxNum) / 2);
  return `≈ ${mid} ${currency}`;
}

function formatExactRange(minVal, maxVal, currency) {
  const minNum = Number(minVal);
  const maxNum = maxVal !== null && maxVal !== undefined ? Number(maxVal) : minNum;
  if (Math.abs(maxNum - minNum) < 0.5) {
    return `${Math.round(minNum)} ${currency}`;
  }
  return `${Math.round(minNum)}–${Math.round(maxNum)} ${currency}`;
}

// ---------- Render Results (Zero innerHTML) ----------
function renderShield(response) {
  const shield = response.fair_fare_shield;
  if (!shield) {
    el.shieldBanner.hidden = true;
    return;
  }
  el.shieldBanner.hidden = false;
  el.shieldTariffSub.textContent = shield.tariff_label;
  el.shieldCapPill.textContent =
    shield.regulated_max_fare !== null
      ? `Max ${Math.round(Number(shield.regulated_max_fare))} ${shield.currency}`
      : shield.tariff_label;
  el.shieldAdvisory.textContent = shield.advisory;

  clearElement(el.shieldMeta);
  const tags = [];
  if (response.route.airport_code) tags.push(`✈ ${response.route.airport_code} Zone`);
  if (response.route.crosses_zone_boundary) tags.push("Zone II Boundary");
  if (response.route.market?.is_holiday) tags.push("Public Holiday");
  if (shield.airport_flat_rate !== null) {
    tags.push(`Flat Rate: ${shield.airport_flat_rate} ${shield.currency}`);
  }
  for (const t of tags) {
    const span = document.createElement("span");
    span.className = "badge badge-neutral";
    span.textContent = t;
    el.shieldMeta.appendChild(span);
  }
}

const TRANSIT_MODE_ICONS = {
  rail: "🚆",
  metro: "🚇",
  bus: "🚌",
  tram: "🚊",
  ferry: "⛴",
};

function renderTransitBenchmarks(response) {
  const items = response.transit_benchmarks || [];
  clearElement(el.transitStrip);
  if (!items.length) {
    el.transitStrip.hidden = true;
    return;
  }
  el.transitStrip.hidden = false;

  for (const tb of items) {
    const card = document.createElement("article");
    card.className = "transit-card";
    card.title = tb.notes || "";

    const left = document.createElement("div");
    left.className = "transit-left";

    const icon = document.createElement("div");
    icon.className = "transit-icon";
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = TRANSIT_MODE_ICONS[tb.mode] || "🚆";

    const info = document.createElement("div");
    info.className = "transit-info";
    const name = document.createElement("span");
    name.className = "transit-name";
    name.textContent = tb.line_name;
    const meta = document.createElement("span");
    meta.className = "transit-meta";
    const freq = tb.frequency_min ? ` · every ${tb.frequency_min}m` : "";
    meta.textContent = `Public Transit · ~${tb.duration_min} min${freq}`;
    info.append(name, meta);
    left.append(icon, info);

    const right = document.createElement("div");
    right.className = "transit-right";
    const price = document.createElement("span");
    price.className = "transit-price";
    const digits = tb.currency === "JPY" || tb.currency === "KRW" ? 0 : 2;
    price.textContent = `${Number(tb.price).toFixed(digits)} ${tb.currency}`;
    right.appendChild(price);

    if (
      tb.display_currency &&
      tb.display_currency !== tb.currency &&
      tb.display_price !== null
    ) {
      const fx = document.createElement("div");
      fx.className = "offer-price-fx";
      fx.textContent = `≈ ${Number(tb.display_price).toFixed(2)} ${tb.display_currency}`;
      right.appendChild(fx);
    }

    if (tb.savings_vs_cheapest_ride !== null && Number(tb.savings_vs_cheapest_ride) > 1) {
      const save = document.createElement("span");
      save.className = "transit-savings";
      save.textContent = `Save ~${Math.round(Number(tb.savings_vs_cheapest_ride))} ${tb.currency}`;
      right.appendChild(save);
    }

    card.append(left, right);
    el.transitStrip.appendChild(card);
  }
}

function renderOffers(response) {
  state.lastResponse = response;
  const { route, offers } = response;

  const distDisplay =
    route.market?.distance_unit === "mi"
      ? `${(route.distance_km * 0.621371).toFixed(1)} mi`
      : `${route.distance_km.toFixed(1)} km`;
  const airportSuffix = route.airport_code ? ` · ✈ ${route.airport_code}` : "";
  el.routeTelemetry.textContent = `${distDisplay} · ~${Math.round(route.duration_min)} min${airportSuffix}`;

  renderShield(response);
  renderTransitBenchmarks(response);
  drawMapOverlays(state.activeMarketPack, route, true);

  clearElement(el.offersList);
  el.resultsCount.textContent = `${offers.length} ride${offers.length === 1 ? "" : "s"} in ${
    route.market?.city_name || "this area"
  }`;

  if (!offers.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "No rides match the selected filters. Try removing a filter chip.";
    el.offersList.appendChild(empty);
    return;
  }

  offers.forEach((offer, idx) => {
    const isRef = offer.source_type === "regulated_cap";
    const isBest = idx === 0 && !isRef;

    const card = document.createElement("article");
    card.className = `offer-card${isBest ? " is-best" : ""}${isRef ? " is-reference" : ""}`;

    // Primary scannable row
    const row = document.createElement("div");
    row.className = "offer-row";

    const left = document.createElement("div");
    left.className = "offer-left";

    const avatar = document.createElement("div");
    avatar.className = "provider-avatar";
    avatar.style.backgroundColor = PROVIDER_COLORS[offer.provider_id] || "#334155";
    avatar.textContent = offer.provider_name.slice(0, 2).toUpperCase();

    const meta = document.createElement("div");
    meta.className = "offer-meta";
    const title = document.createElement("h3");
    title.className = "offer-product";
    title.textContent = offer.product_name;
    const sub = document.createElement("div");
    sub.className = "offer-sub";
    const etaStr = offer.eta_min !== null ? ` · ${offer.eta_min} min` : "";
    sub.textContent = `${offer.provider_name}${etaStr}`;
    meta.append(title, sub);
    left.append(avatar, meta);

    const priceCol = document.createElement("div");
    priceCol.className = "offer-price-col";
    const mainPrice = document.createElement("div");
    mainPrice.className = "offer-price-main";
    mainPrice.textContent = formatHeadlinePrice(offer);
    priceCol.appendChild(mainPrice);

    if (
      offer.display_currency &&
      offer.display_currency !== offer.currency &&
      offer.display_price_min !== null
    ) {
      const fx = document.createElement("div");
      fx.className = "offer-price-fx";
      fx.textContent = formatHeadlineFx(offer);
      priceCol.appendChild(fx);
    }

    row.append(left, priceCol);
    card.appendChild(row);

    // Concise pills + primary CTA row
    const pillsRow = document.createElement("div");
    pillsRow.className = "offer-pills";

    const pillGroup = document.createElement("div");
    pillGroup.className = "pill-group";

    if (isBest) {
      const bestTag = document.createElement("span");
      bestTag.className = "badge badge-brand";
      bestTag.textContent = el.sortSelect.value === "eta" ? "Fastest" : "Best Price";
      pillGroup.appendChild(bestTag);
    }

    const fairMeta = FAIR_STATUS_META[offer.fair_fare_status] || FAIR_STATUS_META.unknown;
    const fairBadge = document.createElement("span");
    fairBadge.className = `badge ${fairMeta.cls}`;
    fairBadge.textContent = fairMeta.label;
    pillGroup.appendChild(fairBadge);

    for (const feat of (offer.features || []).slice(0, 2)) {
      const tag = document.createElement("span");
      tag.className = "badge badge-neutral";
      tag.textContent = feat.replaceAll("_", " ");
      pillGroup.appendChild(tag);
    }

    const actions = document.createElement("div");
    actions.className = "offer-actions";

    if (offer.deep_link && offer.deep_link.startsWith("https://")) {
      const link = document.createElement("a");
      link.className = "btn btn-primary btn-xs";
      link.href = offer.deep_link;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = "Book ↗";
      actions.appendChild(link);
    }

    pillsRow.append(pillGroup, actions);
    card.appendChild(pillsRow);

    // Expandable breakdown & secondary actions
    if (offer.breakdown) {
      const details = document.createElement("details");
      details.className = "breakdown-details";
      const summary = document.createElement("summary");
      summary.textContent = "Fare breakdown & options";
      details.appendChild(summary);

      const grid = document.createElement("div");
      grid.className = "breakdown-grid";
      const rows = [
        ["Est. Range", formatExactRange(offer.price_min, offer.price_max, offer.currency)],
        ["Base", `${offer.breakdown.flag_drop} ${offer.currency}`],
        ["Distance", `${offer.breakdown.distance_fee} ${offer.currency}`],
        ["Time", `${offer.breakdown.time_fee} ${offer.currency}`],
        [
          "Surge",
          `${offer.breakdown.surge_multiplier_low}–${offer.breakdown.surge_multiplier_high}x`,
        ],
      ];
      for (const [k, v] of rows) {
        const item = document.createElement("div");
        item.className = "breakdown-item";
        const kl = document.createElement("span");
        kl.className = "breakdown-label";
        kl.textContent = k;
        const vl = document.createElement("span");
        vl.className = "breakdown-val";
        vl.textContent = v;
        item.append(kl, vl);
        grid.appendChild(item);
      }
      details.appendChild(grid);

      const footerActions = document.createElement("div");
      footerActions.className = "breakdown-footer-actions";

      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "btn btn-ghost btn-xs";
      copyBtn.textContent = "Copy Destination";
      copyBtn.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(route.destination);
          showToast("Destination copied.");
        } catch {
          showToast("Clipboard unavailable.");
        }
      });
      footerActions.appendChild(copyBtn);

      if (!isRef) {
        const calBtn = document.createElement("button");
        calBtn.type = "button";
        calBtn.className = "btn btn-ghost btn-xs";
        calBtn.textContent = "Report Paid Fare";
        calBtn.addEventListener("click", () => openCalibrationDialog(offer));
        footerActions.appendChild(calBtn);
      }

      details.appendChild(footerActions);
      card.appendChild(details);
    }

    el.offersList.appendChild(card);
  });
}

// ---------- City Selection & Comparison ----------
async function selectCity(citySlug, runPreset = true) {
  try {
    state.activeMarketPack = await apiFetch(`/v1/markets/${encodeURIComponent(citySlug)}`);
  } catch {
    state.activeMarketPack = null;
  }

  clearElement(el.presetStrip);
  const presets = CITY_PRESETS[citySlug] || [];
  for (const preset of presets) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "preset-btn";
    btn.textContent = preset.label;
    btn.addEventListener("click", () => applyPreset(preset));
    el.presetStrip.appendChild(btn);
  }

  if (runPreset && presets.length > 0) {
    await applyPreset(presets[0]);
  } else if (state.activeMarketPack) {
    // Auto-build Center -> Airport preset for any Admin/Open-Data imported city!
    const ap = state.activeMarketPack.airports?.[0];
    state.originCoords = {
      lat: state.activeMarketPack.center_lat,
      lon: state.activeMarketPack.center_lon,
    };
    el.originInput.value = `${state.activeMarketPack.city_name} Center`;
    if (ap) {
      state.destCoords = { lat: ap.center_lat, lon: ap.center_lon };
      el.destInput.value = `${ap.name} (${ap.code})`;
    } else {
      state.destCoords = {
        lat: Number((state.activeMarketPack.center_lat + 0.045).toFixed(6)),
        lon: Number((state.activeMarketPack.center_lon + 0.045).toFixed(6)),
      };
      el.destInput.value = `${state.activeMarketPack.city_name} North`;
    }
    await runComparison();
  }
}

async function applyPreset(preset) {
  el.originInput.value = preset.origin;
  el.destInput.value = preset.destination;
  state.originCoords = preset.origin_coords;
  state.destCoords = preset.destination_coords;
  await runComparison();
}

async function runComparison() {
  el.formError.hidden = true;
  const origin = el.originInput.value.trim();
  const destination = el.destInput.value.trim();
  if (origin.length < 2 || destination.length < 2) {
    el.formError.textContent = "Enter both a pickup and destination (or pin on the map).";
    el.formError.hidden = false;
    return;
  }

  el.compareBtn.disabled = true;
  el.compareBtn.textContent = "Comparing…";

  try {
    const body = {
      route: {
        origin,
        destination,
        origin_coords: state.originCoords,
        destination_coords: state.destCoords,
        departure_time: buildDepartureIso(),
        passengers: Number(el.passengersInput.value) || 1,
      },
      sort_by: el.sortSelect.value,
      filters: Array.from(state.activeFilters),
      preferred_providers: state.preferredProviders,
      display_currency: el.currencySelect.value || null,
    };

    const response = await apiFetch("/v1/offers", {
      method: "POST",
      body: JSON.stringify(body),
    });

    const resolvedSlug = response.route.market?.city_slug;
    if (resolvedSlug && resolvedSlug !== el.citySelect.value) {
      el.citySelect.value = resolvedSlug;
      state.activeMarketPack = await apiFetch(
        `/v1/markets/${encodeURIComponent(resolvedSlug)}`
      ).catch(() => state.activeMarketPack);
    }
    renderOffers(response);
  } catch (err) {
    el.formError.textContent = err.message || "Could not compare rides.";
    el.formError.hidden = false;
  } finally {
    el.compareBtn.disabled = false;
    el.compareBtn.textContent = "Compare Rides";
  }
}

function bindAutocomplete(inputEl, listEl, coordKey) {
  let timer = null;
  inputEl.addEventListener("input", () => {
    state[coordKey] = null;
    const q = inputEl.value.trim();
    if (timer) clearTimeout(timer);
    if (q.length < 2) {
      listEl.hidden = true;
      return;
    }
    timer = setTimeout(async () => {
      try {
        const items = await apiFetch(`/v1/geocode?q=${encodeURIComponent(q)}&limit=5`);
        clearElement(listEl);
        if (!items.length) {
          listEl.hidden = true;
          return;
        }
        for (const item of items) {
          const li = document.createElement("li");
          li.role = "option";
          li.tabIndex = 0;
          li.textContent = item.label;
          const pick = () => {
            inputEl.value = item.label;
            state[coordKey] = item.coords;
            listEl.hidden = true;
          };
          li.addEventListener("click", pick);
          li.addEventListener("keydown", (e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              pick();
            }
          });
          listEl.appendChild(li);
        }
        listEl.hidden = false;
      } catch {
        listEl.hidden = true;
      }
    }, 220);
  });

  document.addEventListener("click", (e) => {
    if (!inputEl.contains(e.target) && !listEl.contains(e.target)) listEl.hidden = true;
  });
}

async function loadPreferences() {
  try {
    const prefs = await apiFetch("/v1/preferences");
    state.preferredProviders = prefs.preferred_providers || [];
    el.prefsForm.elements.display_currency.value = prefs.display_currency || "EUR";
    el.prefsForm.elements.home_address.value = prefs.home_address || "";
    el.prefsForm.elements.work_address.value = prefs.work_address || "";
    el.prefsForm.elements.preferred_providers.value = (prefs.preferred_providers || []).join(", ");
  } catch {}
}

function openCalibrationDialog(offer) {
  document.getElementById("cal-provider-id").value = offer.provider_id;
  document.getElementById("cal-provider-label").value = `${offer.provider_name} — ${offer.product_name}`;
  document.getElementById("cal-currency-label").textContent = offer.currency;
  document.getElementById("cal-amount").value = Number(offer.price_min).toFixed(2);
  el.calDialog.showModal();
}

async function init() {
  installDialogFallbacks();
  initMap();
  syncThemeControls();
  updateOptionsSummary();

  window.addEventListener("storage", (e) => {
    if (e.key === "color-scheme") syncThemeControls();
  });

  bindAutocomplete(el.originInput, el.originSuggestions, "originCoords");
  bindAutocomplete(el.destInput, el.destSuggestions, "destCoords");

  el.pinPickupBtn.addEventListener("click", () => setPinMode("pickup"));
  el.pinDropoffBtn.addEventListener("click", () => setPinMode("dropoff"));
  el.toggleZonesBtn.addEventListener("click", () => {
    state.showZones = !state.showZones;
    el.toggleZonesBtn.setAttribute("aria-pressed", String(state.showZones));
    drawMapOverlays(state.activeMarketPack, state.lastResponse?.route, false);
  });
  el.recenterBtn.addEventListener("click", () => {
    drawMapOverlays(state.activeMarketPack, state.lastResponse?.route, true);
  });

  el.filterChips.addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-feature]");
    if (!btn) return;
    const feat = btn.dataset.feature;
    const active = state.activeFilters.has(feat);
    if (active) state.activeFilters.delete(feat);
    else state.activeFilters.add(feat);
    btn.setAttribute("aria-pressed", String(!active));
    if (state.lastResponse) runComparison();
  });

  for (const ctrl of [el.sortSelect, el.timeScenario, el.currencySelect, el.passengersInput]) {
    ctrl.addEventListener("change", () => {
      updateOptionsSummary();
      if (state.lastResponse) runComparison();
    });
  }

  el.swapBtn.addEventListener("click", () => {
    [el.originInput.value, el.destInput.value] = [el.destInput.value, el.originInput.value];
    [state.originCoords, state.destCoords] = [state.destCoords, state.originCoords];
    if (state.lastResponse) runComparison();
  });

  el.gpsBtn.addEventListener("click", () => {
    if (!navigator.geolocation) {
      showToast("Geolocation is unavailable.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        state.originCoords = {
          lat: Number(pos.coords.latitude.toFixed(6)),
          lon: Number(pos.coords.longitude.toFixed(6)),
        };
        el.originInput.value = "My Current Location";
        showToast("Current GPS location set.");
      },
      () => showToast("Location permission denied.")
    );
  });

  el.routeForm.addEventListener("submit", (e) => {
    e.preventDefault();
    runComparison();
  });

  el.citySelect.addEventListener("change", () => selectCity(el.citySelect.value, true));

  // Settings modal
  el.openPrefsBtn.addEventListener("click", async () => {
    await loadPreferences();
    syncThemeControls();
    el.prefsDialog.showModal();
  });
  el.cancelPrefsBtn.addEventListener("click", () => el.prefsDialog.close("cancel"));
  el.prefsForm.addEventListener("change", (e) => {
    if (e.target.name === "theme_mode") setThemePreference(e.target.value);
  });

  el.prefsForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const rawProviders = el.prefsForm.elements.preferred_providers.value
      .split(",")
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);
    const payload = {
      preferred_providers: rawProviders,
      filters: Array.from(state.activeFilters),
      sort_by: el.sortSelect.value,
      display_currency: el.prefsForm.elements.display_currency.value,
      distance_unit: "km",
      home_address: el.prefsForm.elements.home_address.value.trim() || null,
      work_address: el.prefsForm.elements.work_address.value.trim() || null,
    };
    try {
      await apiFetch("/v1/preferences", { method: "PUT", body: JSON.stringify(payload) });
      state.preferredProviders = rawProviders;
      el.prefsDialog.close("saved");
      showToast("Settings saved securely.");
    } catch (err) {
      showToast(err.message);
    }
  });

  el.erasePrefsBtn.addEventListener("click", async () => {
    try {
      await apiFetch("/v1/preferences", { method: "DELETE" });
      state.preferredProviders = [];
      el.prefsForm.elements.home_address.value = "";
      el.prefsForm.elements.work_address.value = "";
      el.prefsForm.elements.preferred_providers.value = "";
      el.prefsDialog.close("erased");
      showToast("Saved data erased.");
    } catch (err) {
      showToast(err.message);
    }
  });

  // Calibration modal
  el.cancelCalBtn.addEventListener("click", () => el.calDialog.close("cancel"));
  el.calForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.lastResponse?.route) return;
    const route = state.lastResponse.route;
    try {
      await apiFetch("/v1/calibrations", {
        method: "POST",
        body: JSON.stringify({
          city_slug: route.market?.city_slug || "warsaw",
          provider_id: document.getElementById("cal-provider-id").value,
          origin_geohash: encodeCoarseGeohash(route.origin_coords.lat, route.origin_coords.lon, 5),
          destination_geohash: encodeCoarseGeohash(
            route.destination_coords.lat,
            route.destination_coords.lon,
            5
          ),
          distance_km: Math.max(0.5, route.distance_km),
          duration_min: Math.max(1.0, route.duration_min),
          paid_amount: document.getElementById("cal-amount").value,
          currency: document.getElementById("cal-currency-label").textContent,
          observed_hour_utc: new Date().getUTCHours(),
        }),
      });
      el.calDialog.close("submitted");
      showToast("Anonymous fare report saved.");
    } catch (err) {
      showToast(err.message);
    }
  });

  // Bootstrap Markets & Health
  try {
    const [health, markets] = await Promise.all([apiFetch("/health"), apiFetch("/v1/markets")]);
    state.markets = markets;
    el.marketStatusSub.textContent = `${markets.length} cities · ${
      health.offline_mode ? "Offline Packs" : "Live Map & Routing"
    }`;

    if (health.maintenance_banner) {
      el.maintenanceBanner.textContent = health.maintenance_banner;
      el.maintenanceBanner.hidden = false;
    }

    const polandGroup = document.createElement("optgroup");
    polandGroup.label = "Poland Pilot";
    const globalGroup = document.createElement("optgroup");
    globalGroup.label = "Global Cities";
    for (const m of markets) {
      const opt = document.createElement("option");
      opt.value = m.city_slug;
      opt.textContent = `${m.city_name} (${m.currency})`;
      if (m.country_code === "PL") polandGroup.appendChild(opt);
      else globalGroup.appendChild(opt);
    }
    el.citySelect.append(polandGroup, globalGroup);

    const initialSlug = markets.some((m) => m.city_slug === "warsaw")
      ? "warsaw"
      : markets[0]?.city_slug;
    if (initialSlug) {
      el.citySelect.value = initialSlug;
      await loadPreferences();
      await selectCity(initialSlug, true);
    }
  } catch (err) {
    showToast(err.message);
  }
}

init();
