/*
 * Pollinator card – the most important pollen indicators and the 5-day
 * outlook for one Pollinator location, in a single compact card.
 *
 * Served and registered automatically by the Pollinator integration.
 * Entities are discovered through their translation keys, so the card works
 * no matter which language the entity IDs were generated in.
 */

const VERSION = "0.3.0";
const DOMAIN = "pollinator";
const LEVEL_COLORS = ["#9e9e9e", "#66bb6a", "#c0ca33", "#ffb300", "#f4511e", "#c62828"];
const CATEGORY_ICONS = { tree: "mdi:tree", grass: "mdi:grass", weed: "mdi:sprout" };

const I18N = {
  en: {
    my_risk: "My risk",
    now: "Now",
    tomorrow: "Tomorrow",
    confidence: "Forecast confidence",
    alert: "Alert",
    mostly: "Mostly {0}",
    quiet: "Little or no pollen",
    in_season: "in season",
    sources: "{0} sources",
    source: "1 source",
    seasonal_only: "seasonal model",
    no_device: "Select a Pollinator location in the card editor.",
    not_found: "Pollinator location not found.",
    today: "Today",
    cfg_device: "Location",
    cfg_title: "Title (optional)",
    cfg_show_categories: "Show categories",
    cfg_show_allergens: "Show active allergens",
    cfg_show_forecast: "Show forecast",
    cfg_max_allergens: "Maximum allergens",
    cfg_forecast_metric: "Forecast bars",
    metric_overall: "Overall pollen",
    metric_personal: "My allergy risk",
    name: "Pollinator",
    description: "Pollen level, allergy risk, categories, top allergens and 5-day outlook in one card.",
  },
  de: {
    my_risk: "Mein Risiko",
    now: "Aktuell",
    tomorrow: "Morgen",
    confidence: "Vorhersagesicherheit",
    alert: "Warnung",
    mostly: "Vor allem {0}",
    quiet: "Kaum Pollenflug",
    in_season: "in Saison",
    sources: "{0} Quellen",
    source: "1 Quelle",
    seasonal_only: "Saisonmodell",
    no_device: "Wähle im Karteneditor einen Pollinator-Standort.",
    not_found: "Pollinator-Standort nicht gefunden.",
    today: "Heute",
    cfg_device: "Standort",
    cfg_title: "Titel (optional)",
    cfg_show_categories: "Kategorien anzeigen",
    cfg_show_allergens: "Aktive Allergene anzeigen",
    cfg_show_forecast: "Vorhersage anzeigen",
    cfg_max_allergens: "Maximale Anzahl Allergene",
    cfg_forecast_metric: "Vorhersagebalken",
    metric_overall: "Gesamtbelastung",
    metric_personal: "Mein Allergierisiko",
    name: "Pollinator",
    description: "Pollenbelastung, Allergierisiko, Kategorien, Hauptallergene und 5-Tage-Ausblick in einer Karte.",
  },
  fr: {
    my_risk: "Mon risque",
    now: "Actuel",
    tomorrow: "Demain",
    confidence: "Fiabilité de la prévision",
    alert: "Alerte",
    mostly: "Surtout {0}",
    quiet: "Peu de pollen",
    in_season: "en saison",
    sources: "{0} sources",
    source: "1 source",
    seasonal_only: "modèle saisonnier",
    no_device: "Choisissez un lieu Pollinator dans l'éditeur de carte.",
    not_found: "Lieu Pollinator introuvable.",
    today: "Auj.",
    cfg_device: "Lieu",
    cfg_title: "Titre (facultatif)",
    cfg_show_categories: "Afficher les catégories",
    cfg_show_allergens: "Afficher les allergènes actifs",
    cfg_show_forecast: "Afficher la prévision",
    cfg_max_allergens: "Nombre maximal d'allergènes",
    cfg_forecast_metric: "Barres de prévision",
    metric_overall: "Pollen global",
    metric_personal: "Mon risque allergique",
    name: "Pollinator",
    description: "Niveau de pollen, risque allergique, catégories, principaux allergènes et prévision sur 5 jours en une carte.",
  },
};

function lang(hass) {
  const language = (hass && (hass.locale?.language || hass.language)) || navigator.language || "en";
  return language.split("-")[0];
}

function t(hass, key, ...args) {
  const table = I18N[lang(hass)] || I18N.en;
  let text = table[key] ?? I18N.en[key] ?? key;
  args.forEach((arg, i) => {
    text = text.replace(`{${i}}`, arg);
  });
  return text;
}

function levelIndex(value) {
  if (value === null || value === undefined || Number.isNaN(value)) return 0;
  return Math.max(0, Math.min(5, Math.floor(Number(value) + 0.5)));
}

function levelColor(value) {
  return LEVEL_COLORS[levelIndex(value)];
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

/** Find the Pollinator device ids and map translation keys to entity ids. */
function pollinatorDevices(hass) {
  const devices = new Map();
  for (const entry of Object.values(hass.entities || {})) {
    if (entry.platform !== DOMAIN || !entry.device_id || !entry.translation_key) continue;
    if (!devices.has(entry.device_id)) devices.set(entry.device_id, {});
    devices.get(entry.device_id)[entry.translation_key] = entry.entity_id;
  }
  return devices;
}

class PollinatorCard extends HTMLElement {
  static getConfigElement() {
    return document.createElement("pollinator-card-editor");
  }

  static getStubConfig(hass) {
    const [deviceId] = pollinatorDevices(hass).keys();
    return { device: deviceId || "" };
  }

  setConfig(config) {
    if (!config) throw new Error("Invalid configuration");
    this._config = {
      show_categories: true,
      show_allergens: true,
      show_forecast: true,
      max_allergens: 4,
      forecast_metric: "overall",
      ...config,
    };
    this._signature = undefined;
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      this.shadowRoot.addEventListener("click", (ev) => {
        const target = ev.composedPath().find((el) => el.dataset && el.dataset.entity);
        if (target) this._moreInfo(target.dataset.entity);
      });
    }
    if (this._hass) this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._config) return;
    const keys = this._keys();
    const signature = keys
      ? Object.values(keys).map((id) => hass.states[id]?.last_updated).join("|") + lang(hass)
      : "none";
    if (signature === this._signature) return;
    this._signature = signature;
    this._render();
  }

  getCardSize() {
    return 2 + (this._config?.show_categories ? 1 : 0) + (this._config?.show_allergens ? 1 : 0) + (this._config?.show_forecast ? 2 : 0);
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  _keys() {
    const devices = pollinatorDevices(this._hass);
    const deviceId = this._config.device || [...devices.keys()][0];
    this._deviceId = deviceId;
    return deviceId ? devices.get(deviceId) : undefined;
  }

  _moreInfo(entityId) {
    this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true }));
  }

  _num(value, digits = 1) {
    if (value === null || value === undefined || value === "" || Number.isNaN(Number(value))) return "–";
    return new Intl.NumberFormat(this._hass.locale?.language || lang(this._hass), {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    }).format(Number(value));
  }

  _state(keys, key) {
    const id = keys[key];
    return id ? this._hass.states[id] : undefined;
  }

  _value(stateObj) {
    if (!stateObj) return null;
    const v = parseFloat(stateObj.state);
    return Number.isNaN(v) ? null : v;
  }

  _levelLabel(indexState, value) {
    const keys = ["none", "very_low", "low", "moderate", "high", "very_high"];
    const key = keys[levelIndex(value)];
    if (indexState && this._hass.formatEntityAttributeValue) {
      return this._hass.formatEntityAttributeValue(indexState, "level", key);
    }
    return key.replace("_", " ");
  }

  _allergenLabel(keys, allergen) {
    const dominant = this._state(keys, "dominant_allergen");
    const label =
      dominant && this._hass.formatEntityState ? this._hass.formatEntityState(dominant, allergen) : allergen;
    // Picker labels list synonyms ("Cypress / juniper / cedar"); the first is enough here.
    return String(label).split(" / ")[0];
  }

  _categoryLabel(indexState, category) {
    if (indexState && this._hass.formatEntityAttributeValue) {
      return this._hass.formatEntityAttributeValue(indexState, "dominant_category", category);
    }
    return category;
  }

  _render() {
    const hass = this._hass;
    const root = this.shadowRoot;
    const keys = this._keys();
    if (!keys) {
      root.innerHTML = `${STYLE}<ha-card><div class="empty">${escapeHtml(t(hass, this._deviceId ? "not_found" : "no_device"))}</div></ha-card>`;
      return;
    }
    const cfg = this._config;
    const index = this._state(keys, "pollen_index");
    const value = this._value(index);
    const risk = this._state(keys, "allergy_risk");
    const now = this._state(keys, "pollen_index_now");
    const tomorrow = this._state(keys, "pollen_index_tomorrow");
    const alert = this._state(keys, "pollen_alert");
    const dominant = this._state(keys, "dominant_allergen");
    const confidence = this._state(keys, "confidence");
    const sources = this._state(keys, "active_sources");
    const device = hass.devices?.[this._deviceId];
    const title = cfg.title || device?.name_by_user || device?.name || "Pollinator";

    const color = levelColor(value);
    const pct = value === null ? 0 : Math.max(0, Math.min(1, value / 5));
    const circumference = 2 * Math.PI * 34;
    const dominantKey = dominant?.state && dominant.state !== "none" && dominant.state !== "unknown" ? dominant.state : null;
    const subtitle = dominantKey
      ? t(hass, "mostly", this._allergenLabel(keys, dominantKey))
      : t(hass, "quiet");
    const alertOn = alert?.state === "on";
    const sourceCount = this._value(sources);

    const stat = (label, stateObj) => {
      const v = this._value(stateObj);
      return stateObj
        ? `<div class="stat" data-entity="${stateObj.entity_id}">
             <span class="stat-label">${escapeHtml(label)}</span>
             <span class="stat-value"><i class="dot" style="background:${levelColor(v)}"></i>${this._num(v)}</span>
           </div>`
        : "";
    };

    let html = `${STYLE}<ha-card>
      <div class="header">
        <ha-icon class="logo" icon="mdi:flower-pollen"></ha-icon>
        <div class="title">${escapeHtml(title)}</div>
        ${alertOn ? `<div class="alert" data-entity="${alert.entity_id}"><ha-icon icon="mdi:alert-circle"></ha-icon>${escapeHtml(t(hass, "alert"))}</div>` : ""}
      </div>
      <div class="hero">
        <div class="ring" data-entity="${index?.entity_id ?? ""}">
          <svg viewBox="0 0 80 80" aria-hidden="true">
            <circle cx="40" cy="40" r="34" class="track"></circle>
            <circle cx="40" cy="40" r="34" class="arc" style="opacity:${pct > 0 ? 1 : 0};stroke:${color};stroke-dasharray:${(pct * circumference).toFixed(1)} ${circumference.toFixed(1)}"></circle>
          </svg>
          <div class="ring-value">${this._num(value)}</div>
        </div>
        <div class="summary" data-entity="${index?.entity_id ?? ""}">
          <div class="level" style="color:${color}">${escapeHtml(this._levelLabel(index, value))}</div>
          <div class="subtitle">${escapeHtml(subtitle)}</div>
          <div class="meta">${
            confidence
              ? `<span title="${escapeHtml(t(hass, "confidence"))}"><ha-icon icon="mdi:bullseye-arrow"></ha-icon>${this._num(this._value(confidence), 0)} %</span>`
              : ""
          }${
            sources
              ? `<span title="${escapeHtml(sourceCount === 1 ? t(hass, "source") : sourceCount ? t(hass, "sources", this._num(sourceCount, 0)) : t(hass, "seasonal_only"))}"><ha-icon icon="mdi:database-sync"></ha-icon>${sourceCount ? this._num(sourceCount, 0) : "–"}</span>`
              : ""
          }</div>
        </div>
        <div class="stats">
          ${stat(t(hass, "my_risk"), risk)}
          ${stat(t(hass, "now"), now)}
          ${stat(t(hass, "tomorrow"), tomorrow)}
        </div>
      </div>`;

    if (cfg.show_categories) {
      html += `<div class="categories">`;
      for (const category of ["tree", "grass", "weed"]) {
        const s = this._state(keys, `category_${category}`);
        if (!s) continue;
        const v = this._value(s);
        const inSeason = s.attributes?.in_season;
        html += `<div class="category" data-entity="${s.entity_id}" title="${inSeason ? escapeHtml(t(hass, "in_season")) : ""}">
          <ha-icon icon="${CATEGORY_ICONS[category]}"></ha-icon>
          <div class="cat-body">
            <div class="cat-top"><span>${escapeHtml(this._categoryLabel(index, category))}</span><span class="cat-value">${this._num(v)}</span></div>
            <div class="bar"><div style="width:${Math.min(100, ((v || 0) / 5) * 100)}%;background:${levelColor(v)}"></div></div>
          </div>
          ${inSeason ? `<i class="season" title="${escapeHtml(t(hass, "in_season"))}"></i>` : ""}
        </div>`;
      }
      html += `</div>`;
    }

    if (cfg.show_allergens && cfg.max_allergens > 0) {
      const active = Object.entries(keys)
        .filter(([key]) => key.startsWith("allergen_"))
        .map(([key, id]) => ({ allergen: key.slice(9), id, v: this._value(hass.states[id]) }))
        .filter((a) => a.v !== null && a.v >= 0.5)
        .sort((a, b) => b.v - a.v)
        .slice(0, cfg.max_allergens);
      if (active.length) {
        html += `<div class="chips">${active
          .map(
            (a) => `<div class="chip" data-entity="${a.id}"><i class="dot" style="background:${levelColor(a.v)}"></i>${escapeHtml(
              this._allergenLabel(keys, a.allergen)
            )}<span>${this._num(a.v)}</span></div>`
          )
          .join("")}</div>`;
      }
    }

    if (cfg.show_forecast) {
      const metricState = cfg.forecast_metric === "personal" ? risk : index;
      const overallForecast = index?.attributes?.forecast || [];
      const personalForecast = risk?.attributes?.forecast || [];
      const forecast = (metricState?.attributes?.forecast || []).slice(0, 5);
      if (forecast.length) {
        const fmt = new Intl.DateTimeFormat(hass.locale?.language || lang(hass), { weekday: "short" });
        html += `<div class="forecast" data-entity="${metricState.entity_id}">`;
        forecast.forEach((day, i) => {
          const v = day.value;
          const other = cfg.forecast_metric === "personal" ? overallForecast[i] : personalForecast[i];
          const date = new Date(`${day.date}T12:00:00`);
          const label = i === 0 ? t(hass, "today") : fmt.format(date);
          const height = Math.max(6, ((v || 0) / 5) * 100);
          html += `<div class="day">
            <div class="day-value">${this._num(v)}</div>
            <div class="column">
              <div class="fill" style="height:${height}%;background:${levelColor(v)};opacity:${0.45 + 0.55 * ((day.confidence ?? 100) / 100)}"></div>
              ${other && other.value !== null && Math.abs(other.value - (v ?? 0)) >= 0.25 ? `<i class="marker" style="bottom:${Math.min(100, (other.value / 5) * 100)}%"></i>` : ""}
            </div>
            <div class="day-label">${escapeHtml(label)}</div>
            <div class="day-level">${escapeHtml(this._levelLabel(index, v))}</div>
          </div>`;
        });
        html += `</div>`;
      }
    }

    html += `</ha-card>`;
    root.innerHTML = html;
  }
}

class PollinatorCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = { ...config };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _schema() {
    const hass = this._hass;
    return [
      { name: "device", selector: { device: { filter: { integration: DOMAIN } } } },
      { name: "title", selector: { text: {} } },
      {
        type: "grid",
        name: "",
        schema: [
          { name: "show_categories", selector: { boolean: {} } },
          { name: "show_allergens", selector: { boolean: {} } },
          { name: "show_forecast", selector: { boolean: {} } },
          { name: "max_allergens", selector: { number: { min: 0, max: 8, mode: "box" } } },
        ],
      },
      {
        name: "forecast_metric",
        selector: {
          select: {
            mode: "dropdown",
            options: [
              { value: "overall", label: t(hass, "metric_overall") },
              { value: "personal", label: t(hass, "metric_personal") },
            ],
          },
        },
      },
    ];
  }

  _render() {
    if (!this._hass || !this._config) return;
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (schema) => t(this._hass, `cfg_${schema.name}`);
      this._form.addEventListener("value-changed", (ev) => {
        this._config = ev.detail.value;
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: this._config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.schema = this._schema();
    this._form.data = {
      show_categories: true,
      show_allergens: true,
      show_forecast: true,
      max_allergens: 4,
      forecast_metric: "overall",
      ...this._config,
    };
  }
}

const STYLE = `<style>
  ha-card { padding: 14px 16px 12px; overflow: hidden; }
  [data-entity] { cursor: pointer; }
  .empty { padding: 8px 0; color: var(--secondary-text-color); }
  .header { display: flex; align-items: center; gap: 8px; margin-bottom: 10px; }
  .logo { color: #c026d3; --mdc-icon-size: 20px; }
  .title { flex: 1; font-size: 16px; font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .alert { display: flex; align-items: center; gap: 4px; padding: 2px 10px 2px 6px; border-radius: 12px;
           background: rgba(198, 40, 40, 0.14); color: #c62828; font-size: 12px; font-weight: 600; --mdc-icon-size: 16px; }
  .hero { display: grid; grid-template-columns: 76px 1fr auto; gap: 14px; align-items: center; }
  .ring { position: relative; width: 76px; height: 76px; }
  .ring svg { width: 100%; height: 100%; transform: rotate(-90deg); }
  .ring circle { fill: none; stroke-width: 8; }
  .ring .track { stroke: var(--divider-color, rgba(127,127,127,0.25)); }
  .ring .arc { stroke-linecap: round; transition: stroke-dasharray 0.6s ease; }
  .ring-value { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
                font-size: 22px; font-weight: 600; }
  .summary { min-width: 0; }
  .level { font-size: 20px; font-weight: 600; line-height: 1.2; }
  .subtitle { color: var(--primary-text-color); font-size: 14px; margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .meta { display: flex; gap: 12px; color: var(--secondary-text-color); font-size: 12px; margin-top: 4px; white-space: nowrap; }
  .meta span { display: inline-flex; align-items: center; gap: 3px; --mdc-icon-size: 14px; }
  .stats { display: flex; flex-direction: column; gap: 4px; }
  .stat { display: flex; justify-content: space-between; gap: 12px; font-size: 13px; }
  .stat-label { color: var(--secondary-text-color); }
  .stat-value { font-weight: 600; display: flex; align-items: center; gap: 6px; }
  .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; flex: none; }
  .categories { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-top: 14px; }
  .category { position: relative; display: flex; align-items: center; gap: 8px; min-width: 0; --mdc-icon-size: 18px;
              color: var(--secondary-text-color); }
  .cat-body { flex: 1; min-width: 0; }
  .cat-top { display: flex; justify-content: space-between; font-size: 12px; color: var(--primary-text-color); gap: 4px; }
  .cat-top span:first-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .cat-value { font-weight: 600; }
  .bar { height: 5px; border-radius: 3px; background: var(--divider-color, rgba(127,127,127,0.25)); margin-top: 4px; overflow: hidden; }
  .bar div { height: 100%; border-radius: 3px; }
  .season { position: absolute; top: -2px; left: 13px; width: 6px; height: 6px; border-radius: 50%; background: #66bb6a;
            box-shadow: 0 0 0 2px var(--ha-card-background, var(--card-background-color, #fff)); }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; }
  .chip { display: flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 14px; font-size: 12px;
          background: var(--secondary-background-color, rgba(127,127,127,0.12)); }
  .chip span { font-weight: 600; }
  .forecast { display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; margin-top: 14px; padding-top: 10px;
              border-top: 1px solid var(--divider-color, rgba(127,127,127,0.25)); }
  .day { display: flex; flex-direction: column; align-items: center; min-width: 0; }
  .day-value { font-size: 12px; font-weight: 600; }
  .column { position: relative; width: 14px; height: 40px; margin: 4px 0; border-radius: 7px;
            background: var(--divider-color, rgba(127,127,127,0.2)); display: flex; align-items: flex-end; }
  .fill { width: 100%; border-radius: 7px; }
  .marker { position: absolute; left: -4px; right: -4px; height: 2px; border-radius: 1px;
            background: var(--primary-text-color); transform: translateY(1px); }
  .day-label { font-size: 12px; color: var(--primary-text-color); }
  .day-level { font-size: 10px; color: var(--secondary-text-color); text-align: center; white-space: nowrap;
               overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
</style>`;

/*
 * Integration-provided modules can load before Home Assistant installs its
 * scoped custom-element registry. Defining early would register the card in
 * the native registry only, where Lovelace cannot see it, so wait for the
 * app shell and then define in whatever registry is active.
 */
async function registerElements() {
  for (let i = 0; i < 600 && !window.customElements.get("home-assistant"); i++) {
    await new Promise((resolve) => setTimeout(resolve, 50));
  }
  const registry = window.customElements;
  if (!registry.get("pollinator-card")) registry.define("pollinator-card", PollinatorCard);
  if (!registry.get("pollinator-card-editor")) registry.define("pollinator-card-editor", PollinatorCardEditor);
}
registerElements();

window.customCards = window.customCards || [];
window.customCards.push({
  type: "pollinator-card",
  name: "Pollinator",
  description: t(undefined, "description"),
  preview: true,
  documentationURL: "https://github.com/benkl/pollinator#pollinator-card",
});

console.info(`%c POLLINATOR-CARD %c ${VERSION} `, "background:#c026d3;color:#fff;border-radius:3px 0 0 3px", "background:#facc15;color:#000;border-radius:0 3px 3px 0");
