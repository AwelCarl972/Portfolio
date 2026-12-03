/* Page Martinique — rendu uniquement : les chiffres viennent des requêtes SQL (martinique_queries.sql). */
(() => {
  const el = document.getElementById("page-data");
  if (!el) return;
  const P = JSON.parse(el.textContent);
  const css = (v) => getComputedStyle(document.body).getPropertyValue(v).trim();
  const fmt = (v, d = 0) => v == null ? "–" : Number(v).toLocaleString("fr-FR", { maximumFractionDigits: d, minimumFractionDigits: d }).replace(/ /g, " ");
  const mobile = () => innerWidth < 640;
  const charts = {}, pending = new Set();

  const TRANCHE = [() => css("--b1"), () => css("--b2"), () => css("--b4"), () => css("--b5")];
  // Une couleur par agglomération, dans l'ordre du domaine : Centre, Sud, Nord
  const INTERCO = [() => css("--s1"), () => css("--s2"), () => css("--s3")];
  const couleurInterco = (nom) => INTERCO[Math.max(0, P.intercos.indexOf(nom))]();
  document.querySelectorAll(".pastille[data-interco]").forEach(s => s.style.background = INTERCO[+s.dataset.interco]());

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

  function barresH(id, rows, label, valeur, couleur, unite, extra, grille = {}) {
    const r = [...rows].reverse();  // la plus grande valeur en haut
    dessiner(id, {
      ...base(), grid: { ...base().grid, top: 8, right: 64, ...grille },
      tooltip: { ...base().tooltip, trigger: "item", formatter: (p) => extra(r[p.dataIndex]) },
      xAxis: axe({ type: "value" }),
      yAxis: axe({ type: "category", data: r.map(label), axisLabel: { color: css("--text-secondary"), fontSize: 11, width: mobile() ? 120 : 190, overflow: "truncate" } }),
      series: [{ type: "bar", barMaxWidth: 18, data: r.map(x => ({ value: valeur(x), itemStyle: { color: couleur(x), borderRadius: [0, 3, 3, 0] } })),
        label: { show: true, position: "right", fontSize: 10, color: css("--text-secondary"), formatter: p => fmt(p.value, p.value < 10 ? 1 : 0) + unite } }],
    });
  }

  /* ---------------- Immobilier ---------------- */
  const communes = () => barresH("communes", P.mq_immo_communes, x => x.nom, x => x.prix_m2, x => couleurInterco(x.interco), " €",
    x => `<b>${x.nom}</b> · ${x.interco}<br>${fmt(x.prix_m2)} €/m² · bien médian ${fmt(x.prix_median / 1000)} k€<br>`
      + `${fmt(x.ventes)} ventes, ${fmt(x.part_appart_pct)} % d'appartements`
      + (x.evol_pct == null ? "" : `<br>Évolution : ${x.evol_pct > 0 ? "+" : ""}${fmt(x.evol_pct, 1)} %`));

  function annees() {
    const types = [["Appartement", css("--s1")], ["Maison", css("--s4")]];
    const ans = [...new Set(P.mq_immo_an.map(r => r.annee))];
    const cellule = (a, t) => P.mq_immo_an.find(r => r.annee === a && r.type_bien === t);
    dessiner("annees", {
      ...base(), grid: { ...base().grid, top: 34 },
      tooltip: { ...base().tooltip, trigger: "axis", formatter: (ps) => `<b>${ps[0].axisValue}</b><br>` + ps.map(p => {
        const c = cellule(+p.axisValue, p.seriesName);
        return `${p.marker}${p.seriesName} : ${fmt(p.value)} €/m² · ${fmt(c.ventes)} ventes, bien médian ${fmt(c.prix_median / 1000)} k€`; }).join("<br>") },
      xAxis: axe({ type: "category", data: ans, boundaryGap: false }),
      yAxis: axe({ type: "value", scale: true, axisLabel: { color: css("--muted"), fontSize: 11, formatter: v => fmt(v) } }),
      series: types.map(([t, c]) => ({ name: t, type: "line", color: c, symbolSize: 6, lineStyle: { width: 3 },
        data: ans.map(a => cellule(a, t)?.prix_m2 ?? null) })),
    });
  }

  function taille() {
    const cellule = (t, i) => P.mq_immo_taille.find(r => r.taille === t && r.interco === i);
    dessiner("taille", {
      ...base(),
      tooltip: { ...base().tooltip, trigger: "axis", axisPointer: { type: "shadow" },
        formatter: (ps) => `<b>${ps[0].axisValue}</b><br>` + ps.filter(p => p.value != null).map(p => { const c = cellule(ps[0].axisValue, p.seriesName);
          return `${p.marker}${p.seriesName} : ${fmt(p.value)} k€ · ${fmt(c.surface_mediane)} m², ${fmt(c.prix_m2)} €/m² (${fmt(c.ventes)} ventes)`; }).join("<br>") },
      xAxis: axe({ type: "category", data: P.pieces }),
      yAxis: axe({ type: "value", name: "k€" }),
      series: P.intercos.map((i, n) => ({ name: i, type: "bar", barMaxWidth: 26, color: INTERCO[n](),
        data: P.pieces.map(t => { const c = cellule(t, i); return c && c.ventes >= 10 ? Math.round(c.prix_median / 1000) : null; }) })),
    });
  }

  /* ---------------- Commande publique ---------------- */
  function parAn() {
    const ans = [...new Set(P.mq_par_an.map(r => r.annee))];
    const cellule = (a, t) => P.mq_par_an.find(r => r.annee === a && r.tranche === t);
    dessiner("par_an", {
      ...base(),
      tooltip: { ...base().tooltip, trigger: "axis", axisPointer: { type: "shadow" },
        formatter: (ps) => `<b>${ps[0].axisValue}</b><br>` + [...ps].reverse().map(p => { const c = cellule(+p.axisValue, p.seriesName);
          return `${p.marker}${p.seriesName} : ${fmt(p.value)} marchés${c ? ` · ${fmt(c.montant_m, 1)} M€` : ""}`; }).join("<br>")
          + `<br><b>Total : ${fmt(ps.reduce((s, p) => s + (p.value || 0), 0))} marchés</b>` },
      xAxis: axe({ type: "category", data: ans }),
      yAxis: axe({ type: "value", name: "marchés" }),
      series: P.tranches.map((t, i) => ({
        name: t, type: "bar", stack: "an", barMaxWidth: 46, color: TRANCHE[i](), emphasis: { focus: "series" },
        data: ans.map(a => cellule(a, t)?.marches ?? 0),
      })),
    });
  }

  function concurrence() {
    const r = P.mq_concurrence;
    const serie = (name, key, couleur) => ({ name, type: "bar", stack: "c", barMaxWidth: 34, color: couleur, data: r.map(x => x[key]),
      label: { show: !mobile(), formatter: p => p.value >= 8 ? fmt(p.value, 0) + " %" : "", color: "#fff", fontSize: 11 } });
    dessiner("concurrence", {
      ...base(), grid: { ...base().grid, right: 16 },
      tooltip: { ...base().tooltip, trigger: "axis", axisPointer: { type: "shadow" },
        formatter: (ps) => { const x = r[ps[0].dataIndex];
          return `<b>${x.tranche}</b> · ${fmt(x.marches)} marchés<br>` + ps.map(p => `${p.marker}${p.seriesName} : ${fmt(p.value, 1)} %`).join("<br>")
            + `<br>Médiane : ${fmt(x.offres_mediane, 1)} offres`; } },
      xAxis: axe({ type: "category", data: r.map(x => x.tranche), axisLabel: { color: css("--muted"), fontSize: 11, interval: 0,
        formatter: (v) => v.replace("Moins de ", "< ").replace("Plus de ", "> ").replace(" à ", " à\n") } }),
      yAxis: axe({ type: "value", max: 100, axisLabel: { color: css("--muted"), fontSize: 11, formatter: "{value} %" } }),
      series: [serie("Une seule offre", "une_offre_pct", css("--s2")), serie("2 ou 3 offres", "deux_trois_pct", css("--s4")),
               serie("4 offres ou plus", "quatre_plus_pct", css("--s3"))],
    });
  }

  const familles = () => barresH("familles", [...P.mq_familles].sort((a, b) => b.montant_m - a.montant_m), x => x.libelle, x => x.montant_m,
    x => x.libelle.startsWith("Non précisé") ? css("--muted") : css("--s1"), " M€",
    x => `<b>${x.libelle}</b><br>${fmt(x.marches)} marchés (${fmt(x.part_marches_pct, 1)} %)<br>${fmt(x.montant_m, 1)} M€ · marché médian ${fmt(x.median_k)} k€`);

  const acheteurs = () => barresH("acheteurs", P.mq_acheteurs_type, x => x.type_acheteur, x => x.montant_m,
    x => x.type_acheteur.startsWith("Autres") ? css("--muted") : css("--s4"), " M€",
    x => `<b>${x.type_acheteur}</b><br>${fmt(x.acheteurs)} acheteurs · ${fmt(x.marches)} marchés<br>${fmt(x.montant_m, 1)} M€ (${fmt(x.part_montant_pct, 1)} % du montant)`);

  /* ---------------- Entreprises ---------------- */
  function entreprises() {
    const cats = ["PME", "ETI", "GE", "Inconnue"].filter(c => P.mq_taille.some(r => r.categorie === c));
    const impl = [["Sur l'île", css("--s3")], ["Hors de l'île", css("--s2")], ["Inconnue", css("--muted")]];
    const cellule = (c, i) => P.mq_taille.find(r => r.categorie === c && r.implantation === i);
    const NOMS = { PME: "PME", ETI: "ETI (intermédiaires)", GE: "Grandes entreprises", Inconnue: "Taille inconnue" };
    dessiner("entreprises", {
      ...base(),
      tooltip: { ...base().tooltip, trigger: "axis", axisPointer: { type: "shadow" },
        formatter: (ps) => `<b>${ps[0].axisValue}</b><br>` + ps.filter(p => p.value).map(p => { const c = cellule(cats[p.dataIndex], p.seriesName);
          return `${p.marker}${p.seriesName} : ${fmt(p.value, 1)} % du montant<br>&nbsp;&nbsp;&nbsp;${fmt(c.entreprises)} entreprises, ${fmt(c.marches)} marchés`; }).join("<br>") },
      xAxis: axe({ type: "category", data: cats.map(c => NOMS[c]), axisLabel: { color: css("--muted"), fontSize: 11, interval: 0 } }),
      yAxis: axe({ type: "value", axisLabel: { color: css("--muted"), fontSize: 11, formatter: "{value} %" } }),
      series: impl.map(([i, couleur]) => ({ name: i, type: "bar", stack: "t", barMaxWidth: 60, color: couleur,
        data: cats.map(c => cellule(c, i)?.part_montant_pct ?? 0) })),
    });
  }

  const RENDU = { communes, annees, taille, par_an: parAn, concurrence, familles, acheteurs, entreprises };
  const toutDessiner = () => Object.values(RENDU).forEach(f => f());

  /* ---------------- Onglets (l'adresse garde l'onglet : /martinique#commande) ---------------- */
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
