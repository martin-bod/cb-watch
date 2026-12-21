// cb-watch — widget pour l'app Scriptable (iPhone, gratuite).
// 1. Copier ce fichier dans un nouveau script Scriptable.
// 2. Remplacer BRIEF_URL par l'adresse de votre brief.json publié.
// 3. Écran d'accueil → ajouter un widget Scriptable (taille moyenne) → choisir ce script.
const BRIEF_URL = "https://VOTRE-COMPTE.github.io/cb-watch/data/brief.json";
const APP_URL = BRIEF_URL.replace(/data\/brief\.json$/, "");
const SHOW = ["S&P 500", "Euro Stoxx 50", "VIX", "US 10 ans", "Bitcoin"];

const C = {
  bg: new Color("#0d1117"),
  text: new Color("#e6edf3"),
  muted: new Color("#8b949e"),
  up: new Color("#3fb950"),
  down: new Color("#f85149"),
  warn: new Color("#d29922"),
};

function change(m) {
  if (m.unit === "%") {
    const bp = m.change_bp;
    return bp == null ? ["", C.muted] : [`${bp > 0 ? "+" : ""}${bp.toFixed(0)} bp`, bp > 0 ? C.up : bp < 0 ? C.down : C.muted];
  }
  const p = m.change_pct;
  return p == null ? ["", C.muted] : [`${p > 0 ? "▲+" : p < 0 ? "▼" : ""}${p.toFixed(1)} %`, p > 0 ? C.up : p < 0 ? C.down : C.muted];
}

function value(m) {
  if (m.value == null) return "—";
  if (m.unit === "%") return `${m.value.toFixed(2)} %`;
  const d = m.decimals ?? 2;
  return m.value.toLocaleString("fr-FR", { minimumFractionDigits: Math.min(d, 2), maximumFractionDigits: Math.min(d, 2) });
}

async function build() {
  const w = new ListWidget();
  w.backgroundColor = C.bg;
  w.url = APP_URL;
  w.setPadding(10, 12, 10, 12);
  let b;
  try {
    b = await new Request(BRIEF_URL).loadJSON();
  } catch (e) {
    const t = w.addText("cb-watch : brief introuvable");
    t.textColor = C.muted;
    t.font = Font.systemFont(12);
    return w;
  }
  const head = w.addStack();
  const title = head.addText("cb-watch");
  title.font = Font.boldSystemFont(13);
  title.textColor = C.text;
  head.addSpacer();
  const when = head.addText(new Date(b.generated).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }));
  when.font = Font.systemFont(11);
  when.textColor = C.muted;
  w.addSpacer(4);

  const rows = (b.markets || []).filter((m) => SHOW.includes(m.name));
  const limit = config.widgetFamily === "small" ? 3 : 5;
  for (const m of rows.slice(0, limit)) {
    const s = w.addStack();
    const n = s.addText(m.name);
    n.font = Font.systemFont(12);
    n.textColor = C.text;
    s.addSpacer();
    const v = s.addText(value(m) + "  ");
    v.font = Font.mediumMonospacedSystemFont(12);
    v.textColor = C.text;
    const [txt, col] = change(m);
    const c = s.addText(txt);
    c.font = Font.mediumMonospacedSystemFont(12);
    c.textColor = col;
  }
  w.addSpacer();
  const alerts = b.alerts || [];
  const top = alerts.find((a) => a.level !== "info") || alerts[0];
  const a = w.addText(top ? `⚠︎ ${alerts.length} alerte(s) · ${top.title}` : "Rien à signaler");
  a.font = Font.systemFont(11);
  a.textColor = top ? C.warn : C.muted;
  a.lineLimit = 2;
  return w;
}

const widget = await build();
if (config.runsInWidget) Script.setWidget(widget);
else await widget.presentMedium();
Script.complete();
