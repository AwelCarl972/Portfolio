/* Page La Réunion – Martinique — rendu uniquement : les chiffres viennent des requêtes SQL (comparatif_queries.sql). */
(() => {
  const el = document.getElementById("page-data");
  if (!el) return;
  const P = JSON.parse(el.textContent);
  const css = (v) => getComputedStyle(document.body).getPropertyValue(v).trim();
  const fmt = (v, d = 0) => v == null ? "–" : Number(v).toLocaleString("fr-FR", { maximumFractionDigits: d, minimumFractionDigits: d }).replace(/ /g, " ");
  const mobile = () => innerWidth < 640;
  const charts = {}, pending = new Set();

  // Une couleur par île, la même que dans les duels de chiffres (classes .ile-mq et .ile-re)
  const COULEUR = { "Martinique": () => css("--s2"), "La Réunion": () => css("--s1") };
  const ILES = P.iles;

  const base = () => ({
    textStyle: { fontFamily: "system-ui, -apple-system, Segoe UI, sans-serif", color: css("--text-secondary") },
    grid: { left: 8, right: 24, top: mobile() ? 70 : 50, bottom: 8, containLabel: true },
    tooltip: { backgroundColor: css("--surface-1"), borderColor: css("--grid"), textStyle: { color: css("--text-primary"), fontSize: 12 }, confine: true },
    legend: { top: 0, left: 0, type: mobile() ? "scroll" : "plain", icon: "roundRect", itemWidth: 12, itemHeight: 8, textStyle: { color: css("--text-secondary") } },
  });
  const axe = (extra = {}) => ({
    axisLine: { lineStyle: { color: css("--axis") } }, axisTick: { show: false },
    axisLabel: { color: css("--muted"), fontSize: 11 }, splitLine: { lineStyle: { color: css("--grid") } },
    nameTextStyle: { color: css("--muted"), fontSize: 11 }, ...extra,
  });
  const pct = { color: css("--muted"), fontSize: 11, formatter: "{value} %" };

  function dessiner(id, option) {
    const zone = document.querySelector(`[data-chart="${id}"] .chart`);
    if (!zone.offsetWidth) { pending.add(id); return; }  // onglet caché : on dessinera à l'affichage
    charts[id]?.dispose();
    charts[id] = echarts.init(zone, null, { renderer: "svg" });
    charts[id].setOption(option);
  }

  /* ---------------- Boutons « Tableau » et « SQL » ---------------- */
  const BRUT = new Set(["annee", "rang", "ordre", "tranche_ordre"]);
  function tableau(name) {
    const rows = P[name] || [];
    const cols = Object.keys(rows[0] || {});
    const td = (r, k) => typeof r[k] === "number" ? `<td class="n">${BRUT.has(k) ? r[k] : fmt(r[k], 1)}</td>` : `<td>${r[k] ?? "–"}</td>`;
    return `<div class="tbl"><table><thead><tr>${cols.map(c => `<th>${c}</th>`).join("")}</tr></thead>
      <tbody>${rows.map(r => `<tr>${cols.map(c => td(r, c)).join("")}</tr>`).join("")}</tbody></table></div>`;
  }
  document.querySelectorAll(".card[data-sql]").forEach(card => {
    const name = card.dataset.sql, q = P.sql[name];
    if (!q) return;
    const box = document.createElement("div");
    box.className = "card-actions";
    const bouton = (label, cls, contenu) => {
      const b = document.createElement("button");
      b.className = "btn-sm"; b.textContent = label;
      b.onclick = () => {
        const open = card.querySelector("." + cls);
        if (open) { open.remove(); return; }
        const div = document.createElement("div");
        div.className = cls; div.innerHTML = contenu();
        card.appendChild(div);
        div.querySelectorAll("code.language-sql").forEach(c => { c.textContent = q.sql; hljs.highlightElement(c); });
      };
      box.appendChild(b);
    };
    if (card.dataset.chart && P[name]) bouton("Tableau", "tbl-box", () => tableau(name));
    bouton("SQL", "sql-box", () => `<p class="sub">${q.description}</p><pre class="code"><code class="language-sql"></code></pre>`);
    card.appendChild(box);
  });

  // Barres groupées : une catégorie par ligne de l'axe, une barre par île
  function groupes(id, categories, valeur, unite, opts = {}) {
    const horizontal = opts.horizontal;
    const catAxe = axe({ type: "category", data: categories, axisLabel: { color: css("--text-secondary"), fontSize: 11, interval: 0,
      ...(horizontal ? { width: mobile() ? 110 : 180, overflow: "truncate" } : { formatter: opts.etiquette || (v => v) }) } });
    const valAxe = axe({ type: "value", ...(opts.max ? { max: opts.max } : {}), axisLabel: unite === " %" ? pct : { color: css("--muted"), fontSize: 11 } });
    dessiner(id, {
      ...base(), grid: { ...base().grid, top: 34, right: horizontal ? 48 : 16 },
      tooltip: { ...base().tooltip, trigger: "axis", axisPointer: { type: "shadow" },
        formatter: (ps) => `<b>${ps[0].axisValue}</b><br>` + ps.map(p => `${p.marker}${p.seriesName} : ${fmt(p.value, opts.decimales ?? 1)}${unite}${opts.detail ? opts.detail(p.seriesName, ps[0].axisValue) : ""}`).join("<br>") },
      xAxis: horizontal ? valAxe : catAxe, yAxis: horizontal ? { ...catAxe, inverse: true } : valAxe,
      series: ILES.map(ile => ({ name: ile, type: "bar", barMaxWidth: horizontal ? 12 : 26, color: COULEUR[ile](),
        itemStyle: { borderRadius: horizontal ? [0, 3, 3, 0] : [3, 3, 0, 0] },
        data: categories.map(c => valeur(ile, c)),
        label: { show: !!opts.etiquettes, position: horizontal ? "right" : "top", fontSize: 10, color: css("--text-secondary"),
          formatter: p => p.value == null ? "" : fmt(p.value, opts.decimales ?? 0) + unite } })),
    });
  }

  /* ---------------- Immobilier ---------------- */
  function annees() {
    const ans = [...new Set(P.cp_immo_an.map(r => r.annee))];
    const series = [];
    ILES.forEach(ile => ["Appartement", "Maison"].forEach(t => series.push({
      name: `${ile} · ${t === "Maison" ? "maisons" : "appartements"}`, type: "line", color: COULEUR[ile](), symbolSize: 6,
      lineStyle: { width: 3, type: t === "Maison" ? "dashed" : "solid" },
      data: ans.map(a => P.cp_immo_an.find(r => r.ile === ile && r.type_bien === t && r.annee === a)?.prix_m2 ?? null),
    })));
    dessiner("annees", {
      ...base(),
      tooltip: { ...base().tooltip, trigger: "axis", formatter: (ps) => `<b>${ps[0].axisValue}</b><br>` + ps.map(p => `${p.marker}${p.seriesName} : ${fmt(p.value)} €/m²`).join("<br>") },
      xAxis: axe({ type: "category", data: ans, boundaryGap: false }),
      yAxis: axe({ type: "value", scale: true, axisLabel: { color: css("--muted"), fontSize: 11, formatter: v => fmt(v) + " €" } }),
      series,
    });
  }

  function zones() {
    const r = P.cp_zones;  // déjà triées par île puis par prix
    dessiner("zones", {
      ...base(), grid: { ...base().grid, top: 8, right: 56 },
      tooltip: { ...base().tooltip, trigger: "item", formatter: (p) => { const x = r[p.dataIndex];
        return `<b>${x.zone}</b> · ${x.ile}<br>${fmt(x.prix_m2)} €/m² · ${fmt(x.ventes)} ventes`; } },
      xAxis: axe({ type: "value", axisLabel: { color: css("--muted"), fontSize: 11, formatter: v => fmt(v) } }),
      yAxis: axe({ type: "category", inverse: true, data: r.map(x => x.ile === "La Réunion" ? `${x.zone} (Réunion)` : x.zone),
        axisLabel: { color: css("--text-secondary"), fontSize: 11 } }),
      series: [{ type: "bar", barMaxWidth: 18, data: r.map(x => ({ value: x.prix_m2, itemStyle: { color: COULEUR[x.ile](), borderRadius: [0, 3, 3, 0] } })),
        label: { show: true, position: "right", fontSize: 10, color: css("--text-secondary"), formatter: p => fmt(p.value) + " €" } }],
    });
  }

  function communes() {
    const r = P.cp_communes.slice(0, 20);
    dessiner("communes", {
      ...base(), grid: { ...base().grid, top: 30, right: 56 },
      legend: { ...base().legend, data: ILES },
      tooltip: { ...base().tooltip, trigger: "item", formatter: (p) => { const x = r[p.dataIndex];
        return `<b>${x.rang}. ${x.nom}</b> · ${x.ile}<br>${fmt(x.prix_m2)} €/m² · bien médian ${fmt(x.prix_median / 1000)} k€<br>${fmt(x.ventes)} ventes`; } },
      xAxis: axe({ type: "value", axisLabel: { color: css("--muted"), fontSize: 11, formatter: v => fmt(v) } }),
      yAxis: axe({ type: "category", inverse: true, data: r.map(x => x.nom), axisLabel: { color: css("--text-secondary"), fontSize: 11 } }),
      series: [
        { type: "bar", barMaxWidth: 16, data: r.map(x => ({ value: x.prix_m2, itemStyle: { color: COULEUR[x.ile](), borderRadius: [0, 3, 3, 0] } })),
          label: { show: true, position: "right", fontSize: 10, color: css("--text-secondary"), formatter: p => fmt(p.value) + " €" } },
        // séries vides : elles ne servent qu'à la légende des couleurs
        ...ILES.map(ile => ({ name: ile, type: "bar", color: COULEUR[ile](), data: [] })),
      ],
    });
  }

  const taille = () => groupes("taille", P.pieces,
    (ile, t) => { const x = P.cp_taille.find(r => r.ile === ile && r.taille === t); return x ? Math.round(x.prix_median / 1000) : null; },
    " k€", { decimales: 0, etiquettes: true, detail: (ile, t) => { const x = P.cp_taille.find(r => r.ile === ile && r.taille === t);
      return x ? ` · ${fmt(x.surface_mediane)} m², ${fmt(x.prix_m2)} €/m² (${fmt(x.ventes)} ventes)` : ""; } });

  /* ---------------- Louer ---------------- */
  const SEG = Object.fromEntries(P.segments.map(s => [`${s.libelle} (${s.surface} m²)`, s.code]));
  const loyers = () => groupes("loyers", Object.keys(SEG),
    (ile, s) => P.cp_loyers.find(r => r.ile === ile && r.segment === SEG[s])?.loyer_m2 ?? null, " €/m²",
    { etiquettes: true, decimales: 1, etiquette: v => v.replace(" (", "\n("),
      detail: (ile, s) => { const x = P.cp_loyers.find(r => r.ile === ile && r.segment === SEG[s]);
        return x ? ` · ${fmt(x.loyer_mois)} € par mois<br>&nbsp;&nbsp;de ${fmt(x.min_m2, 1)} (${x.min_nom}) à ${fmt(x.max_m2, 1)} (${x.max_nom})` : ""; } });

  // Barres horizontales colorées par île : une ligne par zone ou par commune
  function rendement(id, r, nom) {
    dessiner(id, {
      ...base(), grid: { ...base().grid, top: 30, right: 56 },
      legend: { ...base().legend, data: ILES },
      tooltip: { ...base().tooltip, trigger: "item", formatter: (p) => { const x = r[p.dataIndex]; if (!x) return "";
        return `<b>${nom(x)}</b> · ${x.ile}<br>Rendement brut ${fmt(x.rendement_pct, 1)} %<br>loyer ${fmt(x.loyer_m2, 1)} €/m² par mois`
          + ` · achat ${fmt(x.prix_m2)} €/m² (${fmt(x.ventes)} ventes)${x.maille ? "<br>loyer estimé avec les communes voisines" : ""}`; } },
      xAxis: axe({ type: "value", axisLabel: pct }),
      yAxis: axe({ type: "category", inverse: true, data: r.map(nom), axisLabel: { color: css("--text-secondary"), fontSize: 11 } }),
      series: [
        { type: "bar", barMaxWidth: 16, data: r.map(x => ({ value: x.rendement_pct, itemStyle: { color: COULEUR[x.ile](), borderRadius: [0, 3, 3, 0] } })),
          label: { show: true, position: "right", fontSize: 10, color: css("--text-secondary"), formatter: p => fmt(p.value, 1) + " %" } },
        ...ILES.map(ile => ({ name: ile, type: "bar", color: COULEUR[ile](), data: [] })),
      ],
    });
  }
  const rendement_zones = () => rendement("rendement_zones", [...P.cp_loyers_zones].sort((a, b) => b.rendement_pct - a.rendement_pct),
    x => x.ile === "La Réunion" ? `${x.zone} (Réunion)` : x.zone);
  const rendement_communes = () => rendement("rendement_communes", P.cp_loyers_communes.slice(0, 20), x => x.nom);

  /* ---------------- Électricité ---------------- */
  function electricite() {
    if (!P.en_iles_part) return;
    const ans = [...new Set(P.en_iles_part.map(r => r.annee))];
    dessiner("electricite", {
      ...base(),
      tooltip: { ...base().tooltip, trigger: "axis", formatter: (ps) => `<b>${ps[0].axisValue}</b><br>` + ps.map(p => `${p.marker}${p.seriesName} : ${fmt(p.value, 1)} %`).join("<br>") },
      xAxis: axe({ type: "category", data: ans, boundaryGap: false }),
      yAxis: axe({ type: "value", max: 100, axisLabel: pct }),
      series: ILES.map(ile => ({ name: ile, type: "line", color: COULEUR[ile](), symbolSize: 7, lineStyle: { width: 3 },
        data: ans.map(a => P.en_iles_part.find(r => r.ile === ile && r.annee === a)?.part_enr ?? null),
        endLabel: { show: true, formatter: p => fmt(p.value, 0) + " %", color: css("--text-secondary"), fontSize: 11 } })),
      grid: { ...base().grid, right: 48 },
    });
  }

  /* ---------------- Commande publique ---------------- */
  const concurrence = () => groupes("concurrence", P.tranches,
    (ile, t) => P.cp_concurrence.find(r => r.ile === ile && r.tranche === t)?.une_offre_pct ?? null, " %",
    { etiquettes: true, etiquette: v => v.replace("Moins de ", "< ").replace("Plus de ", "> ").replace(" à ", " à\n"),
      detail: (ile, t) => { const x = P.cp_concurrence.find(r => r.ile === ile && r.tranche === t); return x ? ` (${fmt(x.marches)} marchés)` : ""; } });

  function acheteurs() {
    const types = [...new Set(P.cp_acheteurs.map(r => r.type_acheteur))]
      .sort((a, b) => Math.max(...P.cp_acheteurs.filter(r => r.type_acheteur === b).map(r => r.part_montant_pct))
                    - Math.max(...P.cp_acheteurs.filter(r => r.type_acheteur === a).map(r => r.part_montant_pct)));
    groupes("acheteurs", types, (ile, t) => P.cp_acheteurs.find(r => r.ile === ile && r.type_acheteur === t)?.part_montant_pct ?? 0, " %",
      { horizontal: true, etiquettes: true });
  }

  const familles = () => groupes("familles", P.familles,
    (ile, f) => P.cp_familles.find(r => r.ile === ile && r.libelle === f)?.part_montant_pct ?? 0, " %",
    { etiquettes: !mobile(), etiquette: v => v.replace(", ", ",\n") });

  const RENDU = { annees, zones, communes, taille, loyers, rendement_zones, rendement_communes, electricite, concurrence, acheteurs, familles };
  const toutDessiner = () => Object.values(RENDU).forEach(f => f());

  /* ---------------- Onglets (l'adresse garde l'onglet : /reunion-martinique#commande) ---------------- */
  function onglet(nom) {
    if (!document.getElementById("tab-" + nom)) nom = "immobilier";
    document.querySelectorAll(".tab").forEach(t => t.setAttribute("aria-selected", t.dataset.tab === nom));
    document.querySelectorAll("[role=tabpanel]").forEach(p => p.hidden = p.id !== "tab-" + nom);
    history.replaceState(null, "", "#" + nom);
    [...pending].forEach(id => { pending.delete(id); RENDU[id](); });
    Object.values(charts).forEach(c => c.resize());
  }
  document.querySelectorAll(".tab").forEach(t => t.onclick = () => onglet(t.dataset.tab));
  addEventListener("hashchange", () => onglet(location.hash.slice(1)));
  onglet(location.hash.slice(1) || "immobilier");
  if (document.readyState === "complete") toutDessiner(); else addEventListener("load", toutDessiner);
  hljs.highlightAll();
  addEventListener("resize", () => Object.values(charts).forEach(c => c.resize()));
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { pending.clear(); toutDessiner(); });
})();
