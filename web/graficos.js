"use strict";
/* Gráficos em SVG, sem biblioteca. Rótulos sempre por textContent. */
const SVG = "http://www.w3.org/2000/svg";
function s(tag, at = {}, ...f) { const e = document.createElementNS(SVG, tag); for (const k in at) e.setAttribute(k, at[k]); e.append(...f); return e; }
function h(tag, at = {}, ...f) {
  const e = document.createElement(tag);
  for (const k in at) { const v = at[k]; if (v == null || v === false) continue; if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (k in e && k !== "list" && k !== "form") e[k] = v; else e.setAttribute(k, v); }
  e.append(...f.flat(9).filter(x => x != null && x !== false)); return e;
}
function escala(a, b, n = 5) {
  if (a === b) { a -= 1; b += 1; }
  const p = (b - a) / n, m = 10 ** Math.floor(Math.log10(p)), q = [1, 2, 2.5, 5, 10].find(x => x * m >= p) * m;
  const out = []; for (let v = Math.ceil(a / q - 1e-9) * q; v <= b + q * 1e-6; v += q) out.push(+v.toFixed(10)); return out;
}
const dataCurta = t => new Date(t).toLocaleDateString("pt-BR", { timeZone: "UTC", month: "short", year: "numeric" });
const dataLonga = t => new Date(t).toLocaleDateString("pt-BR", { timeZone: "UTC" });

/* series: [{nome, cor, pts:[[ms, y]], pontos?}] */
function linhas(series, { fmt, fmtEixo = fmt, alt = 300, pontos = false, titulo = "", larg = 1000 }) {
  if (innerWidth < 860) larg = 480;
  const L = larg, mt = 12, mb = 28, ml = L < 700 ? 66 : 74, rot = series.length <= 4 && L > 700, mr = rot ? 190 : 16;
  const xs = series.flatMap(q => q.pts.map(p => p[0])), ys = series.flatMap(q => q.pts.map(p => p[1]));
  const x0 = Math.min(...xs), x1 = Math.max(...xs); let y0 = Math.min(...ys), y1 = Math.max(...ys);
  const fol = (y1 - y0 || Math.abs(y1) || 1) * .05; y0 -= fol; y1 += fol;
  const X = v => ml + (v - x0) / (x1 - x0 || 1) * (L - ml - mr), Y = v => alt - mb - (v - y0) / (y1 - y0) * (alt - mt - mb);
  const g = s("svg", { viewBox: `0 0 ${L} ${alt}`, role: "img", "aria-label": titulo });
  for (const v of escala(y0, y1)) { if (v < y0 || v > y1) continue; g.append(s("line", { x1: ml, x2: L - mr, y1: Y(v), y2: Y(v), stroke: "var(--linha2)" })); const t = s("text", { x: ml - 9, y: Y(v) + 4, "text-anchor": "end" }); t.textContent = fmtEixo(v); g.append(t); }
  const n = L < 700 ? 3 : 5; for (let i = 0; i <= n; i++) { const v = x0 + (x1 - x0) * i / n, t = s("text", { x: X(v), y: alt - 7, "text-anchor": i === 0 ? "start" : i === n ? "end" : "middle" }); t.textContent = dataCurta(v); g.append(t); }
  const fins = [];
  for (const q of series) {
    g.append(s("path", { d: q.pts.map((p, i) => (i ? "L" : "M") + X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1)).join(""), fill: "none", stroke: q.cor, "stroke-width": 2, "stroke-linejoin": "round" }));
    if (pontos) for (const p of q.pts) g.append(s("circle", { cx: X(p[0]), cy: Y(p[1]), r: 4, fill: q.cor, stroke: "var(--sup)", "stroke-width": 2 }));
    fins.push({ q, y: Y(q.pts.at(-1)[1]) });
  }
  if (rot) { fins.sort((a, b) => a.y - b.y); for (let i = 1; i < fins.length; i++) fins[i].y = Math.max(fins[i].y, fins[i - 1].y + 16); const sobra = fins.at(-1).y - (alt - mb); if (sobra > 0) for (const f of fins) f.y -= sobra;
    for (const f of fins) { const t = s("text", { x: L - mr + 10, y: f.y + 4, class: "rot" }); t.textContent = f.q.nome.length > 27 ? f.q.nome.slice(0, 26) + "…" : f.q.nome; g.append(t); } }
  const mira = s("line", { y1: mt, y2: alt - mb, stroke: "var(--tinta2)", "stroke-width": 1, visibility: "hidden" }), bol = series.map(q => s("circle", { r: 4.5, fill: q.cor, stroke: "var(--sup)", "stroke-width": 2, visibility: "hidden" }));
  const alvo = s("rect", { x: ml, y: 0, width: L - ml - mr, height: alt, fill: "transparent", tabindex: 0, "aria-label": "Leia os valores com as setas" });
  g.append(mira, ...bol, alvo);
  const dica = h("div", { className: "dica", hidden: true }), cx = h("div", { className: "graf" }, g, dica);
  const todos = [...new Set(xs)].sort((a, b) => a - b); let at = todos.length - 1;
  const perto = (arr, v) => arr.reduce((m, p) => Math.abs(p[0] - v) < Math.abs(m[0] - v) ? p : m);
  function mostra(v) {
    const x = todos.reduce((m, p) => Math.abs(p - v) < Math.abs(m - v) ? p : m); at = todos.indexOf(x);
    mira.setAttribute("x1", X(x)); mira.setAttribute("x2", X(x)); mira.setAttribute("visibility", "visible");
    const ls = series.map((q, i) => { const p = perto(q.pts, x), longe = Math.abs(p[0] - x) > (x1 - x0) / 25; bol[i].setAttribute("visibility", longe ? "hidden" : "visible"); bol[i].setAttribute("cx", X(p[0])); bol[i].setAttribute("cy", Y(p[1])); return longe ? null : [p[1], q]; }).filter(Boolean).sort((a, b) => b[0] - a[0]);
    dica.replaceChildren(h("span", { className: "peq" }, dataLonga(x)), ...ls.map(([v, q]) => h("div", {}, h("i", { style: `background:${q.cor}` }), h("b", {}, fmt(v)), h("span", { className: "peq" }, q.nome))));
    dica.hidden = false; const r = cx.getBoundingClientRect(), px = X(x) / L * r.width; dica.style.left = (px > r.width * .55 ? px - dica.offsetWidth - 14 : px + 14) + "px"; dica.style.top = "8px";
  }
  const some = () => { dica.hidden = true; mira.setAttribute("visibility", "hidden"); bol.forEach(b => b.setAttribute("visibility", "hidden")); };
  alvo.addEventListener("pointermove", e => { const r = g.getBoundingClientRect(); mostra(x0 + ((e.clientX - r.left) / r.width * L - ml) / (L - ml - mr) * (x1 - x0)); });
  alvo.addEventListener("pointerleave", some); alvo.addEventListener("blur", some); alvo.addEventListener("focus", () => mostra(todos[at]));
  alvo.addEventListener("keydown", e => { if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); mostra(todos[Math.max(0, Math.min(todos.length - 1, at + (e.key === "ArrowLeft" ? -1 : 1)))]); } });
  const leg = series.length > 1 ? h("div", { className: "leg" }, series.map(q => h("span", {}, h("i", { style: `background:${q.cor}` }), q.nome))) : null;
  return h("div", {}, leg, cx);
}
function mini(pts) {
  if (!pts || pts.length < 3) return null; const y = pts.map(p => p[1]), a = Math.min(...y), b = Math.max(...y);
  const g = s("svg", { viewBox: "0 0 180 30", preserveAspectRatio: "none", "aria-hidden": "true" });
  g.append(s("path", { d: y.map((v, i) => (i ? "L" : "M") + (i / (y.length - 1) * 180).toFixed(1) + " " + (27 - (v - a) / (b - a || 1) * 24).toFixed(1)).join(""), fill: "none", stroke: "var(--s1)", "stroke-width": 1.6, "vector-effect": "non-scaling-stroke" })); return g;
}
/* faixas p5–p95 com mediana */
function faixas(itens, { fmt, refs = [] }) {
  const est = innerWidth < 860, L = est ? 480 : 1000, ml = est ? 150 : 250, mr = 30, corta = est ? 20 : 34, al = 36, alt = itens.length * al + 46, v = itens.flatMap(i => [i.p5, i.p95]).concat(refs.map(r => r.v));
  let a = Math.min(...v), b = Math.max(...v); const f = (b - a) * .04 || 1; a -= f; b += f; const X = x => ml + (x - a) / (b - a) * (L - ml - mr);
  const g = s("svg", { viewBox: `0 0 ${L} ${alt}`, role: "img", "aria-label": "Faixa de resultados por investimento" });
  for (const t of escala(a, b, est ? 3 : 5)) { if (t < a || t > b) continue; g.append(s("line", { x1: X(t), x2: X(t), y1: 18, y2: alt - 26, stroke: "var(--linha2)" })); const q = s("text", { x: X(t), y: alt - 8, "text-anchor": "middle" }); q.textContent = fmt(t); g.append(q); }
  refs.forEach((r, i) => { g.append(s("line", { x1: X(r.v), x2: X(r.v), y1: 18, y2: alt - 26, stroke: "var(--tinta2)", "stroke-dasharray": "4 4" })); const q = s("text", { x: X(r.v) + (i ? -5 : 5), y: 12, "text-anchor": i ? "end" : "start" }); q.textContent = r.nome; g.append(q); });
  const dica = h("div", { className: "dica", hidden: true }), cx = h("div", { className: "graf" }, g, dica);
  itens.forEach((i, k) => {
    const y = 18 + k * al + al / 2, t = s("text", { x: ml - 12, y: y + 4, "text-anchor": "end", class: "rot" }); t.textContent = i.nome.length > corta ? i.nome.slice(0, corta - 1) + "…" : i.nome;
    const alvo = s("rect", { x: 0, y: y - al / 2, width: L, height: al, fill: "transparent", tabindex: 0, "aria-label": `${i.nome}: típico ${fmt(i.p50)}, de ${fmt(i.p5)} a ${fmt(i.p95)}` });
    g.append(t, s("line", { x1: X(i.p5), x2: X(i.p95), y1: y, y2: y, stroke: "var(--s1)", "stroke-width": 3, "stroke-linecap": "round", opacity: .45 }), s("rect", { x: X(i.p25), y: y - 6, width: Math.max(2, X(i.p75) - X(i.p25)), height: 12, rx: 3, fill: "var(--s1)" }), s("circle", { cx: X(i.p50), cy: y, r: 5.5, fill: "var(--sup)", stroke: "var(--s1)", "stroke-width": 2.5 }), alvo);
    const ver = () => { dica.replaceChildren(h("span", { className: "peq" }, i.nome), ...[["cenário bom (95%)", i.p95], ["típico", i.p50], ["cenário ruim (5%)", i.p5]].map(([n, x]) => h("div", {}, h("b", {}, fmt(x)), h("span", { className: "peq" }, n)))); dica.hidden = false; const r = cx.getBoundingClientRect(); dica.style.left = Math.min(r.width - dica.offsetWidth - 6, X(i.p50) / L * r.width + 14) + "px"; dica.style.top = Math.max(0, y / alt * g.getBoundingClientRect().height - 88) + "px"; };
    alvo.addEventListener("pointerenter", ver); alvo.addEventListener("focus", ver); alvo.addEventListener("pointerleave", () => dica.hidden = true); alvo.addEventListener("blur", () => dica.hidden = true);
  });
  return cx;
}
