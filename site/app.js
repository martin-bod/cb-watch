// cb-watch : affiche site/data/brief.json produit par `python -m cbwatch run`.
// Trois onglets : Marché (veille et macro), Portefeuille (positions gardées sur ce
// téléphone uniquement), CB (opérations sur convertibles et CB suivies).
"use strict";

const LEVEL_LABEL = { high: "Important", warn: "À surveiller", info: "Info" };
const LEVEL_ICON = { high: "▲", warn: "●", info: "i" };
const TITLES = { market: "Marché", portfolio: "Portefeuille", cb: "Convertibles" };
const STORE = "cbwatch.positions.v1";
const TOKEN = "cbwatch.github-token.v1"; // jeton GitHub, gardé sur ce téléphone uniquement
const REPO = "martin-bod/cb-watch";
const RUN_WAIT_MS = 8 * 60 * 1000; // calcul (2 min) + publication (1 à 2 min), avec marge
const POLL_MS = 20 * 1000;
const FILTERS = [
  ["all", "Tout"],
  ["issue", "Émissions"],
  ["redemption", "Remboursements"],
  ["repurchase", "Rachats"],
  ["tracked", "Mes émetteurs"],
];

let brief = null;
let dealFilter = "all";
let computing = false; // un calcul lancé depuis le bouton est en cours

// ---------------------------------------------------------------- utilitaires

const $ = (id) => document.getElementById(id);
const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const safeUrl = (u) => (/^https:\/\//i.test(String(u || "")) ? esc(u) : "#");
const fmt = (v, d = 2) =>
  v == null || Number.isNaN(Number(v))
    ? "—"
    : Number(v).toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d });

function signed(v, d, suffix) {
  if (v == null || Number.isNaN(v)) return { text: "—", cls: "flat" };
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

const shortDate = (iso) =>
  iso ? new Date(iso.length <= 10 ? `${iso}T12:00:00Z` : iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short" }) : "";

const money = (v, cur) => `${fmt(v, 2)} ${cur === "EUR" ? "€" : cur === "USD" ? "$" : cur}`;

// ------------------------------------------------------------------- onglets

function showTab(name) {
  if (!TITLES[name]) name = "market";
  for (const t of Object.keys(TITLES)) $(`tab-${t}`).hidden = t !== name;
  document.querySelectorAll(".tabbar a").forEach((a) => a.classList.toggle("active", a.dataset.tab === name));
  $("page-title").textContent = TITLES[name];
  window.scrollTo(0, 0);
}

window.addEventListener("hashchange", () => showTab(location.hash.slice(1)));

// --------------------------------------------------------------- onglet Marché

function renderAlerts(alerts) {
  const box = $("alerts");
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
  $("markets").innerHTML = rows
    .map((m) => {
      if (m.value == null) {
        return `<div class="row"><span>${esc(m.name)}</span><span class="value muted">—</span><span class="chg flat">${esc(m.error || "")}</span></div>`;
      }
      let value, chg;
      if (m.unit === "%") {
        value = `${fmt(m.value, 2)} %`;
        chg = signed(m.change_bp, 0, " bp");
      } else if (m.unit === "bp") {
        value = `${fmt(m.value, 0)} bp`;
        chg = signed(m.change_bp, 0, " bp");
      } else {
        value = fmt(m.value, m.decimals ?? 2);
        chg = signed(m.change_pct, 2, " %");
      }
      return `<div class="row"><span>${esc(m.name)}</span><span class="value">${value}</span><span class="chg ${chg.cls}">${chg.text}</span></div>`;
    })
    .join("");
}

function renderHeadlines(items) {
  const box = $("headlines");
  if (!items.length) {
    box.innerHTML = '<div class="empty">Pas de titre macro disponible.</div>';
    return;
  }
  box.innerHTML = items
    .map(
      (h) => `<a class="headline" href="${safeUrl(h.url)}" target="_blank" rel="noopener">
        <div>${esc(h.title)}</div>
        <div class="meta">${esc(h.source)} · ${esc(shortDate(h.published))}</div>
      </a>`
    )
    .join("");
}

function renderErrors(errors) {
  $("errors-box").hidden = !errors.length;
  $("errors").innerHTML = errors.map((e) => `<li>${esc(e)}</li>`).join("");
}

// ---------------------------------------------------------------- onglet CB

function renderFilters() {
  $("filters").innerHTML = FILTERS.map(
    ([key, label]) => `<button type="button" data-f="${key}" class="${key === dealFilter ? "on" : ""}">${label}</button>`
  ).join("");
  $("filters").querySelectorAll("button").forEach((b) =>
    b.addEventListener("click", () => {
      dealFilter = b.dataset.f;
      renderFilters();
      renderDeals(brief ? brief.deals || [] : [], brief ? brief.edgar : "");
    })
  );
}

function keepDeal(d) {
  if (dealFilter === "all") return true;
  if (dealFilter === "issue") return d.category === "offering" || d.category === "pricing";
  if (dealFilter === "tracked") return d.tracked;
  return d.category === dealFilter;
}

function capText(v) {
  if (v == null) return "";
  return v >= 1e9 ? `capitalisation ≈ ${fmt(v / 1e9, 1)} Md$` : `capitalisation ≈ ${fmt(v / 1e6, 0)} M$`;
}

const TERM_LABEL = { amount: "", coupon: "coupon ", maturity: "échéance ", premium: "prime ", conversion_price: "conversion " };

function renderDeals(deals, edgarStatus) {
  const box = $("deals");
  const shown = deals.filter(keepDeal);
  let html = shown
    .map((d) => {
      const terms = Object.entries(d.terms || {})
        .filter(([, v]) => v)
        .map(([k, v]) => `<span>${esc((TERM_LABEL[k] ?? "") + v)}</span>`)
        .join("");
      const facts = [d.sector, capText(d.market_cap_usd), d.source === "SEC" ? "source : SEC" : ""].filter(Boolean).join(" · ");
      const links = (d.links || [])
        .map((l) => `<a href="${safeUrl(l.url)}" target="_blank" rel="noopener">${esc(l.label)}</a>`)
        .join("");
      return `<article class="deal">
        <div class="who">
          <span class="company">${esc(d.company)}${d.ticker ? ` <span class="muted small">${esc(d.ticker)}</span>` : ""}</span>
          <span class="date">${esc(shortDate(d.date))}</span>
        </div>
        <div><span class="tag cat-${esc(d.category)}">${esc(d.label)}</span>${d.new ? '<span class="tag new">Nouveau</span>' : ""}${
          d.tracked ? '<span class="tag">Émetteur suivi</span>' : ""
        }</div>
        <div class="title">${esc(d.title)}</div>
        ${terms ? `<div class="terms">${terms}</div>` : ""}
        ${d.pitch ? `<div class="pitch">${esc(d.pitch)}</div>` : ""}
        ${facts ? `<div class="facts">${esc(facts)}</div>` : ""}
        <div class="links">${links}</div>
      </article>`;
    })
    .join("");
  if (!shown.length) html = '<p class="calm">Aucune opération dans ce filtre ces derniers jours.</p>';
  if (edgarStatus && edgarStatus !== "ok") {
    html += `<p class="hint">Dépôts SEC : ${esc(edgarStatus)}. Les opérations viennent de la presse.</p>`;
  }
  box.innerHTML = html;
}

function renderBonds(bonds) {
  const box = $("bonds");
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

// --------------------------------------------------------- onglet Portefeuille

function loadPositions() {
  try {
    const raw = JSON.parse(localStorage.getItem(STORE) || "[]");
    return Array.isArray(raw) ? raw.filter((p) => p && p.t && p.q > 0 && p.c >= 0) : [];
  } catch {
    return [];
  }
}

function savePositions(list) {
  localStorage.setItem(STORE, JSON.stringify(list));
}

function quoteMap() {
  const out = {};
  for (const [sym, name, cur, last, prev, day] of (brief && brief.quotes) || []) out[sym] = { sym, name, cur, last, prev, day };
  return out;
}

/** Ticker saisi → symbole de l'univers (ticker exact, ou « TICKER — Nom » choisi dans la liste, ou nom). */
function resolveTicker(text, quotes) {
  const raw = text.trim();
  if (!raw) return "";
  const head = raw.split(" — ")[0].trim().toUpperCase();
  if (quotes[head]) return head;
  const lower = raw.toLowerCase();
  const byName = Object.values(quotes).find((q) => q.name.toLowerCase() === lower);
  return byName ? byName.sym : head;
}

function renderPortfolio() {
  const quotes = quoteMap();
  const fx = (brief && brief.fx_to_eur) || { EUR: 1 };
  const positions = loadPositions();
  let value = 0, cost = 0, dayMove = 0, missing = 0;
  const rows = positions.map((p) => {
    const q = quotes[p.t];
    if (!q) {
      missing += 1;
      return { p, q: null };
    }
    const rate = fx[q.cur];
    const v = p.q * q.last;
    const c = p.q * p.c;
    const day = q.prev ? p.q * (q.last - q.prev) : 0;
    if (rate != null) {
      value += v * rate;
      cost += c * rate;
      dayMove += day * rate;
    } else missing += 1;
    return { p, q, v, c, day, rate, valueEur: rate != null ? v * rate : null };
  });
  rows.sort((a, b) => (b.valueEur ?? -1) - (a.valueEur ?? -1));

  const pnl = value - cost;
  const pnlPct = cost > 0 ? (100 * pnl) / cost : null;
  const dayPct = value - dayMove > 0 ? (100 * dayMove) / (value - dayMove) : null;
  const sp = signed(pnl, 2, " €"), spp = signed(pnlPct, 2, " %"), sd = signed(dayMove, 2, " €"), sdp = signed(dayPct, 2, " %");
  $("ptf-summary").innerHTML = positions.length
    ? `<div class="k">Valeur du portefeuille</div>
       <div class="big">${fmt(value, 2)} €</div>
       <div class="grid2">
         <div><div class="k">Plus/moins-value latente</div><div class="v ${sp.cls}">${sp.text}</div><div class="${spp.cls}">${spp.text}</div></div>
         <div><div class="k">Variation du jour</div><div class="v ${sd.cls}">${sd.text}</div><div class="${sdp.cls}">${sdp.text}</div></div>
       </div>
       <div class="k" style="margin-top:8px">Investi : ${fmt(cost, 2)} € · ${positions.length} ligne(s)${missing ? ` · ${missing} sans cours` : ""}</div>`
    : '<div class="k">Aucune position. Ajoute ta première ligne ci-dessous.</div>';

  $("positions").innerHTML = rows.length
    ? rows
        .map(({ p, q, v, c, day, valueEur }) => {
          if (!q) {
            return `<div class="pos" data-t="${esc(p.t)}"><div class="l1"><span class="t">${esc(p.t)}</span><span>${fmt(p.q, 0)} × PRU ${fmt(p.c)}</span></div>
              <div class="l2"><span class="warn">Cours non publié : ajoute « ${esc(p.t)} » dans [portfolio] extra de config.toml</span></div></div>`;
          }
          const perf = signed(c > 0 ? (100 * (v - c)) / c : null, 2, " %");
          const pl = signed(v - c, 2, q.cur === "EUR" ? " €" : ` ${q.cur}`);
          const d = signed(q.prev ? (100 * (q.last / q.prev - 1)) : null, 2, " %");
          const weight = value > 0 && valueEur != null ? ` · ${fmt((100 * valueEur) / value, 1)} % du ptf` : "";
          return `<div class="pos" data-t="${esc(p.t)}">
            <div class="l1"><span class="t">${esc(q.name)} <span class="muted small">${esc(p.t)}</span></span><span>${valueEur != null ? fmt(valueEur, 0) + " €" : money(v, q.cur)}</span></div>
            <div class="l2"><span>${fmt(p.q, p.q % 1 ? 2 : 0)} × ${money(q.last, q.cur)} (PRU ${fmt(p.c)})${weight}</span><span class="${perf.cls}">${perf.text}</span></div>
            <div class="l2"><span>P/L ${esc(pl.text)} · jour <span class="${d.cls}">${d.text}</span></span><span>${esc(shortDate(q.day))}</span></div>
          </div>`;
        })
        .join("")
    : "";

  $("positions").querySelectorAll(".pos").forEach((el) =>
    el.addEventListener("click", () => {
      const p = loadPositions().find((x) => x.t === el.dataset.t);
      if (!p) return;
      $("f-ticker").value = p.t;
      $("f-qty").value = p.q;
      $("f-cost").value = p.c;
      $("f-replace").checked = true;
      updateHint();
      const del = confirm(`Position ${p.t} chargée dans le formulaire pour la modifier.\n\nLa supprimer plutôt ?`);
      if (del) {
        savePositions(loadPositions().filter((x) => x.t !== p.t));
        $("ptf-form").reset();
        renderPortfolio();
      } else {
        $("ptf-form").scrollIntoView({ behavior: "smooth" });
      }
    })
  );
}

function fillUniverse() {
  const quotes = quoteMap();
  $("universe").innerHTML = Object.values(quotes)
    .sort((a, b) => a.name.localeCompare(b.name))
    .map((q) => `<option value="${esc(q.sym)} — ${esc(q.name)}"></option>`)
    .join("");
}

function updateHint() {
  const quotes = quoteMap();
  const sym = resolveTicker($("f-ticker").value, quotes);
  const q = quotes[sym];
  $("f-hint").textContent = !sym
    ? ""
    : q
      ? `${q.name} · dernier cours ${money(q.last, q.cur)} (${shortDate(q.day)}) · prix de revient en ${q.cur}`
      : `« ${sym} » n'est pas dans l'univers publié : la ligne sera gardée mais sans cours (à ajouter dans config.toml).`;
}

$("f-ticker").addEventListener("input", updateHint);

$("ptf-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const quotes = quoteMap();
  const t = resolveTicker($("f-ticker").value, quotes);
  const q = Number($("f-qty").value);
  const c = Number($("f-cost").value);
  if (!t || !(q > 0) || !(c >= 0)) return;
  const list = loadPositions();
  const old = list.find((x) => x.t === t);
  if (old && !$("f-replace").checked) {
    const total = old.q + q;
    old.c = (old.q * old.c + q * c) / total; // PRU pondéré
    old.q = total;
  } else if (old) {
    old.q = q;
    old.c = c;
  } else list.push({ t, q, c });
  savePositions(list);
  $("ptf-form").reset();
  $("f-hint").textContent = `${t} enregistré.`;
  renderPortfolio();
});

$("ptf-export").addEventListener("click", async () => {
  const text = JSON.stringify(loadPositions());
  const io = $("ptf-io");
  io.hidden = false;
  io.value = text;
  io.select();
  try {
    await navigator.clipboard.writeText(text);
    $("f-hint").textContent = "Sauvegarde copiée dans le presse-papiers (colle-la dans Notes, par exemple).";
  } catch {
    $("f-hint").textContent = "Copie la sauvegarde affichée ci-dessous.";
  }
});

$("ptf-import").addEventListener("click", () => {
  const io = $("ptf-io");
  if (io.hidden || !io.value.trim()) {
    io.hidden = false;
    io.value = "";
    io.focus();
    return;
  }
  try {
    const list = JSON.parse(io.value);
    if (!Array.isArray(list)) throw new Error("format");
    const clean = list
      .filter((p) => p && typeof p.t === "string" && Number(p.q) > 0 && Number(p.c) >= 0)
      .map((p) => ({ t: p.t.toUpperCase(), q: Number(p.q), c: Number(p.c) }));
    if (!confirm(`Remplacer tes positions par les ${clean.length} ligne(s) importée(s) ?`)) return;
    savePositions(clean);
    io.hidden = true;
    renderPortfolio();
  } catch {
    alert("Sauvegarde illisible : colle le texte exporté tel quel.");
  }
});

// ------------------------------------------------------------------ chargement

async function load() {
  const btn = $("refresh");
  btn.classList.add("spin");
  try {
    const resp = await fetch(`data/brief.json?t=${Date.now()}`, { cache: "no-store" });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    brief = await resp.json();
    $("stamp").textContent =
      `Mis à jour ${ago(brief.generated)} · ${new Date(brief.generated).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" })}` +
      (computing ? " · calcul en cours…" : "");
    renderAlerts(brief.alerts || []);
    renderMarkets(brief.markets || []);
    renderHeadlines(brief.headlines || []);
    renderErrors(brief.errors || []);
    renderFilters();
    renderDeals(brief.deals || [], brief.edgar || "");
    renderBonds(brief.bonds || []);
    fillUniverse();
    renderPortfolio();
  } catch (err) {
    $("stamp").textContent = `Brief introuvable (${err.message})`;
    renderPortfolio();
  } finally {
    btn.classList.toggle("spin", computing);
  }
}

// ------------------------------------------------- calcul à la demande (bouton ↻)
// Appui court : relit le brief et, si un jeton GitHub est enregistré, lance le
// workflow de calcul puis guette le nouveau brief. Appui long : saisir le jeton.

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function dispatchRun(token) {
  const resp = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/daily.yml/dispatches`, {
    method: "POST",
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${token}`,
      "X-GitHub-Api-Version": "2022-11-28",
    },
    body: JSON.stringify({ ref: "main" }),
  });
  if (resp.status === 401) throw new Error("jeton refusé : appui long sur ↻ pour le remplacer");
  if (resp.status === 403 || resp.status === 404) throw new Error("jeton sans droit Actions sur cb-watch");
  if (resp.status !== 204) throw new Error(`GitHub ${resp.status}`);
}

async function refresh() {
  await load();
  const token = localStorage.getItem(TOKEN);
  if (!token || computing) return;
  const before = brief && brief.generated;
  try {
    await dispatchRun(token);
  } catch (err) {
    $("stamp").textContent += ` · calcul non lancé (${err.message})`;
    return;
  }
  computing = true;
  $("refresh").classList.add("spin");
  $("stamp").textContent += " · calcul lancé (3 min environ)…";
  const start = Date.now();
  let fresh = false;
  while (Date.now() - start < RUN_WAIT_MS) {
    await sleep(POLL_MS);
    await load();
    if (brief && brief.generated !== before) {
      fresh = true;
      break;
    }
  }
  computing = false;
  await load();
  if (!fresh) $("stamp").textContent += " · nouveau brief pas encore publié, réessaie plus tard";
}

function setToken() {
  const has = Boolean(localStorage.getItem(TOKEN));
  const text = prompt(
    "Jeton GitHub pour lancer le calcul depuis le bouton ↻ " +
      "(jeton à portée fine, dépôt cb-watch, Actions : lecture et écriture). " +
      "Il reste sur ce téléphone." +
      (has ? " Un jeton est enregistré : laisse vide pour l'effacer." : ""),
    "",
  );
  if (text === null) return;
  if (text.trim()) {
    localStorage.setItem(TOKEN, text.trim());
    alert("Jeton enregistré : le bouton ↻ lancera désormais un calcul.");
  } else if (has) {
    localStorage.removeItem(TOKEN);
    alert("Jeton effacé : le bouton ↻ relit seulement le dernier brief.");
  }
}

let pressTimer = null;
let longPress = false;
const btn = $("refresh");
btn.addEventListener("pointerdown", () => {
  longPress = false;
  pressTimer = setTimeout(() => {
    longPress = true;
    setToken();
  }, 700);
});
for (const ev of ["pointerup", "pointerleave", "pointercancel"]) {
  btn.addEventListener(ev, () => clearTimeout(pressTimer));
}
btn.addEventListener("contextmenu", (e) => e.preventDefault());
btn.addEventListener("click", () => {
  if (longPress) {
    longPress = false;
    return;
  }
  refresh();
});
document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && load());
if ("serviceWorker" in navigator && window.isSecureContext) {
  navigator.serviceWorker.register("sw.js").catch(() => {});
}
showTab(location.hash.slice(1));
load();
