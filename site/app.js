// cb-watch : affiche site/data/brief.json produit par `python -m cbwatch run`.
"use strict";

const LEVEL_LABEL = { high: "Important", warn: "À surveiller", info: "Info" };
const LEVEL_ICON = { high: "▲", warn: "●", info: "i" };

const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const fmt = (v, d = 2) =>
  v == null || Number.isNaN(v) ? "—" : Number(v).toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d });

function signed(v, d, suffix) {
  if (v == null) return { text: "—", cls: "flat" };
  const cls = v > 0 ? "up" : v < 0 ? "down" : "flat";
  const arrow = v > 0 ? "▲ " : v < 0 ? "▼ " : "";
  return { text: arrow + (v > 0 ? "+" : "") + fmt(v, d) + suffix, cls };
}

function ago(iso) {
  const min = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (min < 1) return "à l'instant";
  if (min < 60) return `il y a ${min} min`;
  const h = Math.round(min / 60);
  if (h < 48) return `il y a ${h} h`;
  return `il y a ${Math.round(h / 24)} j`;
}

function renderAlerts(alerts) {
  const box = document.getElementById("alerts");
  if (!alerts.length) {
    box.innerHTML = '<p class="calm">Rien à signaler.</p>';
    return;
  }
  box.innerHTML = alerts
    .map(
      (a) => `<div class="alert ${esc(a.level)}">
        <div class="t"><span class="tag">${LEVEL_ICON[a.level] || ""} ${esc(LEVEL_LABEL[a.level] || a.level)}</span>${
          a.new ? '<span class="tag new">Nouveau</span>' : ""
        }${esc(a.title)}</div>
        <div class="b">${esc(a.body)}</div>
      </div>`
    )
    .join("");
}

function renderMarkets(rows) {
  document.getElementById("markets").innerHTML = rows
    .map((m) => {
      if (m.value == null) {
        return `<div class="row"><span>${esc(m.name)}</span><span class="value muted">—</span><span class="chg flat">${esc(m.error || "")}</span></div>`;
      }
      const isRate = m.unit === "%";
      const value = fmt(m.value, isRate ? 2 : m.decimals ?? 2) + (isRate ? " %" : "");
      const chg = isRate ? signed(m.change_bp, 0, " bp") : signed(m.change_pct, 2, " %");
      return `<div class="row"><span>${esc(m.name)}</span><span class="value">${value}</span><span class="chg ${chg.cls}">${chg.text}</span></div>`;
    })
    .join("");
}

function renderBonds(bonds) {
  const box = document.getElementById("bonds");
  if (!bonds.length) {
    box.innerHTML = '<p class="calm">Aucune CB suivie (config.toml).</p>';
    return;
  }
  box.innerHTML = bonds
    .map((b) => {
      if (b.error && b.model_price == null) {
        return `<div class="bond"><div class="name">${esc(b.short || b.id)}</div><div class="err">${esc(b.error)}</div></div>`;
      }
      const chg = signed(b.spot_change_pct, 2, " %");
      const ev = b.next_event
        ? `<div class="event">Prochaine échéance : ${esc(b.next_event.label)} — ${esc(b.next_event.date)}</div>`
        : "";
      const rich =
        b.richness != null
          ? `<br>Marché ${fmt(b.market_price)} contre modèle ${fmt(b.model_price)} : ${b.richness > 0 ? "cher" : "bon marché"} de ${fmt(Math.abs(b.richness))} pts`
          : "";
      return `<div class="bond" role="button" tabindex="0">
        <div class="head">
          <span class="name">${esc(b.short || b.id)}</span>
          <span class="spot">${esc(b.ticker)} ${fmt(b.spot)}${b.stale_spot ? " (ancien)" : ""} <span class="${chg.cls}">${chg.text}</span></span>
        </div>
        <div class="grid4">
          <div><div class="k">Prix modèle</div><div class="v">${fmt(b.model_price)}</div></div>
          <div><div class="k">Parité</div><div class="v">${fmt(b.parity)}</div></div>
          <div><div class="k">Prime</div><div class="v">${fmt(b.premium_pct, 0)} %</div></div>
          <div><div class="k">Delta</div><div class="v">${fmt(b.delta * 100, 0)} %</div></div>
        </div>
        ${ev}
        <div class="more">
          ${esc(b.name)}<br>
          Prix de conversion ${fmt(b.conversion_price)} ${esc(b.currency)} · maturité ${esc(b.maturity)}<br>
          Vol ${fmt(b.volatility * 100, 1)} % · spread de crédit ${fmt(b.credit_spread * 1e4, 0)} bp · snapshot du ${esc(b.snapshot_date)}${rich}
        </div>
      </div>`;
    })
    .join("");
  box.querySelectorAll(".bond").forEach((el) => {
    const toggle = () => el.classList.toggle("open");
    el.addEventListener("click", toggle);
    el.addEventListener("keydown", (e) => (e.key === "Enter" || e.key === " ") && toggle());
  });
}

function renderFilings(filings, status) {
  const box = document.getElementById("filings");
  if (status !== "ok") {
    box.innerHTML = `<div class="empty">Veille ${esc(status)}.</div>`;
    return;
  }
  if (!filings.length) {
    box.innerHTML = '<div class="empty">Aucune annonce de convertible ces derniers jours.</div>';
    return;
  }
  box.innerHTML = filings
    .map(
      (f) => `<a class="filing" href="${esc(f.url)}" target="_blank" rel="noopener">
        <div>${f.new ? '<span class="tag new">Nouveau</span>' : ""}<span class="tag">${esc(f.label)}</span>${esc(f.company)}${f.ticker ? ` (${esc(f.ticker)})` : ""}</div>
        <div class="meta">${esc(f.form)} · ${esc(f.filed)}${f.tracked ? ' · <span class="tracked">émetteur suivi</span>' : ""}</div>
      </a>`
    )
    .join("");
}

function renderErrors(errors) {
  const box = document.getElementById("errors-box");
  box.hidden = !errors.length;
  document.getElementById("errors").innerHTML = errors.map((e) => `<li>${esc(e)}</li>`).join("");
}

async function load() {
  const btn = document.getElementById("refresh");
  btn.classList.add("spin");
  try {
    const resp = await fetch(`data/brief.json?t=${Date.now()}`, { cache: "no-store" });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const b = await resp.json();
    document.getElementById("stamp").textContent = `Mis à jour ${ago(b.generated)} · ${new Date(b.generated).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" })}`;
    renderAlerts(b.alerts || []);
    renderMarkets(b.markets || []);
    renderBonds(b.bonds || []);
    renderFilings(b.filings || [], b.edgar || "indisponible");
    renderErrors(b.errors || []);
  } catch (err) {
    document.getElementById("stamp").textContent = `Brief introuvable (${err.message})`;
  } finally {
    btn.classList.remove("spin");
  }
}

document.getElementById("refresh").addEventListener("click", load);
document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && load());
if ("serviceWorker" in navigator && window.isSecureContext) {
  navigator.serviceWorker.register("sw.js").catch(() => {});
}
load();
