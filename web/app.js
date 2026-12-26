"use strict";
const $ = q => document.querySelector(q), tela = $("#tela"), janela = $("#janela");
const nf = (n, d = 2) => n.toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d }).replace("-", "−");
const brl = n => n == null ? "sem dado" : (n < 0 ? "−" : "") + "R$ " + nf(Math.abs(n), Math.abs(n) >= 100000 ? 0 : 2);
const brl0 = n => (n < 0 ? "−" : "") + "R$ " + nf(Math.abs(n), 0);
const pct = (n, d = 2) => n == null ? "–" : (n < 0 ? "−" : "") + nf(Math.abs(n * 100), d) + "%";
const dia = t => t ? /^\d{4}-/.test(t) ? t.slice(0, 10).split("-").reverse().join("/") : t : "";
const lerNum = v => { v = String(v).trim().replace(/[R$%\s]/g, ""); if (v === "") return null; if (v.includes(",")) v = v.replace(/\./g, "").replace(",", "."); else if (/^\d{1,3}(\.\d{3})+$/.test(v)) v = v.replace(/\./g, ""); return Number(v.replace("−", "-")); };
const ms = d => Date.parse(d);
const cor = i => `var(--s${i % 8 + 1})`;
const guarda = { ler(k, p) { try { return JSON.parse(localStorage.getItem("il:" + k)) ?? p; } catch { return p; } }, gravar(k, v) { try { localStorage.setItem("il:" + k, JSON.stringify(v)); } catch { } } };

/* troca o conteúdo ignorando false, null e undefined */
const poe = (el, ...f) => el.replaceChildren(...f.flat(9).filter(x => x != null && x !== false));
let cat, ofertas = [], buscandoMercado = false;
let pr = guarda.ler("premissas", { valor: 10000, meses: 24, modo: "focus", choque: 0, selic_final: .11, anos_ate: 2, ipca: .045, choque_saida: 0, reinv: 1 });

async function api(u, corpo) {
  if (window.PONTE) return PONTE(u, corpo);
  let r; try { r = await fetch(u, corpo ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) } : {}); } catch { throw new Error("O servidor local não respondeu. Confira se a janela do run.py continua aberta."); }
  const j = await r.json(); if (!r.ok) throw new Error(j.erro || "Falha na consulta."); return j;
}
const erro = e => h("div", { className: "aviso erro", role: "alert" }, e.message);
/* troca o conteúdo só quando a resposta chega; ignora respostas atrasadas */
async function carrega(alvo, f) {
  const n = alvo._n = (alvo._n || 0) + 1; alvo.classList.add("carregando"); if (!alvo.childNodes.length) alvo.append(h("p", { className: "sub" }, window.PONTE ? "Calculando…" : "Buscando dados… A primeira vez pode levar até um minuto."));
  try { const x = await f(); if (alvo._n === n) poe(alvo, ...[x].flat(9).filter(Boolean)); } catch (e) { if (alvo._n === n) poe(alvo, erro(e)); }
  if (alvo._n === n) alvo.classList.remove("carregando");
}
const semente = l => l?.length ? h("div", { className: "aviso" }, "Sem resposta de parte das fontes: algumas taxas são as gravadas em 26/12/2026, não as de hoje. Abra o Painel para ver o que falhou.") : null;
function campo(rot, valor, muda, o = {}) {
  const i = h("input", { type: o.tipo || "text", inputMode: o.tipo ? null : "decimal", className: o.tipo ? "" : "n " + (o.cl || ""), value: valor ?? "", placeholder: o.dica || "" });
  i.addEventListener("change", () => { if (o.tipo) return muda(i.value); const v = lerNum(i.value); if (v !== null && !Number.isFinite(v)) { i.setCustomValidity("Digite um número, como 12,5"); i.reportValidity(); return; } i.setCustomValidity(""); muda(v); });
  if (o.vivo) i.addEventListener("input", () => { if (o.tipo) return muda(i.value); const v = lerNum(i.value); if (v === null || Number.isFinite(v)) muda(v); });
  return h("label", { className: "c" }, rot, i);
}
const escolha = (rot, ops, v, muda) => h("label", { className: "c" }, rot, h("select", { onchange: e => muda(e.target.value) }, ops.map(([a, b]) => h("option", { value: a, selected: a === v }, b))));
/* botão "?" que explica um termo */
const TERMOS = {
  cdi: ["CDI", "Taxa que os bancos cobram entre si, quase igual à Selic. É a régua da renda fixa: um CDB de 100% do CDI rende exatamente isso, antes do imposto."],
  cdb: ["Equivale a um CDB de", "Quanto um CDB comum, que paga imposto, precisaria render para deixar o mesmo dinheiro na sua mão. Serve para comparar papéis diferentes com um número só: quanto maior, melhor."],
  liquido: ["Líquido", "O que sobra para você depois de IR, IOF e custódia."],
  risco: ["Alerta", "Resume o que pode dar errado: banco com números fracos, valor acima da garantia, venda antes da hora. Clique na linha para ler."],
  fgc: ["FGC", "Fundo que devolve até R$ 250 mil por CPF em cada banco se ele quebrar, somando os juros. Cobre CDB, RDB, LCI, LCA e poupança."],
  basileia: ["Índice de Basileia", "Quanto capital próprio o banco tem para cada R$ 100 que arrisca. A referência é 10,5%. Quanto maior, mais folga."],
  tipica: ["Taxa típica", "A do meio: metade dos papéis pagou menos, metade pagou mais. Embaixo, a menor e a maior."],
  emissor: ["Emissor", "O banco que fica com o seu dinheiro e tem de devolver. Pode ser diferente de onde você compra."],
  sharpe: ["Sharpe", "Quanto rendeu acima do CDI para cada ponto de sobe e desce. Acima de 0,5 já é bom; negativo quer dizer que não valeu o risco."],
  vol: ["Sobe e desce", "Tamanho típico da oscilação em um ano. Um valor de 20% quer dizer que um ano 20 pontos melhor ou pior que o normal é comum."],
  queda: ["Pior queda", "A maior perda entre um pico e o fundo seguinte, no período."],
  posicao: ["Taxa hoje", "Em quantos dias dos últimos 5 anos este título pagou menos do que hoje. 80% quer dizer que hoje paga mais do que em 8 de cada 10 dias."],
  sens: ["Se os juros subirem 1 ponto", "Quanto o preço cai na hora. Só importa se você vender antes do vencimento."],
  cauda: ["5% piores", "Média dos casos em que tudo deu errado: calote, bolsa em queda, juros ruins."],
  regua: ["Ganha de um CDB comum", "Em quantas simulações rendeu mais que um CDB de 100% do CDI, já sem imposto."],
  real: ["Acima da inflação", "Ganho de poder de compra. É o que importa em prazo longo."],
  focus: ["Focus", "Pesquisa semanal do Banco Central com mais de 100 instituições. É a opinião delas, e costuma errar em prazo longo."],
  custodia: ["Custódia", "Taxa de 0,20% ao ano que a B3 cobra para guardar títulos do Tesouro."],
};
const balao = document.body.appendChild(h("div", { className: "balao", id: "balao", popover: "auto" }));
const aj = k => h("button", { type: "button", className: "aj", "aria-label": "O que é " + TERMOS[k][0], onclick: e => { e.stopPropagation(); poe(balao, h("b", {}, TERMOS[k][0]), h("p", {}, TERMOS[k][1])); balao.showPopover(); const r = e.target.getBoundingClientRect(); balao.style.left = Math.max(8, Math.min(innerWidth - balao.offsetWidth - 8, r.left - 20)) + "px"; balao.style.top = (r.bottom + balao.offsetHeight + 10 > innerHeight ? r.top - balao.offsetHeight - 6 : r.bottom + 6) + "px"; } }, "?");
/* tabela ordenável. cols: {n, v: linha => valor, f: linha => célula, t: texto à esquerda, aj, cresce} ; est guarda {ord, dir, n} */
function tabelaOrd(est, cols, linhas, { max = 40, clica, rotulo } = {}) {
  const c = h("div"); est.n ??= max;
  const pinta = () => {
    const i = Math.max(0, cols.findIndex(k => k.n === est.ord)), k = cols[i], ls = [...linhas];
    if (k.v) ls.sort((a, b) => { const x = k.v(a), y = k.v(b); if (x == null || y == null) return (x == null) - (y == null); return (typeof x === "string" ? x.localeCompare(y, "pt-BR") : x - y) * est.dir; });
    poe(c, h("div", { className: "rol" }, h("table", { className: clica ? "clica" : "" }, h("thead", {}, h("tr", {}, cols.map(k => h("th", { className: k.t ? "t" : "", scope: "col", "aria-sort": k.n === est.ord ? est.dir > 0 ? "ascending" : "descending" : null },
      k.v ? h("button", { type: "button", className: "ordena", onclick: () => { if (est.ord === k.n) est.dir *= -1; else { est.ord = k.n; est.dir = k.t || k.cresce ? 1 : -1; } pinta(); } }, k.n, h("i", { "aria-hidden": "true" }, k.n === est.ord ? est.dir > 0 ? "▲" : "▼" : "↕")) : k.n, k.aj && aj(k.aj))))),
      h("tbody", {}, ls.slice(0, est.n).map(l => h("tr", clica ? { tabIndex: 0, onclick: e => { if (!e.target.closest("button,a,input")) clica(l); }, onkeydown: e => { if (e.key === "Enter" && e.target.tagName === "TR") clica(l); } } : {}, cols.map(k => h("td", { className: k.t ? "t" : "" }, k.f(l)))))))),
      ls.length > est.n && h("p", { style: "margin-top:10px" }, h("button", { type: "button", onclick: () => { est.n += 60; pinta(); } }, `Mostrar mais (${ls.length - est.n} ${rotulo || "restantes"})`)));
  };
  pinta(); return c;
}
const segmento = (ops, v, muda, rot) => { const c = h("div", { className: "seg", role: "group", "aria-label": rot }); const p = v => poe(c, ops.map(([k, n]) => h("button", { type: "button", "aria-pressed": String(k === v), onclick: () => { p(k); muda(k); } }, n))); p(v); return c; };
const tabela = (cab, linhas) => h("div", { className: "rol" }, h("table", {}, h("thead", {}, h("tr", {}, cab.map(c => h("th", { className: c.t ? "t" : "", scope: "col" }, c.n ?? c)))), h("tbody", {}, linhas.map(l => h("tr", {}, l.map((c, i) => h("td", { className: cab[i].t ? "t" : "" }, c)))))));
const sel = (n, t) => h("span", { className: "sel " + n }, t);
const cenarioDe = () => ({ modo: pr.modo, choque: pr.choque, selic_final: pr.selic_final, anos_ate: pr.anos_ate, ipca: pr.ipca });

/* ---------- lista de ofertas ---------- */
const vencDe = (tipo, meses) => { const alvo = Date.now() + meses * 2.63e9; return cat.tesouro.filter(t => t.tipo === tipo).sort((a, b) => Math.abs(ms(a.venc) - alvo) - Math.abs(ms(b.venc) - alvo))[0]; };
const novoId = () => Math.random().toString(36).slice(2, 9);
const doTesouro = t => ({ id: novoId(), nome: `${t.tipo} ${t.venc.slice(0, 4)}`, tipo: "TESOURO", indexador: t.indexador, taxa: t.taxa_compra / 100, vencimento: t.venc, spread_saida: Math.max(0, (t.taxa_venda - t.taxa_compra) / 100), ativo: true });
const tesouroPadrao = () => ["Tesouro Selic", "Tesouro Prefixado", "Tesouro IPCA+"].map(t => vencDe(t, 36)).filter(Boolean).map(doTesouro);
const inicial = () => [{ id: novoId(), nome: "Poupança", tipo: "POUPANCA", indexador: "POUPANCA", taxa: 0, ativo: true }, ...tesouroPadrao()];
const salvar = () => { cat.ofertas = ofertas; return api("/api/ofertas", { ofertas }).catch(e => tela.prepend(erro(e))); };
const naLista = f => ofertas.some(f);
/* a taxa do Tesouro muda todo dia: atualiza as salvas com a do arquivo de hoje */
function sincronizaTesouro() { for (const o of ofertas) if (o.tipo === "TESOURO") { const t = cat.tesouro.find(t => t.venc === o.vencimento && t.indexador === o.indexador); if (t) Object.assign(o, { taxa: t.taxa_compra / 100, spread_saida: Math.max(0, (t.taxa_venda - t.taxa_compra) / 100) }); } }
const aqui = k => (location.hash.slice(1).split("/")[0] || "comparar") === k;
const redesenha = () => { if (!janela.open && (aqui("comparar") || aqui("simular"))) rota(true); };
/* primeiro uso: o arquivo do Tesouro (15 MB) chega depois da tela */
async function esperaTesouro() {
  while (cat.tesouro_baixando) { await new Promise(r => setTimeout(r, 4000)); try { const o = cat.ofertas; cat = await api("/api/catalogo"); cat.ofertas ??= o; } catch { return; } }
  if (!cat.tesouro.length) return; if (!cat.ofertas && !naLista(o => o.tipo === "TESOURO")) ofertas.push(...tesouroPadrao()); sincronizaTesouro(); redesenha();
}
/* primeiro uso: monta a lista com as melhores taxas reais de cada tipo */
async function listaDoMercado() {
  if (cat.ofertas) return; buscandoMercado = true; redesenha();
  try {
    for (let i = 0; i < 60; i++) {
      const r = await api("/api/mercado", { valor: pr.valor, meses: pr.meses, cenario: cenarioDe() });
      if (cat.ofertas) break;
      if (r.publicadas && !r.baixando) {
        const bons = r.linhas.filter(l => !l.fora_do_comum && l.avaliacao.nivel === "bom"), pega = (t, x) => { const k = bons.filter(l => l.tipo === t && l.indexador === x); return k.find(l => l.saque === "sim") || k[0]; };
        ofertas = [...[["CDB", "CDI_PCT"], ["CDB", "PRE"], ["CDB", "IPCA_MAIS"], ["LCI", "CDI_PCT"], ["LCA", "CDI_PCT"]].map(x => pega(...x)).filter(Boolean).map(daOferta), ...ofertas.filter(o => !o.mercado)]; break;
      }
      if (!r.baixando) break; await new Promise(z => setTimeout(z, 5000));
    }
  } catch { } buscandoMercado = false; redesenha();
}

/* editor de renda fixa em uma linha: papel, indexador e taxa */
const PADRAO = { CDI_PCT: 1.1, CDI_MAIS: .01, PRE: .13, IPCA_MAIS: .07 }, IDX = [["CDI_PCT", "% do CDI"], ["PRE", "Prefixado"], ["IPCA_MAIS", "IPCA +"]];
const rotTaxa = (i, t) => { const n = x => (+x.toFixed(2)).toLocaleString("pt-BR", { maximumFractionDigits: 2 }); return { CDI_PCT: `${n(t * 100)}% do CDI`, CDI_MAIS: `CDI + ${n(t * 100)}%`, SELIC_MAIS: `Selic + ${n(t * 100)}%`, PRE: `${n(t * 100)}% ao ano`, IPCA_MAIS: `IPCA + ${n(t * 100)}%`, POUPANCA: "" }[i]; };
function sobMedida(x, muda, papeis = [["CDB", "CDB"], ["LCI", "LCI ou LCA"]]) {
  const c = h("div", { className: "form" }), p = () => poe(c, escolha("Papel", papeis, x.papel, v => { x.papel = v; muda(); }), escolha("que rende", IDX, x.idx, v => { x["t_" + x.idx] = x.taxa; x.idx = v; x.taxa = x["t_" + v] ?? PADRAO[v]; p(); muda(); }), campo({ CDI_PCT: "% do CDI", PRE: "Taxa ao ano (%)", IPCA_MAIS: "Acima do IPCA (%)" }[x.idx], nf(x.taxa * 100), v => { if (v == null) return; x.taxa = v / 100; muda(); }, { cl: "curto" })); p(); return c;
}
const comoOferta = x => ({ id: "livre", nome: `${x.papel === "LCI" ? "LCI/LCA" : x.papel} ${rotTaxa(x.idx, x.taxa)}`, tipo: x.papel, indexador: x.idx, taxa: x.taxa });

function editaOferta(o, depois) {
  const x = o ? { ...o } : { id: novoId(), nome: "", tipo: "CDB", indexador: "CDI_PCT", taxa: 1, ativo: true };
  const corpo = h("div"), taxas = { [x.indexador]: x.taxa }, auto = () => `${cat.produtos[x.tipo].nome.replace(/ \(.*\)/, "")} ${rotTaxa(x.indexador, x.taxa)}`.trim();
  const pinta = () => {
    const p = cat.produtos[x.tipo], poup = x.tipo === "POUPANCA", lista = h("div"), busca = h("input", { type: "search", placeholder: "Ex.: Inter, C6, Daycoval" });
    let tmr; busca.addEventListener("input", () => { clearTimeout(tmr); tmr = setTimeout(() => busca.value.trim().length > 1 && carrega(lista, async () => { const r = await api("/api/bancos?q=" + encodeURIComponent(busca.value)); return r.bancos.length ? h("ul", { className: "rank" }, r.bancos.slice(0, 7).map(b => h("li", { className: "linha" }, h("button", { type: "button", className: "l", onclick: () => { x.banco = b.cod; x.banco_nome = b.nome; pinta(); } }, bonito(b.nome)), selBanco(b.avaliacao)))) : h("p", { className: "peq" }, "Nenhum emissor com esse nome no Banco Central. Confira a razão social no documento do título."); }), 300); });
    poe(corpo,
      h("div", { className: "form" },
        escolha("Tipo", Object.entries(cat.produtos).filter(([k]) => k !== "TESOURO").map(([k, v]) => [k, v.nome]), x.tipo, v => { x.tipo = v; if (v === "POUPANCA") Object.assign(x, { indexador: "POUPANCA", taxa: 0 }); else if (x.indexador === "POUPANCA") Object.assign(x, { indexador: "CDI_PCT", taxa: taxas.CDI_PCT ?? 1 }); pinta(); }),
        !poup && escolha("Rende", [...IDX, ["CDI_MAIS", "CDI + taxa"]], x.indexador, v => { taxas[x.indexador] = x.taxa; x.indexador = v; x.taxa = taxas[v] ?? PADRAO[v]; pinta(); }),
        !poup && campo({ CDI_PCT: "% do CDI", CDI_MAIS: "Taxa acima do CDI (%)", PRE: "Taxa ao ano (%)", IPCA_MAIS: "Taxa acima do IPCA (%)" }[x.indexador], nf(x.taxa * 100), v => { x.taxa = (v ?? 0) / 100; taxas[x.indexador] = x.taxa; }, { vivo: 1 })),
      !poup && h("div", { className: "form" }, campo("Vencimento (vazio = no fim do seu prazo)", x.vencimento, v => x.vencimento = v || null, { tipo: "date" }), h("label", { className: "ck", style: "height:36px" }, h("input", { type: "checkbox", checked: !!x.liquidez_diaria, onchange: e => x.liquidez_diaria = e.target.checked }), "Posso resgatar antes")),
      p.emissor === "banco" && h("div", { className: "form" }, h("label", { className: "c" }, "Banco emissor (consulta o Banco Central)", busca), x.banco && h("p", { style: "margin:0 0 7px" }, h("b", {}, bonito(x.banco_nome || x.banco)), " ", h("button", { type: "button", className: "l", onclick: () => { x.banco = x.banco_nome = null; pinta(); } }, "tirar"))), lista,
      h("details", {}, h("summary", {}, "Mais detalhes"), h("div", { className: "form" }, campo("Nome na lista", x.nome, v => x.nome = v, { tipo: "text", vivo: 1, dica: auto() }), p.emissor === "banco" && campo("Já tenho nesse banco (R$)", x.ja ? nf(x.ja) : "", v => x.ja = v || 0, { dica: "0", vivo: 1 }), p.trib === "incentivado" && campo("Emitido e pago em", x.emissao, v => x.emissao = v || null, { tipo: "date" })),
        p.trib === "incentivado" && h("p", { className: "peq" }, "A data só importa para título usado: o que foi emitido e pago até 31/12/2026 segue isento.")),
      h("footer", {}, h("button", { type: "button", className: "p", id: "salvar", onclick: () => { if (!(x.taxa > 0) && !poup) { corpo.querySelector("input.n")?.focus(); return; } if (!x.nome.trim()) x.nome = auto(); x.mercado = false; const i = ofertas.findIndex(q => q.id === x.id); i < 0 ? ofertas.push(x) : ofertas[i] = x; salvar(); janela.close(); depois(); } }, "Salvar"), h("button", { type: "button", onclick: () => janela.close() }, "Cancelar")));
  };
  corpo.onkeydown = e => { if (e.key === "Enter" && e.target.matches("input:not([type=search])")) { e.preventDefault(); e.target.dispatchEvent(new Event("change")); corpo.querySelector("#salvar").click(); } };
  pinta(); poe(janela, h("h2", {}, o ? "Editar oferta" : "Nova oferta"), h("p", { className: "sub" }, "Copie os dados da tela da sua corretora ou do seu banco."), corpo); janela.showModal();
}
const NIV = { bom: "Números folgados", atencao: "Pede atenção", grave: "Alerta grave", sem_dado: "Sem dado", soberano: "Tesouro Nacional" };
const selBanco = a => sel(a.nivel, NIV[a.nivel]);
const linkBanco = (cod, nome) => cod ? h("a", { href: "#emissores/" + cod }, nome) : nome;

/* ---------- valor, prazo e cenário (valem para todas as telas) ---------- */
let cenAberto = false;
const PRAZOS = [[6, "6 meses"], [12, "1 ano"], [24, "2 anos"], [36, "3 anos"], [60, "5 anos"]];
const nomeCen = () => ({ focus: "previsão do mercado", curva: "preços do Tesouro", constante: "tudo como hoje", personalizado: `Selic a ${nf(pr.selic_final * 100, 1)}%` })[pr.modo] + (pr.modo !== "personalizado" && pr.choque ? `, ${pr.choque > 0 ? "+" : "−"}${nf(Math.abs(pr.choque * 100), 1)} p.p.` : "");
function premissas(muda, extra = [], semPrazo = false) {
  const c = h("div"), m = k => v => { if (v == null) return; pr[k] = v; guarda.gravar("premissas", pr); pinta(); muda(); };
  const pinta = () => poe(c, !semPrazo && h("div", { className: "form" }, campo("Quanto vou aplicar (R$)", nf(pr.valor), m("valor")), campo("Por quantos meses", pr.meses, v => m("meses")(v && Math.round(v)), { cl: "curto" }), h("div", { className: "esc" }, PRAZOS.map(([n, t]) => h("button", { type: "button", "aria-pressed": String(pr.meses === n), onclick: () => m("meses")(n) }, t)))),
    h("details", { open: cenAberto, ontoggle: e => cenAberto = e.target.open }, h("summary", {}, "Juros e inflação no futuro: ", nomeCen()), h("p", { className: "peq", style: "margin:8px 0" }, "Prefixado só não tem surpresa na data do vencimento; o resto depende do que acontecer com os juros. A previsão do mercado é a opinião dos economistas; os preços do Tesouro mostram o que os investidores exigem hoje, com um prêmio pelo risco. Se a ordem da lista muda de um para o outro, não há vencedor claro."), h("div", { className: "form" },
      escolha("Usar", [["focus", "Previsão do mercado (Focus)"], ["curva", "Preços do Tesouro hoje"], ["constante", "Tudo como hoje"], ["personalizado", "Meu palpite"]], pr.modo, m("modo")),
      pr.modo === "personalizado" ? [campo("Selic vai a (%)", nf(pr.selic_final * 100), v => m("selic_final")(v / 100), { cl: "curto" }), campo("em quantos anos", nf(pr.anos_ate, 1), m("anos_ate"), { cl: "curto" }), campo("Inflação ao ano (%)", nf(pr.ipca * 100), v => m("ipca")(v / 100), { cl: "curto" })]
        : campo("E se os juros ficarem acima disso? (pontos)", nf(pr.choque * 100, 1), v => m("choque")(v / 100), { cl: "curto" }), extra)));
  pinta(); return c;
}

/* ---------- Comparar ---------- */
let inicio = null, aberto = null; // data futura de aplicação e linha aberta; não ficam salvas
const corFixa = {};
function coresDe(ids) { const usadas = new Set(), out = {}; for (const id of ids) { let c = corFixa[id] ?? 0; while (usadas.has(c)) c = (c + 1) % 8; corFixa[id] = c; usadas.add(c); out[id] = cor(c); } return out; }
function vComparar() {
  const saida = h("div"), roda = () => carrega(saida, async () => {
    const at = ofertas.filter(o => o.ativo); if (!at.length) return h("div", { className: "bloco" }, h("h2", {}, "Sua lista está vazia"), h("p", {}, "Escolha papéis em Ofertas dos bancos ou Tesouro Direto, ou digite uma oferta da sua corretora."));
    return resultado(await api("/api/comparar", { valor: pr.valor, meses: pr.meses, inicio, cenario: cenarioDe(), choque_saida: pr.choque_saida, reinv: pr.reinv, ofertas: at }), roda);
  });
  const m = k => v => { pr[k] = v / 100; guarda.gravar("premissas", pr); roda(); };
  poe(tela, h("h1", {}, "Qual rende mais no seu bolso?"), h("p", { className: "sub" }, "Sua lista de papéis, do que mais rende para o que menos rende, já sem imposto e taxas."),
    h("div", { className: "bloco" }, premissas(roda, [campo("Aplicar em", inicio || hojeISO(), v => { inicio = v && v > hojeISO() ? v : null; roda(); }, { tipo: "date" }), campo("Juros na hora de vender o Tesouro (+ pontos)", nf(pr.choque_saida * 100, 1), m("choque_saida"), { cl: "curto" }), campo("Reaplicar o que vencer antes a (% do CDI)", nf(pr.reinv * 100, 0), m("reinv"), { cl: "curto" })])),
    h("div", { className: "esc", style: "margin-top:16px" }, h("button", { className: "p", onclick: () => location.hash = "ofertas" }, "Buscar ofertas dos bancos"), h("button", { onclick: () => location.hash = "tesouro" }, "Buscar no Tesouro"), h("button", { onclick: () => editaOferta(null, vComparar) }, "Digitar uma oferta"),
      ofertas.length > 0 && h("button", { className: "l", style: "margin-left:auto", onclick: () => { pergunta("Tirar todos os papéis da lista?", "Tirar todos", () => { ofertas = []; salvar(); vComparar(); }); } }, "Limpar lista")),
    buscandoMercado && h("div", { className: "aviso" }, "Buscando as taxas dos bancos. A primeira vez leva um ou dois minutos; elas entram na lista sozinhas."), saida);
  roda();
}
const temGrave = l => l.alertas.some(a => a[0] === "grave");
function manchete(ok) {
  if (!ok.length) return "Nenhum papel da lista serve para este prazo";
  const a = ok[0], b = ok.find(l => !temGrave(l));
  if (a === b) return `${a.nome} rende mais: ${brl(a.ganho)} em ${pr.meses} meses`;
  return `${a.nome} paga mais, mas tem alerta grave. ` + (b ? `Sem alerta grave, o melhor é ${b.nome}: ${brl(b.ganho)}` : "Todos têm alerta grave");
}
function resultado(r, roda) {
  const ok = r.linhas.filter(l => l.elegivel), nao = r.linhas.filter(l => !l.elegivel), max = Math.max(1, ...ok.map(l => Math.max(l.ganho, 0) + l.ir + l.iof + l.custodia)), de = id => ofertas.find(o => o.id === id);
  const tira = o => { ofertas = ofertas.filter(q => q !== o); salvar(); vComparar(); };
  const item = l => {
    const o = de(l.id), li = h("li", { className: l.elegivel ? "" : "fora" }), w = v => `width:${Math.max(0, v) / max * 100}%`, tem = l.liquido != null;
    const pior = temGrave(l) ? "grave" : l.alertas.some(a => a[0] === "atencao") ? "atencao" : l.nivel === "sem_dado" ? "falta" : "ok";
    const b = h("button", { className: "item", "aria-expanded": String(aberto === l.id), onclick: () => { aberto = aberto === l.id ? null : l.id; const v = li.querySelector(".det"); v ? v.remove() : li.append(det()); b.setAttribute("aria-expanded", String(!v)); } },
      h("span", { className: "nome" }, h("b", {}, l.nome), h("br"), h("span", { className: "peq" }, l.rotulo, o?.mercado ? ", taxa do mês passado" + (o.incerto ? ", confirme a data" : "") : "")),
      l.elegivel ? h("span", { className: "barra", title: `Líquido ${brl(l.ganho)}, imposto ${brl(l.ir + l.iof)}, custódia ${brl(l.custodia)}` }, h("i", { className: "a", style: w(l.ganho) }), l.ir + l.iof > 0 && h("i", { className: "b", style: w(l.ir + l.iof) }), l.custodia > 0 && h("i", { className: "d", style: w(l.custodia) })) : h("span", { className: "peq motivo" }, l.alertas.find(a => a[0] === "grave")?.[1]),
      l.elegivel && [h("span", { className: "num val" }, brl(l.ganho)), h("span", { className: "num" }, pct(l.aa)), h("span", { className: "num eq" }, nf(l.cdb_equiv * 100, 0) + "% do CDI"), h("span", { className: "num" }, sel(pior, { ok: "Sem alerta", atencao: "Atenção", grave: "Grave", falta: "Falta emissor" }[pior]))]);
    const det = () => h("div", { className: "det" }, tem ? h("dl", {}, [["Você recebe no fim", brl(l.liquido)], ["Rendimento antes do imposto", brl(l.bruto - pr.valor)], ["Imposto de renda" + (l.reaplicado ? "" : ` (${pct(l.aliquota, 1)})`), brl(l.ir)], l.iof > 0 && ["IOF", brl(l.iof)], l.custodia > 0 && ["Custódia da B3", brl(l.custodia)], ["Acima da inflação", pct(l.real_aa) + " ao ano"], l.vencimento && ["Vencimento", dia(l.vencimento)], l.reaplicado && ["Vence antes do prazo", "reaplicado no CDI"]].filter(Boolean).map(([a, c]) => [h("dt", {}, a), h("dd", {}, c)])) : h("div"),
      h("div", {}, h("ul", { className: "al" }, l.alertas.map(([n, t]) => h("li", { className: n }, t))), o && h("p", { className: "acoes" }, o.tipo !== "TESOURO" && h("button", { className: "l", onclick: () => editaOferta(o, vComparar) }, "Editar"), o.banco && h("a", { href: "#emissores/" + o.banco }, "Ver o banco"), h("button", { className: "l", onclick: () => tira(o) }, "Tirar da lista"))));
    li.append(b); if (aberto === l.id) li.append(det()); return li;
  };
  const graf = ok.slice(0, 4), cores = coresDe(graf.map(l => l.id));
  return [semente(r.da_semente), h("section", { className: "bloco" }, h("h2", {}, manchete(ok)),
    h("p", { className: "sub" }, `${brl0(pr.valor)} ${inicio ? "de " + dia(inicio) + " " : ""}até ${dia(r.fim)}. No cenário escolhido, o CDI soma ${pct(r.cdi_acum, 1)} e a inflação ${pct(r.ipca_acum, 1)}.`),
    h("div", { className: "leg" }, [["--s1", "Fica com você"], ["--s2", "Imposto"], ["--s3", "Custódia"]].map(([c, t]) => h("span", {}, h("i", { className: "q", style: `background:var(${c})` }), t))),
    h("div", { className: "cab" }, h("span", {}, "Clique para ver a conta"), h("span"), h("span", { className: "num" }, "Ganho líquido", aj("liquido")), h("span", { className: "num" }, "Ao ano"), h("span", { className: "num" }, "Equivale a CDB de", aj("cdb")), h("span", { className: "num" }, "Alerta", aj("risco"))), h("ol", { className: "rank" }, ok.map(item)),
    nao.length > 0 && [h("h3", {}, "Não servem para este prazo"), h("ul", { className: "rank" }, nao.map(item))]),
  graf.length > 0 && h("details", { className: "bloco" }, h("summary", {}, "Ver a evolução mês a mês"), h("p", { className: "sub", style: "margin-top:8px" }, "Valor líquido se você saísse em cada mês. Papel sem resgate diário só paga no vencimento: a linha dele é o valor acumulado."),
    linhas(graf.map(l => ({ nome: l.nome, cor: cores[l.id], pts: l.pontos.map(p => [ms(p[0]), p[1]]) })), { fmt: brl, fmtEixo: brl0, titulo: "Valor líquido por mês de saída" }),
    h("h3", {}, "Cenário usado"), tabela(["Fim de", "Selic", "Inflação do ano"], r.cenario.map(c => [String(c.ano), pct(c.selic), pct(c.ipca)])))];
}

/* ---------- Ofertas dos bancos ---------- */
let of = { tipo: "", idx: "", liq: false, certo: false, fora: false, q: "", tab: { ord: "Ganho líquido", dir: -1 }, ...guarda.ler("filtroOf2", {}) };
/* "BANCO SOFISA S/A" -> "Banco Sofisa" */
const SIGLAS = new Set("BMG BRB BTG BV BS2 BNB XP C6 ABC BRDE BDMG CEF PAN RCI BRP BMW GM VR BR WHG CFI SCFI RP NU MG SP RJ RS PR SC DF GO BA PE CE ES".split(" "));
function bonito(n) {
  n = (n || "").replace(/_/g, " ").replace(/\s*-\s*EM LIQUIDA.*$/i, " (em liquidação)").replace(/[,.\s-]*\b(sociedade (de )?(cr[eé]dito|corretora|distribuidora|cred).*|cr[eé]dito,? financiamento.*|corretora de c[aâ]mbio.*)$/i, "").replace(/[\s,-]+(S\s?\/\s?A|S\.?\s?A\.?|LTDA\.?)\.?(?=\s|$)/gi, "").trim() || n;
  return n === n.toUpperCase() ? n.toLowerCase().replace(/[^\s(\/-]+/g, (w, i) => SIGLAS.has(w.toUpperCase()) ? w.toUpperCase() : i && /^(de|da|do|das|dos|e)$/.test(w) ? w : w[0].toUpperCase() + w.slice(1)) : n;
}
const curto = l => { const e = bonito(l.emissor), m = l.marcas[0]; return e && !m.toLowerCase().includes(e.toLowerCase().slice(0, 8)) ? `${e} (${m})` : m; };
const daOferta = l => ({ id: novoId(), nome: `${l.tipo} ${curto(l)}`, tipo: l.tipo, indexador: l.indexador, taxa: l.tipica, liquidez_diaria: l.liquidez_diaria, banco: l.banco, banco_nome: l.banco_nome, ativo: true, mercado: true, incerto: l.saque !== "sim" });
const mesmaOf = l => o => o.mercado && o.tipo === l.tipo && o.indexador === l.indexador && o.taxa === l.tipica && o.nome === `${l.tipo} ${curto(l)}`;
const RESG = { diaria: "Todo dia", carencia: "Após carência", vencimento: "No vencimento" }, FAIXA = { "1_360": "até 1 ano", "361_1080": "1 a 3 anos", "1081+": "mais de 3 anos" };
function botaoLista(tem, poeF, tiraF) { const b = h("button", { type: "button", className: "add" }), p = () => { const t = tem(); b.textContent = t ? "✓ Na lista" : "Comparar"; b.setAttribute("aria-pressed", String(!!t)); }; b.onclick = () => { tem() ? tiraF() : poeF(); salvar(); p(); }; p(); return b; }
const semAcento = t => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
function vOfertas() {
  const saida = h("div"), quadro = h("div"); let r = null, tmr;
  const grava = () => guarda.gravar("filtroOf2", { ...of, q: "" });
  const busca = () => { clearTimeout(tmr); carrega(saida, async () => { r = await api("/api/mercado", { valor: pr.valor, meses: pr.meses, cenario: cenarioDe() }); if (r.baixando) tmr = setTimeout(() => aqui("ofertas") && busca(), 5000); if (!r.publicadas) return vazio(); lista(); return [semente(r.da_semente), quadro]; }); };
  const vazio = () => h("div", { className: "bloco" }, h("h2", {}, r.baixando ? "Consultando os bancos…" : "Os bancos não responderam"), h("p", {}, r.baixando ? "São dezenas de servidores. A primeira vez leva um ou dois minutos; a lista aparece aqui sozinha." : `${cat.web ? "A última coleta falhou." : 'Tente "Atualizar tudo agora" no Painel.'} ${r.falha || ""}`));
  const lista = () => {
    const q = semAcento(of.q), f = r.linhas.filter(l => (!of.tipo || l.tipo === of.tipo) && (!of.idx || l.indexador === of.idx) && (!of.liq || l.liquidez_diaria) && (!of.certo || l.saque === "sim") && (of.fora || !l.fora_do_comum) && (!q || semAcento([l.emissor, l.banco_nome || "", ...l.marcas].join(" ")).includes(q))), oc = r.linhas.filter(l => l.fora_do_comum).length, certos = f.filter(l => l.saque === "sim").length;
    of.tab.n = undefined;
    poe(quadro, h("section", { className: "bloco" }, h("h2", {}, !f.length ? "Nenhum papel com esses filtros" : certos === f.length ? `${nf(certos, 0)} papéis devolvem o dinheiro em ${pr.meses} meses` : certos ? `${nf(certos, 0)} papéis devolvem o dinheiro em ${pr.meses} meses; outros ${nf(f.length - certos, 0)} dependem da data` : `${nf(f.length, 0)} papéis possíveis, todos dependem da data de vencimento`),
      h("p", { className: "sub" }, "Os bancos publicam só a faixa do prazo, como 1 a 3 anos, e não a data. Onde diz Confirme a data, veja no app se o vencimento bate com o seu prazo. As taxas são do mês passado; a de hoje pode ser outra."),
      f.length > 0 && tabelaOrd(of.tab, [
        { n: "Papel", t: 1, v: l => l.tipo + l.emissor, f: l => [h("b", {}, l.tipo), " ", linkBanco(l.banco, bonito(l.emissor))], aj: "emissor" },
        { n: "Onde comprar", t: 1, v: l => l.marcas[0], f: l => l.marcas.slice(0, 2).join(", ") + (l.marcas.length > 2 ? ` e mais ${l.marcas.length - 2}` : "") },
        { n: "Taxa típica", v: l => l.tipica * { CDI_PCT: 1, PRE: 10, IPCA_MAIS: 10 }[l.indexador], aj: "tipica", f: l => [h("span", {}, rotTaxa(l.indexador, l.tipica)), l.maxima > l.minima + 1e-6 && [h("br"), h("span", { className: "peq" }, `${nf(l.minima * 100, 1)} a ${nf(l.maxima * 100, 1)}`)], l.fora_do_comum && [h("br"), sel("atencao", "Fora do comum")]] },
        { n: "Ganho líquido", v: l => l.ganho, f: l => h("b", {}, brl(l.ganho)), aj: "liquido" },
        { n: "Ao ano", v: l => l.aa, f: l => pct(l.aa) },
        { n: "Equivale a CDB de", v: l => l.cdb_equiv, f: l => nf(l.cdb_equiv * 100, 0) + "%", aj: "cdb" },
        { n: "Resgate", t: 1, v: l => (l.saque === "sim" ? "0" : "1") + l.resgate + l.prazo, f: l => [RESG[l.resgate], h("br"), h("span", { className: "peq" }, "prazo: " + FAIXA[l.prazo]), l.resgate === "carencia" && l.carencia && [h("br"), h("span", { className: "peq" }, "carência: " + FAIXA[l.carencia])], l.saque !== "sim" && [h("br"), sel("atencao", "Confirme a data")]] },
        { n: "Mínimo", v: l => l.valor_min || 0, cresce: 1, f: l => l.valor_min ? (l.valor_min < 10 ? brl : brl0)(l.valor_min) : "–" },
        { n: "Banco emissor", t: 1, v: l => ({ bom: 0, atencao: 1, sem_dado: 2, grave: 3 })[l.avaliacao.nivel], f: l => h("span", { title: l.avaliacao.motivos.join(" ") }, selBanco(l.avaliacao)), aj: "basileia" },
        { n: "", f: l => botaoLista(() => naLista(mesmaOf(l)), () => ofertas.push(daOferta(l)), () => ofertas = ofertas.filter(o => !mesmaOf(l)(o))) }], f, { rotulo: "papéis" }),
      h("p", { className: "peq", style: "margin-top:12px" }, oc > 0 && !of.fora && `${oc} taxas fora do comum estão escondidas: costumam ser promoções com limite baixo ou erro de publicação. `, r.liquidados > 0 && `${r.liquidados} papéis de bancos em liquidação ficaram de fora. `, `Fonte: Open Finance, consultado em ${new Date(r.quando * 1000).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" })}. ${r.info.bancos} de ${r.info.consultados} publicações trouxeram taxas.`),
      r.info.falhou.length > 0 && h("details", {}, h("summary", {}, "Quem ficou de fora"), h("p", { className: "peq" }, "Não responderam: " + r.info.falhou.map(x => x.marca).join(", ") + ". Outros publicam a lista sem taxa."))));
  };
  const m = k => v => { of[k] = v; grava(); if (r?.publicadas) lista(); }, bq = h("input", { type: "search", placeholder: "Banco ou corretora", value: of.q, oninput: e => m("q")(e.target.value), "aria-label": "Buscar banco ou corretora" });
  poe(tela, h("h1", {}, "O que os bancos estão pagando"), h("p", { className: "sub" }, "CDB, RDB, LCI e LCA de vários bancos, com o ganho já calculado para o seu valor e prazo."), h("div", { className: "bloco" }, premissas(busca), h("hr"), h("div", { className: "form" }, segmento([["", "Todos"], ["CDB", "CDB"], ["RDB", "RDB"], ["LCI", "LCI"], ["LCA", "LCA"]], of.tipo, m("tipo"), "Tipo de papel"), segmento([["", "Qualquer taxa"], ...IDX], of.idx, m("idx"), "Tipo de taxa"), bq,
    ...[["liq", "Posso resgatar todo dia"], ["certo", "Só os que com certeza pagam no meu prazo"], ["fora", "Incluir taxas fora do comum"]].map(([k, t]) => h("label", { className: "ck" }, h("input", { type: "checkbox", checked: of[k], onchange: e => m(k)(e.target.checked) }), t)))), saida); busca();
}

/* ---------- Tesouro ---------- */
let te = { fam: "", ord: "Líquido ao ano", dir: -1, ...guarda.ler("filtroTd", {}) };
const FAM = [["", "Todos"], ["Selic", "Selic"], ["Prefixado", "Prefixado"], ["IPCA+", "IPCA+"], ["Renda+", "Renda+"], ["Educa+", "Educa+"]];
const nomeTd = t => t.renda_de ? `${t.tipo.replace(" Aposentadoria Extra", "")} ${t.renda_de}` : `${t.tipo} ${t.venc.slice(0, 4)}`;
const taxaTd = t => (/IPCA|Renda|Educa/.test(t.tipo) ? "IPCA + " : /Selic/.test(t.tipo) ? "Selic + " : /IGPM/.test(t.tipo) ? "IGP-M + " : "") + nf(t.taxa_compra) + "%";
const varPp = v => v == null ? "–" : (v >= 0 ? "▲ " : "▼ ") + nf(Math.abs(v)) + " p.p.";
function vTesouro() {
  const saida = h("div"), quadro = h("div"); let r;
  const ofTd = t => cat.tesouro.find(z => z.tipo === t.tipo && z.venc === t.venc);
  const lista = () => { const f = r.titulos.filter(t => !te.fam || t.tipo.includes(te.fam)); poe(quadro, h("section", { className: "bloco" }, h("h2", {}, `${f.length} títulos, taxas de ${dia(r.data)}`), h("p", { className: "sub" }, "Clique num título para ver o histórico da taxa e a explicação. Nem todos estão à venda hoje: confirme no site do Tesouro Direto."),
    tabelaOrd(te, [
      { n: "Título", t: 1, v: t => nomeTd(t), f: t => [h("b", {}, nomeTd(t)), h("br"), h("span", { className: "peq" }, t.renda_de ? `paga renda de ${t.renda_de} a ${t.renda_ate}` : t.cupom ? "paga juros a cada 6 meses" : "paga tudo no fim")] },
      { n: "Vence em", v: t => t.anos, cresce: 1, f: t => [dia(t.venc), h("br"), h("span", { className: "peq" }, t.anos < 1 ? nf(t.anos * 12, 0) + " meses" : nf(t.anos, 1) + " anos")] },
      { n: "Taxa", v: t => t.taxa_compra, f: taxaTd },
      { n: "Líquido ao ano", v: t => t.liquido_aa, aj: "liquido", f: t => t.liquido_aa == null ? "–" : h("b", {}, pct(t.liquido_aa)) },
      { n: "Equivale a CDB de", v: t => t.cdb_equiv, aj: "cdb", f: t => t.cdb_equiv == null ? "–" : nf(t.cdb_equiv * 100, 0) + "%" },
      { n: "Mudou em 1 ano", v: t => t.var365, f: t => varPp(t.var365) },
      { n: "Paga mais que em", v: t => t.posicao, aj: "posicao", f: t => t.posicao == null ? "–" : pct(t.posicao, 0) + " dos dias" },
      { n: "Se juros sobem 1 ponto", v: t => t.sens1, aj: "sens", f: t => t.sens1 == null ? "–" : t.sens1 === 0 ? "quase nada" : pct(t.sens1, 1) },
      { n: "Mínimo", v: t => t.minimo, cresce: 1, f: t => brl(t.minimo) },
      { n: "", f: t => { const z = ofTd(t); return z ? botaoLista(() => naLista(o => o.tipo === "TESOURO" && o.vencimento === t.venc && o.indexador === z.indexador), () => ofertas.push(doTesouro(z)), () => ofertas = ofertas.filter(o => !(o.tipo === "TESOURO" && o.vencimento === t.venc && o.indexador === z.indexador))) : ""; } }], f, { max: 60, clica: abreTitulo }),
    h("p", { className: "peq", style: "margin-top:12px" }, `Líquido: levando até o vencimento, com ${brl0(pr.valor)} e os juros da previsão do mercado (Focus). Renda+ e Educa+ não têm esse número porque pagam em parcelas, com regra própria de taxa.`))); };
  const busca = () => carrega(saida, async () => { r = await api("/api/tesouro", { valor: pr.valor }); if (!r.titulos.length) { if (r.baixando) setTimeout(() => aqui("tesouro") && busca(), 4000); return h("p", { className: "bloco" }, r.baixando ? "Baixando a lista do Tesouro (15 MB). Ela aparece aqui sozinha." : "O arquivo do Tesouro não respondeu. Tente atualizar no Painel."); } lista(); return quadro; });
  poe(tela, h("h1", {}, "Tesouro Direto, título por título"), h("p", { className: "sub" }, "Emprestar para o governo é o menor risco de calote do país. O que muda é o prazo e o tipo de taxa."), segmento(FAM, te.fam, v => { te.fam = v; guarda.gravar("filtroTd", te); if (r?.titulos.length) lista(); }, "Tipo de título"), saida); busca();
}
function abreTitulo(t) {
  const g = h("div"); poe(janela, h("h2", {}, nomeTd(t)), h("p", { className: "sub" }, t.explica), h("dl", { className: "ficha" }, [["Taxa de compra", taxaTd(t)], ["Taxa se você vender hoje", nf(t.taxa_venda) + "%"], ["Preço de um título", brl(t.pu_compra)], ["Aplicação mínima", brl(t.minimo)], ["Vencimento", dia(t.venc)], t.renda_de && ["Renda mensal", `de ${t.renda_de} a ${t.renda_ate}`], t.liquido_aa != null && ["Líquido até o fim", pct(t.liquido_aa) + " ao ano"], t.cdb_equiv != null && ["Equivale a um CDB de", nf(t.cdb_equiv * 100, 0) + "% do CDI"], ["Mudança em 30 dias", varPp(t.var30)], ["Mudança em 1 ano", varPp(t.var365)], t.sens1 && ["Se os juros subirem 1 ponto", pct(t.sens1, 1) + " no preço"]].filter(Boolean).map(([a, b]) => h("div", {}, h("dt", {}, a), h("dd", {}, b)))), h("h3", {}, "Taxa de compra ao longo do tempo"), g, h("footer", {}, h("button", { onclick: () => janela.close() }, "Fechar"))); janela.showModal();
  carrega(g, async () => { const r = await api("/api/tesouro_hist", { tipo: t.tipo, venc: t.venc }); return r.pontos.length > 2 ? linhas([{ nome: "Taxa", cor: cor(0), pts: r.pontos.map(p => [ms(p[0]), p[1]]) }], { fmt: v => nf(v) + "%", fmtEixo: v => nf(v, 1) + "%", larg: 620, alt: 230, titulo: "Histórico da taxa" }) : h("p", { className: "peq" }, "Título novo, ainda sem histórico."); });
}

/* ---------- Painel ---------- */
const FMT = { pct, pct4: v => pct(v, 4), brl4: v => "R$ " + nf(v, 4), pts: v => nf(v, 0), usd: v => nf(v, v > 1000 ? 0 : 2) };
let fo = { vista: "ano", modo: "tab", ind: "Selic", ...guarda.ler("focus", {}) };
const NIND = { Selic: "Selic", IPCA: "Inflação (IPCA)", "IGP-M": "IGP-M", "PIB Total": "Crescimento (PIB)", "Câmbio": "Dólar" }, MES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const refNome = (v, r) => { const [a, b] = r.replace("R", "").split("/"); return v === "ano" ? a : v === "trimestre" ? `${a}º tri ${b.slice(2)}` : r[0] === "R" ? `${a}ª reunião ${b.slice(2)}` : `${MES[a - 1]} ${b.slice(2)}`; };
const refData = (v, r) => { const [a, b] = r.replace("R", "").split("/").map(Number); return v === "ano" ? Date.UTC(a, 11, 31) : v === "trimestre" ? Date.UTC(b, a * 3, 0) : r[0] === "R" ? Date.UTC(b, Math.round((a - .5) * 1.5), 15) : Date.UTC(b, a, 0); };
function focusBloco(d) {
  const c = h("div"), fv = (i, v) => i === "Câmbio" ? "R$ " + nf(v) : nf(v) + "%";
  const pinta = () => {
    guarda.gravar("focus", fo); const D = d[fo.vista] || {}, inds = Object.keys(NIND).filter(i => D[i]?.length); if (inds.length && !inds.includes(fo.ind)) fo.ind = inds[0];
    const mat = inds.filter(i => !(fo.vista === "mes" && i === "Selic")), cols = [...new Set(mat.flatMap(i => D[i].map(p => p[0])))].sort((a, b) => refData(fo.vista, a) - refData(fo.vista, b)).slice(0, fo.vista === "mes" ? 12 : 8);
    poe(c, h("div", { className: "form" }, segmento([["ano", "Por ano"], ["trimestre", "Por trimestre"], ["mes", "Por mês"]], fo.vista, v => { fo.vista = v; pinta(); }, "Período"), segmento([["tab", "Tabela"], ["graf", "Gráfico"]], fo.modo, v => { fo.modo = v; pinta(); }, "Formato"), fo.modo === "graf" && escolha("", inds.map(i => [i, NIND[i]]), fo.ind, v => { fo.ind = v; pinta(); })),
      !inds.length ? h("p", { className: "peq", style: "margin-top:12px" }, "O Banco Central não respondeu para este período. Tente atualizar.") : fo.modo === "graf" ? graf(D) : [tabela(["", ...cols.map(r => refNome(fo.vista, r))], mat.map(i => [NIND[i], ...cols.map(r => { const p = D[i].find(q => q[0] === r); return p ? h("span", { title: `De ${fv(i, p[1][1])} a ${fv(i, p[1][2])} entre as instituições` }, fv(i, p[1][0])) : "–"; })])),
        fo.vista === "mes" && D.Selic?.length > 0 && [h("h3", {}, "Selic após cada reunião do Copom"), tabela(D.Selic.slice(0, 8).map(p => refNome("mes", p[0])), [D.Selic.slice(0, 8).map(p => nf(p[1][0]) + "%")])]],
      h("p", { className: "peq", style: "margin-top:10px" }, { ano: "Selic e dólar no fim do ano; inflação e PIB somados no ano.", trimestre: "Inflação somada no trimestre. Selic: última decisão do trimestre. PIB: contra o mesmo trimestre do ano anterior.", mes: "Inflação do mês. O Focus não projeta PIB por mês." }[fo.vista], " Valor do meio entre as respostas."));
  };
  const graf = D => { const p = D[fo.ind]; if (p.length < 2) return h("p", { className: "peq" }, "Só há um ponto neste período."); const s = (n, k, cr) => ({ nome: n, cor: cr, pts: p.map(q => [refData(fo.vista, q[0]), q[1][k]]) }); return linhas([s("Mais alta", 2, "var(--s2)"), s("Previsão do meio", 0, "var(--s1)"), s("Mais baixa", 1, "var(--s3)")], { fmt: v => fv(fo.ind, v), fmtEixo: v => fv(fo.ind, v), alt: 270, pontos: true, titulo: NIND[fo.ind] }); };
  pinta(); return c;
}
function vPainel() {
  const saida = h("div"), bt = h("button", { onclick: async () => { bt.disabled = true; bt.textContent = "Atualizando, até 2 minutos…"; try { await api("/api/atualizar", {}); const o = cat.ofertas; cat = await api("/api/catalogo"); cat.ofertas ??= o; sincronizaTesouro(); } catch (e) { saida.prepend(erro(e)); } bt.disabled = false; bt.textContent = "Atualizar tudo agora"; roda(); } }, "Atualizar tudo agora");
  const roda = () => carrega(saida, async () => {
    const r = await api("/api/painel"), t = r.tesouro.titulos, serie = (tipo, nome, c) => ({ nome, cor: c, pts: t.filter(x => x.tipo === tipo).map(x => [ms(x.venc), x.taxa_compra]) }), cur = [serie("Tesouro Prefixado", "Prefixado", cor(0)), serie("Tesouro IPCA+", "IPCA+ (acima da inflação)", cor(1))].filter(s => s.pts.length > 1);
    return [semente(r.da_semente), r.falhas.length > 0 && h("div", { className: "aviso" }, "Não responderam: ", r.falhas.map(x => x.fonte).join(", "), ". Vale o último valor guardado, quando existe.", h("details", {}, h("summary", {}, "Detalhes"), r.falhas.map(x => h("div", {}, `${x.fonte}: ${x.erro}`)))),
      h("div", { className: "fitas" }, r.tiles.map(x => h("div", { className: "fita" }, h("div", { className: "sub" }, x.nome), h("div", { className: "v" }, FMT[x.fmt](x.valor)), x.var != null && h("div", { className: "peq" }, (x.var >= 0 ? "▲ " : "▼ ") + pct(Math.abs(x.var)) + " no último dia"), mini(x.serie), h("div", { className: "peq" }, x.nota ? x.nota + ". " : "", `${x.fonte}, ${x.data === "semente" ? "valor gravado" : dia(x.data)}`)))),
      r.focus_det && h("section", { className: "bloco" }, h("h2", {}, "O que o mercado espera", aj("focus")), h("p", { className: "sub" }, `Boletim Focus de ${dia(r.focus_det.data)}.`), focusBloco(r.focus_det)),
      h("div", { className: "dois" }, cur.length > 0 && h("section", { className: "bloco" }, h("h2", {}, "Quanto o Tesouro paga por prazo"), h("p", { className: "sub" }, `Taxa ao ano em ${dia(r.tesouro.data)}, por vencimento. `, h("a", { href: "#tesouro" }, "Ver título por título")), linhas(cur, { fmt: v => nf(v) + "%", fmtEixo: v => nf(v, 1) + "%", pontos: true, larg: 520, alt: 290, titulo: "Curva do Tesouro" })),
        r.inflacao_implicita.length > 0 && h("section", { className: "bloco" }, h("h2", {}, "Prefixado ou IPCA+?"), h("p", { className: "sub" }, "Se você acha que a inflação média ficará acima do número da direita, o IPCA+ rende mais. Abaixo dele, o prefixado."), tabela(["Prefixado de", "contra IPCA+ de", "Inflação que empata"], r.inflacao_implicita.map(x => [x.venc.slice(0, 4), x.real_venc.slice(0, 4), h("b", {}, pct(x.valor))]))))];
  });
  poe(tela, h("div", { className: "topo" }, h("div", {}, h("h1", {}, "Indicadores do Brasil e do mundo"), h("p", { className: "sub" }, "Cada número traz a fonte e a data. Banco Central e Tesouro atualizam uma vez por dia; a bolsa vem com atraso.")), !cat.web && bt), saida); roda();
}

/* ---------- Histórico e Carteira ---------- */
const hojeISO = () => String(cat.hoje).slice(0, 10), anosAtras = n => { const d = new Date(hojeISO() + "T12:00Z"); d.setUTCFullYear(d.getUTCFullYear() - n); return d.toISOString().slice(0, 10); };
let hi = guarda.ler("hist", { ids: ["cdi", "poupanca", "ipca", "yf:BOVA11.SA", "dolar"], anos: 5, livres: [] }), rfNovo = { papel: "CDB", idx: "CDI_PCT", taxa: 1.1 };
hi.tab = { ord: "Total", dir: -1 };
function periodo(est, muda) {
  const c = h("div", { className: "form" }), p = () => poe(c, h("div", { className: "esc", role: "group", "aria-label": "Período" }, [1, 2, 3, 5, 10].map(n => h("button", { type: "button", "aria-pressed": String(est.anos === n), onclick: () => { est.anos = n; est.ini = est.fim = null; p(); muda(); } }, n === 1 ? "1 ano" : n + " anos"))),
    campo("De", est.ini || anosAtras(est.anos || 5), v => { est.ini = v; est.fim ||= hojeISO(); est.anos = null; p(); muda(); }, { tipo: "date" }), campo("Até", est.fim || hojeISO(), v => { est.fim = v; est.ini ||= anosAtras(est.anos || 5); est.anos = null; p(); muda(); }, { tipo: "date" })); p(); return c;
}
const faixaDe = e => ({ inicio: e.ini || anosAtras(e.anos || 5), fim: e.fim || hojeISO() });
const cortado = r => r.cortado ? h("p", { className: "peq" }, `Um dos investimentos só tem dados a partir de ${dia(r.inicio)}; a comparação começa ali para todos.`) : null;
const nomeAtivo = id => { if (id.startsWith("rf:")) { const [, p, i, t] = id.split(":"); return `${p === "LCI" ? "LCI/LCA" : p} ${rotTaxa(i, +t)}`; } return cat.ativos.find(a => a.id === id)?.nome || id.replace("yf:", "").replace(".SA", ""); };
const codigo = v => { v = v.trim().toUpperCase(); return v ? "yf:" + (/^[A-Z]{4}\d{1,2}$/.test(v) ? v + ".SA" : v) : null; };
const idRf = x => `rf:${x.papel}:${x.idx}:${+x.taxa.toFixed(6)}`;
/* linha para acrescentar: renda fixa com a taxa que quiser, ou código da bolsa */
function acrescenta(poeId) {
  const cod = h("input", { placeholder: "Ex.: PETR4, HGLG11, AAPL", "aria-label": "Código da bolsa" });
  return h("details", {}, h("summary", {}, "Acrescentar CDB, LCI ou ação com o que eu quiser"), h("div", { className: "form", style: "margin-top:10px" }, sobMedida(rfNovo, () => { }), h("button", { type: "button", onclick: () => poeId(idRf(rfNovo)) }, "Acrescentar")), h("form", { className: "form", style: "margin-top:10px", onsubmit: e => { e.preventDefault(); const id = codigo(cod.value); if (id) { cod.value = ""; poeId(id); } } }, h("label", { className: "c" }, "Código da bolsa", cod), h("button", {}, "Acrescentar")));
}
function vHistorico() {
  const saida = h("div"), sels = h("div"), jan = h("div"), nj = { meses: 24, tab: { ord: "Ganhou do CDI", dir: -1 } };
  const rodaJ = () => carrega(jan, async () => { const ids = hi.ids.filter(i => !["ipca", "igpm", "cdi", "selic"].includes(i) && !i.startsWith("td:")); if (!ids.length) return h("p", { className: "sub" }, "Escolha acima ao menos um investimento que não seja o CDI ou um índice.");
    const rs = await Promise.allSettled(ids.map(a => api("/api/janelas", { ativos: [a], meses: nj.meses, valor: pr.valor }))), L = rs.flatMap(x => x.value?.linhas || []), falhou = rs.filter(x => x.reason).map(x => x.reason.message);
    return [L.length > 0 && tabelaOrd(nj.tab, [{ n: "Investimento", t: 1, v: l => l.nome, f: l => [nomeAtivo(l.id), h("br"), h("span", { className: "peq" }, `${l.n} entradas desde ${l.desde.split("-").reverse().join("/")}`)] }, { n: "Ganhou do CDI", v: l => l.bate_cdi, f: l => h("b", {}, pct(l.bate_cdi, 0)) }, { n: "Ganhou da inflação", v: l => l.bate_ipca, f: l => pct(l.bate_ipca, 0) }, { n: "Terminou no prejuízo", cresce: 1, v: l => l.prejuizo, f: l => pct(l.prejuizo, 0) }, { n: "Pior entrada, ao ano", v: l => l.pior, f: l => pct(l.pior, 1) }, { n: "Típico, ao ano", v: l => l.tipico, f: l => pct(l.tipico, 1) }, { n: "Melhor, ao ano", v: l => l.melhor, f: l => pct(l.melhor, 1) }], L),
      L.some(l => l.independentes < 5) && h("div", { className: "aviso" }, `As entradas se sobrepõem: em ${nj.meses} meses, o histórico tem só ${Math.min(...L.map(l => l.independentes))} períodos inteiros separados. Leia como pista, não como chance.`), falhou.map(t => h("p", { className: "peq" }, t))]; });
  const roda = () => { const { tab, ...g } = hi; guarda.gravar("hist", g); carrega(saida, async () => {
    if (!hi.ids.length) return h("p", { className: "bloco" }, "Escolha ao menos um investimento."); const r = await api("/api/historico", { ativos: hi.ids, ...faixaDe(hi), valor: pr.valor }), l0 = [...r.linhas].sort((a, b) => b.total - a.total)[0];
    return h("section", { className: "bloco" }, h("h2", {}, `${nomeAtivo(l0.id)} rendeu mais: ${pct(l0.total, 1)}`), h("p", { className: "sub" }, `Quanto R$ 100 viraram de ${dia(r.inicio)} a ${dia(r.fim)}, antes do imposto. O passado não garante o futuro.`), cortado(r),
      linhas(r.linhas.map(l => ({ nome: nomeAtivo(l.id), cor: cor(hi.ids.indexOf(l.id)), pts: r.datas.map((d, i) => [ms(d), r.series[l.id][i] * 100]) })), { fmt: brl, fmtEixo: brl0, alt: 340, titulo: "Evolução de R$ 100" }),
      tabelaOrd(hi.tab, [{ n: "Investimento", t: 1, v: l => nomeAtivo(l.id), f: l => nomeAtivo(l.id) }, { n: "Total", v: l => l.total, f: l => pct(l.total, 1) }, { n: "Total sem IR", v: l => l.liquido, f: l => l.liquido == null ? "–" : h("b", {}, pct(l.liquido, 1)), aj: "liquido" }, { n: "Ao ano", v: l => l.aa, f: l => pct(l.aa) }, { n: "Acima da inflação", v: l => l.real_aa, f: l => pct(l.real_aa), aj: "real" }, { n: "% do CDI", v: l => l.pct_cdi, f: l => l.pct_cdi == null ? "–" : nf(l.pct_cdi * 100, 0) + "%", aj: "cdi" }, { n: "Sobe e desce", v: l => l.vol, f: l => pct(l.vol, 1), aj: "vol", cresce: 1 }, { n: "Pior queda", v: l => l.queda_max, f: l => l.queda_max == null ? "–" : pct(l.queda_max, 1), aj: "queda" }, { n: "Sharpe", v: l => l.sharpe, f: l => l.sharpe == null ? "–" : nf(l.sharpe), aj: "sharpe" }], r.linhas),
      h("p", { className: "peq", style: "margin-top:10px" }, `"Total sem IR": tudo vendido no fim, sobre ${brl0(pr.valor)}, com as regras de hoje.`)); }); rodaJ(); };
  const pinta = () => { const gs = {}; for (const a of [...cat.ativos, ...hi.livres.map(id => ({ id, nome: nomeAtivo(id), grupo: "Seus" }))]) (gs[a.grupo] ||= []).push(a);
    poe(sels, Object.entries(gs).map(([g, l]) => h("div", { className: "grupo" }, h("span", {}, g), h("div", { className: "esc" }, l.map(a => h("button", { type: "button", "aria-pressed": String(hi.ids.includes(a.id)), onclick: () => { if (hi.ids.includes(a.id)) hi.ids = hi.ids.filter(x => x !== a.id); else if (hi.ids.length < 8) hi.ids.push(a.id); else return aviso8(); pinta(); roda(); } }, nomeAtivo(a.id))))))); };
  const aviso8 = () => avisa("São no máximo 8 por vez. Desmarque um para trocar.");
  const poeId = id => { if (!hi.livres.includes(id)) hi.livres.push(id); if (!hi.ids.includes(id)) { if (hi.ids.length >= 8) return aviso8(); hi.ids.push(id); } pinta(); roda(); };
  poe(tela, h("h1", {}, "Quanto cada um já rendeu"), h("p", { className: "sub" }, "Clique para pôr e tirar investimentos. Dividendos reinvestidos, tudo em reais."), h("div", { className: "bloco" }, periodo(hi, roda), h("div", { style: "margin-top:12px" }, sels), acrescenta(poeId)), saida, h("section", { className: "bloco" }, h("h2", {}, "E se eu tivesse entrado em outro mês?"), h("p", { className: "sub" }, "Um período só pode ter sido sorte. Aqui entram todos os meses possíveis, cada um comparado com um CDB de 100% do CDI nas mesmas datas, já sem imposto."), segmento([[12, "Ficando 1 ano"], [24, "2 anos"], [36, "3 anos"], [60, "5 anos"]], nj.meses, v => { nj.meses = v; rodaJ(); }, "Quanto tempo ficou"), jan)); pinta(); roda();
}
const MODELOS = { "Só CDB 110% do CDI": { "rf:CDB:CDI_PCT:1.1": 100 }, "Metade CDI, metade inflação": { cdi: 50, "rf:CDB:IPCA_MAIS:0.06": 50 }, "80% renda fixa, 20% bolsa": { cdi: 80, "yf:BOVA11.SA": 20 }, "60% renda fixa, 40% bolsas": { cdi: 60, "yf:BOVA11.SA": 15, "yf:IVVB11.SA": 25 }, "Quatro partes iguais": { cdi: 25, "yf:BOVA11.SA": 25, "yf:IVVB11.SA": 25, "yf:GC=F": 25 } };
let ca = guarda.ler("cart", { pesos: MODELOS["60% renda fixa, 40% bolsas"], anos: 5, rebal: "anual" });
function vCarteira() {
  const saida = h("div"), ls = h("div"), roda = () => { guarda.gravar("cart", ca); carrega(saida, async () => {
    const ids = Object.keys(ca.pesos); if (!ids.length) return h("p", { className: "bloco" }, "Acrescente ao menos um investimento."); const r = await api("/api/carteira", { pesos: ca.pesos, ...faixaDe(ca), rebal: ca.rebal }), m = r.carteira, dif = m.liquido - m.cdi_liquido;
    return [h("section", { className: "bloco" }, h("div", { className: "tres" }, [["A carteira rendeu, sem IR", pct(m.liquido, 1), `${pct(m.liquido_aa)} ao ano; ${pct(m.total, 1)} antes do imposto`], ["Contra um CDB de 100% do CDI", (dif >= 0 ? "+" : "−") + nf(Math.abs(dif * 100), 1) + " p.p.", `ele rendeu ${pct(m.cdi_liquido, 1)} sem IR`], ["Pior queda no caminho", pct(m.queda_max, 1), m.queda_max < -.1 ? "você teria aguentado sem vender?" : "caminho tranquilo"]].map(([t, g, d]) => h("div", {}, h("div", { className: "sub" }, t), h("div", { className: "g" }, g), h("div", { className: "peq" }, d)))),
      h("h3", {}, `Quanto R$ 100 viraram de ${dia(r.inicio)} a ${dia(r.fim)}, antes do imposto`), cortado(r),
      linhas([["__c", "Sua carteira", 0], ["cdi", "CDB 100% do CDI", 1], ["ipca", "Inflação", 2]].map(([k, n, c]) => ({ nome: n, cor: cor(c), pts: r.datas.map((d, i) => [ms(d), r.series[k][i] * 100]) })), { fmt: brl, fmtEixo: brl0, titulo: "Carteira contra CDI e IPCA" }),
      tabela([{ n: "", t: 1 }, "Peso", "Peso no fim", "Ao ano", "Acima da inflação", "Sobe e desce", "Pior queda"], [["Sua carteira", "100%", "100%", m], ...r.componentes.map(c => [nomeAtivo(c.id), pct(c.peso, 0), pct(c.peso_final, 0), c])].map(([a, b, c, x], i) => [i ? a : h("b", {}, a), b, c, pct(x.aa), pct(x.real_aa), pct(x.vol, 1), pct(x.queda_max, 1)])), h("p", { className: "peq", style: "margin-top:10px" }, "Imposto estimado com as regras de hoje, inclusive o das vendas para rebalancear. Não conta a isenção mensal de ações nem compensa prejuízos.")),
      ids.length > 1 && h("details", { className: "bloco" }, h("summary", {}, "Eles sobem e caem juntos?"), h("p", { className: "sub", style: "margin-top:8px" }, "1 = andam sempre juntos; 0 = sem relação; negativo = um compensa o outro. Quanto menor, mais a mistura protege."), tabela(["", ...r.componentes.map(c => nomeAtivo(c.id))], r.componentes.map((c, i) => [nomeAtivo(c.id), ...r.correlacao[i].map(v => v == null ? "–" : h("span", { className: "sel", style: `background:rgba(var(${v >= 0 ? "--polo-a" : "--polo-b"}),${Math.abs(v) * .38})` }, nf(v)))])))]; }); };
  const poeId = id => { ca.pesos[id] ??= 10; pinta(); roda(); };
  const pinta = () => { const tot = Object.values(ca.pesos).reduce((a, b) => a + b, 0);
    poe(ls, h("ul", { className: "pesos" }, Object.entries(ca.pesos).map(([id, p]) => h("li", {}, h("span", {}, nomeAtivo(id)), h("input", { type: "range", min: 0, max: 100, step: 5, value: p, "aria-label": "Peso de " + nomeAtivo(id), oninput: e => e.target.nextSibling.firstChild.value = e.target.value, onchange: e => { ca.pesos[id] = +e.target.value; pinta(); roda(); } }), h("span", {}, h("input", { className: "n curto", inputMode: "decimal", value: p, "aria-label": "Peso em %", onchange: e => { const v = lerNum(e.target.value); if (v >= 0) { ca.pesos[id] = v; pinta(); roda(); } } }), " %"), h("button", { type: "button", className: "l", onclick: () => { delete ca.pesos[id]; pinta(); roda(); } }, "tirar")))),
      h("p", { className: "peq" }, Math.abs(tot - 100) < .01 ? "Soma 100%." : `A soma dá ${nf(tot, 0)}%; a conta ajusta para 100%.`),
      h("div", { className: "form" }, h("label", { className: "c" }, "Acrescentar da lista", h("select", { onchange: e => e.target.value && poeId(e.target.value) }, h("option", { value: "" }, "Escolha…"), cat.ativos.filter(a => !(a.id in ca.pesos) && a.grupo !== "Referência").map(a => h("option", { value: a.id }, a.nome)))), escolha("Voltar aos pesos originais", [["anual", "Uma vez por ano"], ["mensal", "Todo mês"], ["nunca", "Nunca"]], ca.rebal, v => { ca.rebal = v; roda(); }))); };
  poe(tela, h("h1", {}, "E se eu misturasse?"), h("p", { className: "sub" }, "Divida o dinheiro entre investimentos e veja como teria ido no passado. O CDI aqui é um CDB que paga 100% dele; para 110% ou outra taxa, use Acrescentar."), h("div", { className: "bloco" }, periodo(ca, roda), h("div", { className: "esc", style: "margin:14px 0" }, h("span", { className: "peq", style: "align-self:center" }, "Começar de:"), Object.entries(MODELOS).map(([n, p]) => h("button", { type: "button", onclick: () => { ca.pesos = { ...p }; pinta(); roda(); } }, n))), ls, acrescenta(poeId)), saida); pinta(); roda();
}

/* ---------- Simular ---------- */
let si = guarda.ler("sim", null), siTab = { ord: "Típico", dir: -1 };
function vSimular() {
  si ||= { rec: .3, vs: null, pd: {}, rv: [["Bolsa Brasil (BOVA11)", "yf:BOVA11.SA", "etf", .16], ["Bolsa EUA em reais (IVVB11)", "yf:IVVB11.SA", "etf", .15], ["Fundos imobiliários (XFIX11)", "yf:XFIX11.SA", "fii", .15, .09]].map(([nome, ativo, classe, retorno, dy]) => ({ nome, ativo, classe, retorno, vol: null, dy: dy || 0, on: true })) };
  if (cat.web) si.rv = si.rv.filter(a => a.vol != null || cat.ativos.some(c => c.id === a.ativo));
  const saida = h("div"), rvs = h("div"), pds = h("div"), ult = {}, roda = () => { guarda.gravar("sim", si); carrega(saida, async () => {
    const at = ofertas.filter(o => o.ativo), r = await api("/api/simular", { valor: pr.valor, meses: pr.meses, cenario: cenarioDe(), recuperacao: si.rec, vol_selic: si.vs, ofertas: at.map(o => ({ ...o, pd: si.pd[o.id] })), rv: si.rv.filter(a => a.on) });
    const P = r.produtos, mx = k => P.reduce((a, b) => b[k] > a[k] ? b : a), a = mx("p50"), b = mx("cauda"), c = mx("melhor");
    for (const p of P) if (p.vol != null) ult[p.nome] = p.vol; pintaRv();
    poe(pds, h("div", { className: "form" }, at.filter(o => o.tipo !== "TESOURO" && P.some(p => p.nome === o.nome && p.pd != null)).map(o => campo(o.nome, nf(P.find(p => p.nome === o.nome).pd * 100, 1), v => { si.pd[o.id] = v == null ? null : v / 100; roda(); }, { cl: "curto" })), campo("Sem FGC, recupera (%)", nf(si.rec * 100, 0), v => { si.rec = (v ?? 0) / 100; roda(); }, { cl: "curto" })));
    return [semente(r.da_semente), h("section", { className: "bloco" }, h("div", { className: "tres" }, [["Rende mais no caso típico", a, `${brl0(a.p50)} no fim`], ["Protege mais se der errado", b, `${brl0(b.cauda)} na média dos 5% piores casos`], ["Fica em 1º mais vezes", c, `em ${pct(c.melhor, 0)} das simulações`]].map(([t, p, d]) => h("div", {}, h("div", { className: "sub" }, t), h("div", { className: "g" }, p.nome), h("div", { className: "peq" }, d)))),
      h("p", { className: "peq", style: "margin:14px 0 0" }, "Vale só para as premissas desta tela. Se a ordem muda quando você mexe nelas, não há vencedor claro.")),
      h("section", { className: "bloco" }, h("h2", {}, `Como ${brl0(pr.valor)} podem terminar em ${pr.meses} meses`), h("p", { className: "sub" }, `${nf(r.sims, 0)} futuros sorteados, já sem imposto. O ponto é o caso típico; a barra tem metade dos casos; a linha fina, 90%.`),
        faixas([...P].sort((x, y) => y.p50 - x.p50), { fmt: brl0, refs: [{ nome: "empata com a inflação", v: r.ipca50 }] }),
        tabelaOrd(siTab, [{ n: "Investimento", t: 1, v: p => p.nome, f: p => p.nome }, { n: "5% piores", v: p => p.cauda, f: p => brl0(p.cauda), aj: "cauda" }, { n: "Típico", v: p => p.p50, f: p => h("b", {}, brl0(p.p50)) }, { n: "Se for bem", v: p => p.p95, f: p => brl0(p.p95) }, { n: "Ganha de um CDB comum", v: p => p.bate_cdi, f: p => pct(p.bate_cdi, 0), aj: "regua" }, { n: "Perde da inflação", v: p => p.perde_ipca, cresce: 1, f: p => pct(p.perde_ipca, 0) }, { n: "Termina no prejuízo", v: p => p.perde_nominal, cresce: 1, f: p => pct(p.perde_nominal, p.perde_nominal && p.perde_nominal < .01 ? 1 : 0) }], P),
        r.fora.length > 0 && h("p", { className: "peq", style: "margin-top:10px" }, "Ficaram de fora: ", r.fora.map(f => `${f.nome} (${f.motivo})`).join(" ")))]; }); };
  const pintaRv = () => poe(rvs, si.rv.map(a => h("div", { className: "form", style: "margin-top:8px" }, h("label", { className: "ck", style: "width:245px;height:36px" }, h("input", { type: "checkbox", checked: a.on, onchange: e => { a.on = e.target.checked; roda(); } }), a.nome), campo("Rende por ano (%)", nf(a.retorno * 100, 1), v => { a.retorno = (v ?? 0) / 100; roda(); }, { cl: "curto" }), campo(a.vol == null ? "Sobe e desce (%), medido" : "Sobe e desce (%), seu", a.vol != null ? nf(a.vol * 100, 1) : ult[a.nome] != null ? nf(ult[a.nome] * 100, 1) : "", v => { a.vol = v == null ? null : v / 100; roda(); }, { dica: "medir", cl: "curto" }), a.classe === "fii" && campo("Dividendos por ano (%)", nf(a.dy * 100, 1), v => { a.dy = (v ?? 0) / 100; roda(); }, { cl: "curto" }), a.livre && h("button", { className: "l", style: "height:36px", onclick: () => { si.rv = si.rv.filter(x => x !== a); pintaRv(); roda(); } }, "tirar"))));
  const cod = h("input", { placeholder: "Ex.: PETR4, HGLG11", "aria-label": "Código" }), cls = h("select", { "aria-label": "Tipo" }, [["acao", "Ação"], ["fii", "FII"], ["etf", "ETF"], ["cripto", "Cripto"]].map(([a, b]) => h("option", { value: a }, b)));
  poe(tela, h("h1", {}, "E se o futuro for diferente?"), h("p", { className: "sub" }, "A tela Comparar usa um cenário só. Aqui o computador sorteia milhares, com juros, inflação, bolsa e calote variando, para os papéis da sua lista e a bolsa."),
    h("div", { className: "bloco" }, premissas(roda, campo("Oscilação da Selic (pontos por ano)", si.vs == null ? "" : nf(si.vs * 100, 1), v => { si.vs = v == null ? null : v / 100; roda(); }, { cl: "curto", dica: "medida" })),
      h("details", {}, h("summary", {}, "Bolsa: quanto você acha que ela vai render"), h("p", { className: "peq", style: "margin-top:8px" }, "Ninguém sabe. Os números iniciais são um chute um pouco acima dos juros de hoje. O sobe e desce é medido nos últimos 10 anos."), rvs, h("form", { className: "form", style: "margin-top:12px", onsubmit: e => { e.preventDefault(); const id = codigo(cod.value); if (id) { si.rv.push({ nome: id.slice(3).replace(".SA", ""), ativo: id, classe: cls.value, retorno: .16, vol: null, dy: cls.value === "fii" ? .09 : 0, on: true, livre: true }); cod.value = ""; pintaRv(); roda(); } } }, cod, cls, h("button", {}, "Acrescentar"))),
      h("details", {}, h("summary", {}, "Chance de cada banco quebrar"), h("p", { className: "peq", style: "margin:8px 0" }, "Por ano, em %. É premissa deste lab, não estimativa de mercado: 0,2% para banco com números folgados, 1% para atenção ou sem dado, 5% para alerta grave."), pds)), saida); pintaRv(); roda();
}

/* ---------- Calculadoras ---------- */
let cq = { aba: "equiv", papel: "LCI", idx: "CDI_PCT", taxa: .9, meses: 24, novo: null, inv: { papel: "CDB", idx: "CDI_PCT", taxa: 1.1 }, invIds: ["livre"], ini: 1000, ap: 500, anos: 10, corrige: true, meta: 200000, renda: 5000, anosRenda: 30, depois: null, mc: .13, mv: .14, venc: "2032-01-01", ...guarda.ler("calc2", {}) };
const ABAS = [["equiv", "Taxa equivalente"], ["juntar", "Juntar todo mês"], ["meta", "Chegar a um valor"], ["renda", "Viver de renda"], ["marca", "Vender antes da hora"]];
const PAPEIS = [["LCI", "LCI, LCA, CRI ou CRA"], ["CDB", "CDB ou Tesouro"], ["DEB_INC", "Debênture incentivada"]], TRIBP = { LCI: "incentivado", CDB: "regressivo", DEB_INC: "isento" };
function vCalc() {
  const area = h("div"), grava = () => guarda.gravar("calc2", cq);
  const quadro = (tit, sub, campos, f) => { const s = h("div", { className: "saida" }), r = () => { grava(); carrega(s, f); }; poe(area, h("section", { className: "bloco" }, h("h2", {}, tit), h("p", { className: "sub" }, sub), campos(r), s)); r(); };
  const n = (rot, k, r, p = 1, d = 2, cl) => campo(rot, nf(cq[k] * p, d), v => { if (v == null) return; cq[k] = v / p; r(); }, { cl });
  const cen = () => ({ cenario: cenarioDe() }), meses = () => Math.max(1, Math.round(cq.anos * 12));
  /* escolha do investimento: taxa livre ou papéis da lista de Comparar */
  const investir = (r, varios) => { const c = h("div"), p = () => { const ops = [["livre", "Taxa que eu escolher"], ...ofertas.filter(o => o.ativo).map(o => [o.id, o.nome])]; cq.invIds = cq.invIds.filter(i => ops.some(o => o[0] === i)); if (!cq.invIds.length) cq.invIds = ["livre"]; if (!varios) cq.invIds = cq.invIds.slice(0, 1);
      poe(c, h("p", { className: "peq", style: "margin:14px 0 6px" }, varios ? "Aplicando em (escolha até 4 para comparar):" : "Aplicando em:"), h("div", { className: "esc" }, ops.map(([i, t]) => h("button", { type: "button", "aria-pressed": String(cq.invIds.includes(i)), onclick: () => { if (!varios) cq.invIds = [i]; else if (cq.invIds.includes(i)) cq.invIds = cq.invIds.filter(x => x !== i); else if (cq.invIds.length < 4) cq.invIds.push(i); p(); r(); } }, t))), cq.invIds.includes("livre") && h("div", { style: "margin-top:10px" }, sobMedida(cq.inv, r))); }; p(); return c; };
  const invs = () => cq.invIds.map(i => i === "livre" ? comoOferta(cq.inv) : ofertas.find(o => o.id === i)).filter(Boolean).map(o => ({ ...o, vencimento: null, emissao: null }));
  const T = {
    equiv: () => { cq.novo ??= hojeISO() >= "2027-01-01"; quadro("Quanto outro papel precisa pagar para empatar?", "Para comparar um papel isento com um que paga imposto.", r => { const c = h("div", { className: "form" }), p = () => poe(c, escolha("Tenho", PAPEIS, cq.papel, v => { cq.papel = v; p(); r(); }), escolha("que rende", IDX, cq.idx, v => { cq["t_" + cq.idx] = cq.taxa; cq.idx = v; cq.taxa = cq["t_" + v] ?? { CDI_PCT: .9, PRE: .12, IPCA_MAIS: .06 }[v]; p(); r(); }), n({ CDI_PCT: "% do CDI", PRE: "Taxa ao ano (%)", IPCA_MAIS: "Acima do IPCA (%)" }[cq.idx], "taxa", r, 100, 2, "curto"), n("Por quantos meses", "meses", r, 1, 0, "curto"), escolha("Títulos emitidos", [["", "até 31/12/2026"], ["1", "a partir de 2027"]], cq.novo ? "1" : "", v => { cq.novo = !!v; r(); })); p(); return c; }, async () => {
      const x = await api("/api/calc", { qual: "equivalencia", tipo_taxa: cq.idx, taxa: cq.taxa, trib: TRIBP[cq.papel], emissao: cq.novo ? "2027-01-04" : "2026-12-31", meses: Math.round(cq.meses), ...cen() }), por = t => x.linhas.find(l => l.trib === t), meu = TRIBP[cq.papel], alvo = meu === "regressivo" ? "incentivado" : "regressivo", nomeA = alvo === "regressivo" ? "um CDB" : "uma LCI ou LCA", k = { CDI_PCT: "cdi_pct", PRE: "pre", IPCA_MAIS: "ipca" }[cq.idx], inv = 10000;
      return [h("p", { className: "resposta" }, `${PAPEIS.find(p => p[0] === cq.papel)[1]} de ${rotTaxa(cq.idx, cq.taxa)} rende igual a ${nomeA} de `, h("b", {}, rotTaxa(cq.idx, +por(alvo)[k].toFixed(4))), "."),
        h("div", { className: "dois" }, h("div", {}, h("h3", {}, `A conta, com ${brl0(inv)} por ${nf(cq.meses, 0)} meses`), h("dl", { className: "conta" }, [["Rende antes do imposto", brl(inv * x.bruto)], [`Imposto de renda (${pct(x.aliquota, 1)} do rendimento)`, brl(-inv * x.imposto)], ["Fica com você", brl(inv * x.liquido)], ["Por ano, líquido", pct(x.liquido_aa)]].map(([a, b]) => [h("dt", {}, a), h("dd", {}, b)]))),
          h("div", {}, h("h3", {}, "O mesmo ganho, em cada tipo de taxa"), tabela(["", "% do CDI", "Prefixado", "IPCA +"], [["CDB ou Tesouro", "regressivo"], ["LCI, LCA, CRI, CRA", "incentivado"]].map(([a, t]) => { const l = por(t); return [`${a} (${l.aliquota ? "IR de " + pct(l.aliquota, Math.round(l.aliquota * 1000) % 10 ? 1 : 0) : "isento"})`, nf(l.cdi_pct * 100, 1) + "%", pct(l.pre), pct(l.ipca)]; })))),
        h("h3", {}, "O prazo muda a resposta"), h("p", { className: "peq" }, "O IR do CDB cai com o tempo, então a vantagem do papel isento diminui."), tabela(["", ...x.prazos.map(p => p.meses < 12 ? p.meses + " meses" : p.meses / 12 + (p.meses > 12 ? " anos" : " ano"))], [[(alvo === "regressivo" ? "CDB" : "LCI ou LCA") + " que empata", ...x.prazos.map(p => nf(p[alvo === "regressivo" ? "cdb" : "lci"] * 100, 1) + "% do CDI")]])]; }); },
    juntar: () => quadro("Quanto vira se eu aplicar todo mês?", "Compare investimentos com o mesmo aporte. Cada depósito tem o próprio prazo de imposto, como na vida real.", r => h("div", {}, h("div", { className: "form" }, n("Começo com (R$)", "ini", r), n("Aplico por mês (R$)", "ap", r), n("Por quantos anos", "anos", r, 1, 1, "curto"), h("label", { className: "ck", style: "height:36px" }, h("input", { type: "checkbox", checked: cq.corrige, onchange: e => { cq.corrige = e.target.checked; r(); } }), "Aumentar o aporte com a inflação")), investir(r, true)), async () => {
      const x = await api("/api/calc", { qual: "juntar", meses: meses(), inicial: cq.ini, aporte: cq.ap, corrige: cq.corrige, ofertas: invs(), ...cen() }), L = [...x.linhas].sort((a, b) => b.liquido - a.liquido), a = L[0], inv = x.investido.at(-1), eixo = x.datas.map(ms);
      return [h("p", { className: "resposta" }, `Você põe ${brl0(inv)} e fica com `, h("b", {}, brl0(a.liquido)), ` em ${a.nome.replace(/\.$/, "")}. Isso compra o que `, h("b", {}, brl0(a.real)), " compram hoje."),
        linhas([...x.linhas.map((l, i) => ({ nome: l.nome, cor: cor(i), pts: l.pontos.map((v, j) => [eixo[j], v]) })), ...(x.linhas.length < 4 ? [{ nome: "O que você pôs", cor: "var(--tinta2)", pts: x.investido.map((v, j) => [eixo[j], v]) }] : [])], { fmt: brl, fmtEixo: brl0, alt: 280, titulo: "Evolução do patrimônio" }),
        tabela([{ n: "Investimento", t: 1 }, "Você põe", "Imposto", "Fica com você", "Em dinheiro de hoje"], L.map(l => [l.nome, brl0(inv), brl0(l.imposto), h("b", {}, brl0(l.liquido)), brl0(l.real)])),
        L.some(l => l.fora_fgc > 0) && h("div", { className: "aviso" }, "Em algum momento o saldo passa de R$ 250 mil, o limite do FGC por banco. Nessa altura, divida entre bancos."), h("p", { className: "peq", style: "margin-top:10px" }, "Supõe a mesma taxa em todos os depósitos e renovação quando vencer. Prefixado de hoje pode não existir daqui a 5 anos.")]; }),
    meta: () => quadro("Quanto aplicar por mês para chegar lá?", "O valor é em dinheiro de hoje; a conta sobe a meta com a inflação.", r => h("div", {}, h("div", { className: "form" }, n("Quero ter (R$)", "meta", r), n("em quantos anos", "anos", r, 1, 1, "curto"), n("Já tenho (R$)", "ini", r), h("label", { className: "ck", style: "height:36px" }, h("input", { type: "checkbox", checked: cq.corrige, onchange: e => { cq.corrige = e.target.checked; r(); } }), "Aumentar o aporte com a inflação")), investir(r)), async () => {
      const x = await api("/api/calc", { qual: "meta", meses: meses(), quero: cq.meta, inicial: cq.ini, corrige: cq.corrige, ofertas: invs(), ...cen() });
      return x.aporte === 0 ? h("p", { className: "resposta" }, "O que você já tem chega lá sozinho.") : [h("p", { className: "resposta" }, "Aplique ", h("b", {}, brl(x.aporte) + " por mês"), cq.corrige ? ", subindo com a inflação." : "."), h("p", {}, `No fim serão ${brl0(x.alvo)}, que compram o que ${brl0(cq.meta)} compram hoje. Desse total, ${brl0(x.investido)} saem do seu bolso e ${brl0(x.alvo - x.investido)} são rendimento líquido.`)]; }),
    renda: () => quadro("Quanto juntar para receber uma renda por mês?", "Primeiro você junta; depois o dinheiro trabalha e você saca todo mês. A renda é em dinheiro de hoje e sobe com a inflação.", r => h("div", {}, h("div", { className: "form" }, n("Quero receber por mês (R$)", "renda", r), n("Começando daqui a (anos)", "anos", r, 1, 1, "curto"), n("Já tenho (R$)", "ini", r), n("Por quantos anos receber", "anosRenda", r, 1, 0, "curto"), campo("Rendimento na aposentadoria (% ao ano)", cq.depois == null ? "" : nf(cq.depois * 100), v => { cq.depois = v == null ? null : v / 100; r(); }, { cl: "curto", dica: "auto" })), investir(r)), async () => {
      const x = await api("/api/calc", { qual: "renda", meses: meses(), por_mes: cq.renda, anos: cq.anosRenda, inicial: cq.ini, corrige: cq.corrige, depois: cq.depois, ofertas: invs(), ...cen() }), cart = (t, d, p) => h("div", {}, h("div", { className: "sub" }, t), p ? [h("div", { className: "g" }, brl0(p.capital)), h("div", { className: "peq" }, d), h("p", { style: "margin-top:8px" }, p.aporte > 0 ? ["Para chegar lá: ", h("b", {}, brl(p.aporte) + " por mês")] : "O que você já tem chega lá sozinho.")] : [h("div", { className: "g" }, "Não dá"), h("div", { className: "peq" }, "Esse investimento não ganha da inflação: sacar o rendimento faria o dinheiro perder valor.")]);
      return [h("div", { className: "tres", style: "margin-top:18px" }, cart("Viver só do rendimento", "O dinheiro não acaba e fica para a família.", x.sempre), cart(`Gastar tudo em ${nf(cq.anosRenda, 0)} anos`, "Precisa de menos, mas zera no fim.", x.prazo), h("div", {}, h("div", { className: "sub" }, "O que você já tem renderia"), h("div", { className: "g" }, brl(x.ja_rende)), h("div", { className: "peq" }, `por mês, daqui a ${nf(cq.anos, cq.anos % 1 ? 1 : 0)} anos, sem novos depósitos`))),
        h("h3", {}, "De onde vem o número"), h("dl", { className: "conta" }, [["O investimento rende", pct(x.bruto_aa) + " ao ano"], [`Menos imposto de renda (${pct(x.aliquota, 0)})`, pct(x.liquido_aa)], [`Menos a inflação (${pct(x.ipca)})`, pct(x.real_aa) + " que dá para sacar"], x.sempre && ["Valor na data, já com a inflação", brl0(x.sempre.capital_na_data)]].filter(Boolean).map(([a, b]) => [h("dt", {}, a), h("dd", {}, b)])), h("p", { className: "peq", style: "margin-top:10px" }, "Valores em dinheiro de hoje. É uma conta com taxa constante: anos ruins no começo da aposentadoria pesam mais do que ela mostra, então deixe folga.")]; }),
    marca: () => quadro("E se eu precisar vender antes do vencimento?", "Prefixado e IPCA+ têm preço que sobe e desce. Se os juros do mercado subirem depois da compra, o seu título vale menos na venda.", r => h("div", { className: "form" }, n("Comprei a (% ao ano)", "mc", r, 100, 2, "curto"), n("Hoje o mercado paga (%)", "mv", r, 100, 2, "curto"), campo("Vencimento", cq.venc, v => { cq.venc = v; r(); }, { tipo: "date" })), async () => {
      const x = await api("/api/calc", { qual: "marcacao", compra: cq.mc, venda: cq.mv, venc: cq.venc }), v = x.variacao; return [h("p", { className: "resposta" }, Math.abs(v) < 1e-6 ? "Na mesma taxa, você vende sem perda nem ganho extra." : [`Vendendo hoje, você ${v < 0 ? "perde" : "ganha"} `, h("b", {}, pct(Math.abs(v))), " em relação ao que já tinha acumulado."]), h("p", {}, "Segurando até o vencimento, nada muda: você recebe a taxa que contratou."), tabela(["Se os juros mudarem", ...x.tabela.map(t => (t.choque > 0 ? "+" : "−") + nf(Math.abs(t.choque * 100), 1) + " p.p.")], [["o preço muda", ...x.tabela.map(t => pct(t.variacao, 1))]])]; }) };
  const abre = k => { cq.aba = T[k] ? k : "equiv"; grava(); T[cq.aba](); };
  poe(tela, h("h1", {}, "Calculadoras"), segmento(ABAS, cq.aba, abre, "Calculadora"), area, h("details", { className: "bloco" }, h("summary", {}, "Cenário de juros usado nas contas"), premissas(() => abre(cq.aba), [], true))); abre(cq.aba);
}

/* ---------- Emissores ---------- */
let bq = "", bt = { ord: "Tamanho", dir: -1 }, bpap = { ord: "Taxa", dir: -1 };
const grana = v => v == null ? "–" : (v < 0 ? "−" : "") + (Math.abs(v) >= 1e12 ? "R$ " + nf(Math.abs(v) / 1e12, 2) + " tri" : Math.abs(v) >= 1e9 ? "R$ " + nf(Math.abs(v) / 1e9, 1) + " bi" : "R$ " + nf(Math.abs(v) / 1e6, 0) + " mi");
const tri = r => r ? `${r.slice(4)}/${r.slice(0, 4)}` : "";
function vEmissores(cod) {
  if (cod) return umEmissor(cod);
  const saida = h("div"), roda = () => carrega(saida, async () => { const r = await api("/api/bancos?q=" + encodeURIComponent(bq));
    return h("section", { className: "bloco" }, h("h2", {}, bq ? `Resultados para "${bq}"` : "Maiores instituições"), r.bancos.length ? [h("p", { className: "sub" }, `Clique numa instituição para ver tudo sobre ela. Balanços de ${tri(r.bancos[0].ref)}.`), tabelaOrd(bt, [{ n: "Instituição", t: 1, v: b => b.nome, f: b => [h("a", { href: "#emissores/" + b.cod }, bonito(b.nome)), h("br"), h("span", { className: "peq" }, `${b.segmento || ""}, ${b.situacao_nome}`)] }, { n: "Situação", t: 1, v: b => ({ bom: 0, atencao: 1, sem_dado: 2, grave: 3 })[b.avaliacao.nivel], f: b => selBanco(b.avaliacao) }, { n: "Basileia", v: b => b.basileia, f: b => b.basileia == null ? "–" : pct(b.basileia, 1), aj: "basileia" }, { n: "Lucro", v: b => b.lucro, f: b => grana(b.lucro) }, { n: "Patrimônio", v: b => b.pl, f: b => grana(b.pl) }, { n: "Tamanho", v: b => b.ativo, f: b => grana(b.ativo) }], r.bancos, { clica: b => location.hash = "emissores/" + b.cod })] : h("p", {}, r.falhas.some(f => /IF/.test(f.fonte)) ? "O Banco Central não respondeu. Tente atualizar no Painel." : "Nada encontrado. Se o nome está certo e não aparece aqui, a instituição pode não ser autorizada pelo Banco Central: não aplique antes de esclarecer.")); });
  let tmr; const i = h("input", { type: "search", placeholder: "Nome do banco ou financeira", value: bq, "aria-label": "Buscar emissor", oninput: () => { clearTimeout(tmr); tmr = setTimeout(() => { bq = i.value.trim(); roda(); }, 350); } });
  poe(tela, h("h1", {}, "O banco é de verdade? Consegue pagar?"), h("p", { className: "sub" }, "Procure quem está por trás do CDB ou da LCI antes de olhar para a taxa."), i, saida,
    h("details", { className: "bloco" }, h("summary", {}, "Como confirmar que um título é real"), h("ul", {}, ["O emissor aparece nesta busca como autorizado. Em liquidação, não há emissão nova legítima.", "Depois da compra, o papel aparece no seu CPF na Área do Investidor da B3. Se o banco usar outra registradora, peça o comprovante com o código do ativo.", "CRI, CRA e debênture têm oferta registrada na CVM: procure o código e leia quem são os devedores.", "Tesouro só existe no Tesouro Direto, no seu CPF. Ninguém vende Tesouro com taxa especial.", "O dinheiro vai para a corretora ou o banco autorizado, nunca para uma pessoa ou intermediário."].map(t => h("li", {}, t)))),
    h("details", { className: "bloco" }, h("summary", {}, "O que esses números não mostram"), h("p", { style: "margin-top:8px" }, "Balanço é retrato de meses atrás e pode ter erro ou maquiagem. Basileia alta não garante pagamento. Por isso o limite do FGC pesa mais que o selo: R$ 250 mil por CPF e grupo, somando juros, e R$ 1 milhão a cada 4 anos."), h("p", {}, "O FGC paga, mas demora. No caso Master, os primeiros pagamentos saíram 62 dias depois, e o dinheiro não rende nesse intervalo."))); roda();
}
function umEmissor(cod) {
  const saida = h("div"); poe(tela, h("p", {}, h("a", { href: "#emissores" }, "← Todos os emissores")), saida);
  carrega(saida, async () => {
    const r = await api("/api/banco?cod=" + encodeURIComponent(cod)), b = r.banco, H = r.historico, u = H.at(-1), a1 = H.at(-5), cresc = (k) => a1?.[k] && u?.[k] ? ` (${u[k] >= a1[k] ? "+" : "−"}${nf(Math.abs(u[k] / a1[k] - 1) * 100, 0)}% em 1 ano)` : "";
    return [h("h1", {}, bonito(b.nome)), h("p", { className: "sub" }, [b.nome, b.segmento, b.situacao_nome, b.uf, "código " + b.cod].filter(Boolean).join(", ")),
      h("section", { className: "bloco" }, h("div", { className: "linha" }, selBanco(b.avaliacao), h("span", {}, b.avaliacao.motivos.join(" "))),
        h("dl", { className: "ficha", style: "margin-top:14px" }, [["Basileia", b.basileia == null ? "–" : pct(b.basileia, 1)], ["Lucro publicado", grana(b.lucro)], ["Patrimônio", grana(b.pl) + cresc("pl")], ["Tamanho (ativos)", grana(b.ativo) + cresc("ativo")], ["Dinheiro captado", grana(b.captacoes) + cresc("captacoes")], ["Empréstimos", grana(b.credito) + cresc("credito")], b.ativo && b.pl > 0 && ["Ativos para cada R$ 1 próprio", "R$ " + nf(b.ativo / b.pl, 1)]].filter(Boolean).map(([a, c]) => h("div", {}, h("dt", {}, a), h("dd", {}, c)))), h("p", { className: "peq", style: "margin-top:12px" }, `Balanço de ${tri(b.ref)}${b.congl ? ", do grupo inteiro" : ""}. Fonte: IF.data, Banco Central.`)),
      H.filter(x => x.basileia != null).length > 2 && h("section", { className: "bloco" }, h("h2", {}, "A folga de capital está subindo ou caindo?"), h("p", { className: "sub" }, "Índice de Basileia por trimestre. A referência é 10,5%."), linhas([{ nome: "Basileia", cor: cor(0), pts: H.filter(x => x.basileia != null).map(x => [Date.UTC(+x.ref.slice(0, 4), +x.ref.slice(4), 0), x.basileia * 100]) }, { nome: "Referência 10,5%", cor: "var(--tinta2)", pts: H.filter(x => x.basileia != null).map(x => [Date.UTC(+x.ref.slice(0, 4), +x.ref.slice(4), 0), 10.5]) }], { fmt: v => nf(v, 1) + "%", fmtEixo: v => nf(v, 0) + "%", alt: 230, pontos: true, titulo: "Basileia" }),
        tabela(["Trimestre", "Basileia", "Lucro", "Patrimônio", "Ativos", "Captado", "Empréstimos"], [...H].reverse().map(x => [tri(x.ref), x.basileia == null ? "–" : pct(x.basileia, 1), grana(x.lucro), grana(x.pl), grana(x.ativo), grana(x.captacoes), grana(x.credito)])), h("p", { className: "peq", style: "margin-top:8px" }, "O lucro pode vir somado desde o início do semestre; compare com o mesmo trimestre do ano anterior.")),
      r.falhou && !H.length && h("div", { className: "aviso" }, "O Banco Central não respondeu com os trimestres anteriores. Recarregue em alguns minutos."),
      h("section", { className: "bloco" }, h("h2", {}, r.papeis.length ? `${r.papeis.length} papéis deste ${b.congl ? "grupo" : "banco"} no Open Finance` : "Nenhum papel deste banco no Open Finance"), r.papeis.length ? tabelaOrd(bpap, [{ n: "Papel", t: 1, v: l => l.tipo, f: l => [h("b", {}, l.tipo), " ", bonito(l.emissor)] }, { n: "Onde comprar", t: 1, v: l => l.marcas[0], f: l => l.marcas.slice(0, 2).join(", ") }, { n: "Taxa", v: l => l.tipica * (l.indexador === "CDI_PCT" ? 1 : 10), f: l => rotTaxa(l.indexador, l.tipica) }, { n: "Vence em", t: 1, v: l => l.prazo, f: l => FAIXA[l.prazo] }, { n: "Resgate", t: 1, v: l => l.resgate, f: l => RESG[l.resgate] }], r.papeis, { max: 15 }) : h("p", {}, "Isso não quer dizer que ele não emita: nem todo banco publica as taxas.")),
      r.grupo.length > 0 && h("details", { className: "bloco" }, h("summary", {}, `Empresas do mesmo grupo (${r.grupo.length})`), h("p", { className: "peq", style: "margin-top:8px" }, "O limite de R$ 250 mil do FGC vale para o grupo inteiro, não para cada empresa."), h("ul", {}, r.grupo.map(g => h("li", {}, linkBanco(g.cod, bonito(g.nome)), h("span", { className: "peq" }, ` ${g.segmento || ""}, ${g.situacao_nome}`)))))];
  });
}

/* ---------- Método ---------- */
function vMetodo() {
  const R = cat.regras, reg = [["IR regressivo", "22,5% até 180 dias, 20% até 360, 17,5% até 720, 15% depois", R.ir_regressivo.conferido], ["IOF", "De 96% do rendimento no 1º dia a zero no 30º", R.iof.conferido], ["LCI, LCA, CRI, CRA, LIG", "Isentos se emitidos e pagos até 31/12/2026; 5% depois", R.ir_incentivado.conferido], ["Bolsa e cripto", "Ação e ETF 15%, FII 20%, cripto 15%; isenção de R$ 20 mil/mês em ações e R$ 35 mil em cripto", R.renda_variavel.conferido], ["FGC", "R$ 250 mil por conglomerado, R$ 1 milhão a cada 4 anos", R.fgc.conferido], ["Custódia do Tesouro", "0,20% ao ano; Selic isenta até R$ 10 mil", R.custodia_tesouro.conferido], ["Poupança", "0,5% ao mês + TR com Selic acima de 8,5%; senão, 70% da Selic + TR", R.poupanca.conferido], ["Basileia", "Referência de 10,5%", R.basileia.conferido], ...Object.values(cat.produtos).filter(p => p.prazo_min_meses).map(p => [p.nome, `Prazo mínimo de ${p.prazo_min_meses} meses` + (p.prazo_min_meses_ipca ? ` (${p.prazo_min_meses_ipca} se corrigida pelo IPCA)` : "") + (p.valor_min ? `, mínimo de ${brl0(p.valor_min)}` : ""), p.conferido])];
  const li = l => h("ul", {}, l.map(t => h("li", {}, t)));
  poe(tela, h("h1", {}, "Como é calculado"), h("section", { className: "bloco" }, h("h2", {}, "O que faz sentido olhar, nesta ordem"), h("ol", {}, ["Quando você vai precisar do dinheiro. Papel que não dá para resgatar a tempo está fora, por melhor que pague.", "Se o emissor existe e se o valor cabe no FGC.", "Quanto sobra depois de imposto e taxas. Compare sempre o líquido, no mesmo prazo.", "Quanto sobra depois da inflação.", "O que acontece se o cenário for outro. Se a ordem muda com 1 p.p. de juros, não há vencedor claro: diversificar prazos e indexadores vale mais que acertar."].map(t => h("li", {}, t)))),
    h("section", { className: "bloco" }, h("h2", {}, "Regras usadas"), h("p", { className: "sub" }, `Arquivo investlab/regras.json, atualizado em ${dia(R.atualizado_em)}.`), tabela([{ n: "Regra", t: 1 }, { n: "Valor", t: 1 }, { n: "Conferido", t: 1 }], reg.map(([a, b, c]) => [a, b, c ? h("span", { className: "peq" }, c) : sel("atencao", "Falta conferir na fonte")]))),
    h("section", { className: "bloco" }, h("h2", {}, "Limites"), li(["CRI, CRA e debêntures costumam pagar juros semestrais e ter preço de mercado. Aqui eles acumulam tudo até o vencimento.", "Títulos do Tesouro com juros semestrais têm o líquido calculado na tela Tesouro, mas não entram no comparador. Renda+ e Educa+ só mostram taxa e histórico.", "O arquivo do Tesouro traz o preço da manhã do último dia útil publicado, não o de agora.", "FIIs: o imposto novo de 5% dentro do fundo não é modelado; ele pode reduzir os dividendos.", "A simulação repete pedaços do histórico real da bolsa, com as quedas em bloco que já aconteceram, mas supõe bolsa independente dos juros. Uma crise inédita pode ser pior.", "Meus investimentos: o valor de um CDB sem resgate diário é o acumulado, não o que a corretora pagaria. Juros semestrais e dividendos já recebidos não entram.", "As taxas da tela Ofertas são as praticadas no mês anterior, não a oferta de hoje. A data exata do vencimento não é publicada, só a faixa.", "Yahoo Finance não é fonte oficial e pode sair do ar ou mudar.", "Imposto de ganho grande em cripto (acima de R$ 5 milhões) e compensação de prejuízo não entram."])));
}

/* ---------- Meus investimentos ---------- */
let posicoes = [], meuTab = { ord: "Vence", dir: 1 }, meuCusto = guarda.ler("custo", 0);
const salvaPos = async novas => { await api("/api/posicoes", { posicoes: novas }); posicoes = novas; };
/* pergunta dentro da página: confirm() e alert() não existem em toda parte */
const pergunta = (t, sim, f) => { poe(janela, h("p", { style: "font-size:17px" }, t), h("footer", {}, h("button", { type: "button", className: "p", onclick: () => { janela.close(); f(); } }, sim), h("button", { type: "button", onclick: () => janela.close() }, "Cancelar"))); janela.showModal(); };
const avisa = t => { poe(janela, h("p", {}, t), h("footer", {}, h("button", { type: "button", className: "p", onclick: () => janela.close() }, "Entendi"))); janela.showModal(); };
function buscaBanco(x, pinta) {
  const lista = h("div"), busca = h("input", { type: "search", placeholder: "Ex.: Inter, C6, Daycoval" }); let tmr;
  busca.addEventListener("input", () => { clearTimeout(tmr); tmr = setTimeout(() => busca.value.trim().length > 1 && carrega(lista, async () => { const r = await api("/api/bancos?q=" + encodeURIComponent(busca.value)); return r.bancos.length ? h("ul", { className: "rank" }, r.bancos.slice(0, 7).map(b => h("li", { className: "linha" }, h("button", { type: "button", className: "l", onclick: () => { x.banco = b.cod; x.banco_nome = b.nome; pinta(); } }, bonito(b.nome)), selBanco(b.avaliacao)))) : h("p", { className: "peq" }, "Nenhum emissor com esse nome no Banco Central. Confira a razão social no documento do título."); }), 300); });
  return h("div", {}, x.banco ? h("p", {}, "Banco emissor: ", h("b", {}, bonito(x.banco_nome || x.banco)), " ", h("button", { type: "button", className: "l", onclick: () => { x.banco = x.banco_nome = null; pinta(); } }, "trocar")) : h("label", { className: "c" }, "Banco emissor (para somar o limite do FGC)", busca), lista);
}
function editaPos(o, depois) {
  const x = o ? { ...o } : { id: novoId(), tipo: "CDB", indexador: "CDI_PCT", taxa: 1, nome: "", data: "", valor: null, classe: "acao" }, corpo = h("div"), msg = h("div"), taxas = { [x.indexador]: x.taxa };
  const tits = () => { const l = cat.tesouro.map(t => [`${t.tipo}|${t.venc}`, `${t.tipo} ${t.venc.slice(0, 4)}`]); const k = `${x.titulo}|${x.vencimento}`; if (x.titulo && !l.some(a => a[0] === k)) l.push([k, `${x.titulo} ${x.vencimento.slice(0, 4)}`]); return [["", "Escolha…"], ...l]; };
  const auto = () => x.tipo === "BOLSA" ? (x.codigo || "").replace(".SA", "") : x.tipo === "TESOURO" ? `${x.titulo || "Tesouro"} ${(x.vencimento || "").slice(0, 4)}` : `${cat.produtos[x.tipo].nome.replace(/ \(.*\)/, "")} ${rotTaxa(x.indexador, x.taxa)} ${x.banco_nome ? bonito(x.banco_nome) : ""}`.replace(/\s+/g, " ").trim();
  const pinta = () => {
    const rf = !["BOLSA", "TESOURO", "POUPANCA"].includes(x.tipo), p = cat.produtos[x.tipo];
    poe(corpo, h("div", { className: "form" }, escolha("Tipo", [...Object.entries(cat.produtos).map(([k, v]) => [k, v.nome]), ["BOLSA", "Ação, FII, ETF ou cripto"]], x.tipo, v => { x.tipo = v; if (v === "POUPANCA") Object.assign(x, { indexador: "POUPANCA", taxa: 0 }); else if (x.indexador === "POUPANCA" || !x.indexador) Object.assign(x, { indexador: "CDI_PCT", taxa: 1 }); if (v !== "TESOURO" && x.titulo) { x.titulo = null; x.vencimento = null; } pinta(); }),
      x.tipo === "TESOURO" && escolha("Título", tits(), x.titulo ? `${x.titulo}|${x.vencimento}` : "", v => { [x.titulo, x.vencimento] = v ? v.split("|") : [null, null]; }),
      rf && escolha("Rende", [...IDX, ["CDI_MAIS", "CDI + taxa"]], x.indexador, v => { taxas[x.indexador] = x.taxa; x.indexador = v; x.taxa = taxas[v] ?? PADRAO[v]; pinta(); }),
      rf && campo({ CDI_PCT: "% do CDI", CDI_MAIS: "Taxa acima do CDI (%)", PRE: "Taxa ao ano (%)", IPCA_MAIS: "Taxa acima do IPCA (%)" }[x.indexador], nf(x.taxa * 100), v => { x.taxa = (v ?? 0) / 100; }, { vivo: 1 }),
      x.tipo === "BOLSA" && [escolha("Classe", [["acao", "Ação"], ["fii", "FII"], ["etf", "ETF"], ["cripto", "Cripto"]], x.classe || (x.classe = "acao"), v => x.classe = v), campo("Código", (x.codigo || "").replace(".SA", ""), v => { x.codigo = (codigo(v) || "").replace("yf:", ""); }, { tipo: "text", vivo: 1, dica: "PETR4, BTC-USD" }), campo("Quantidade", x.quantidade != null ? nf(x.quantidade, x.quantidade % 1 ? 6 : 0) : "", v => x.quantidade = v, { vivo: 1 })]),
      h("div", { className: "form" }, campo("Data da aplicação", x.data, v => x.data = v, { tipo: "date" }), campo(x.tipo === "BOLSA" ? "Total pago (R$)" : "Quanto apliquei (R$)", x.valor != null ? nf(x.valor) : "", v => x.valor = v, { vivo: 1 }), rf && campo("Vencimento", x.vencimento, v => x.vencimento = v || null, { tipo: "date" }), rf && h("label", { className: "ck", style: "height:36px" }, h("input", { type: "checkbox", checked: !!x.liquidez_diaria, onchange: e => x.liquidez_diaria = e.target.checked }), "Posso resgatar todo dia")),
      x.tipo === "TESOURO" && h("p", { className: "peq" }, "Fez várias compras do mesmo título? Cadastre uma de cada vez: o imposto depende da data de cada uma."),
      p?.emissor === "banco" && buscaBanco(x, pinta), h("div", { className: "form" }, campo("Nome (se quiser mudar)", x.nome, v => x.nome = v, { tipo: "text", vivo: 1, dica: auto() })), msg,
      h("footer", {}, h("button", { type: "button", className: "p", id: "salvar", onclick: async () => { const y = { ...x, nome: (x.nome || "").trim() || auto() }; try { await salvaPos(o ? posicoes.map(q => q.id === o.id ? y : q) : [...posicoes, y]); janela.close(); depois(); } catch (e) { poe(msg, erro(e)); } } }, "Salvar"), h("button", { type: "button", onclick: () => janela.close() }, "Cancelar")));
  };
  corpo.onkeydown = e => { if (e.key === "Enter" && e.target.matches("input:not([type=search])")) { e.preventDefault(); e.target.dispatchEvent(new Event("change")); corpo.querySelector("#salvar").click(); } };
  pinta(); poe(janela, h("h2", {}, o ? "Editar investimento" : "Novo investimento"), h("p", { className: "sub" }, cat.web ? "Fica guardado só neste navegador. Não é enviado a lugar nenhum." : "Fica guardado só no seu computador."), corpo); janela.showModal();
}
function copiaTudo() {
  const t = h("textarea", { rows: 7, style: "width:100%;font:13px monospace", "aria-label": "Texto da cópia" }), msg = h("div"); t.value = JSON.stringify({ posicoes, ofertas });
  poe(janela, h("h2", {}, "Levar para outro aparelho"), h("p", {}, "Copie este texto e cole na mesma tela do outro aparelho. Também serve de cópia de segurança. Ele traz tudo que você cadastrou: guarde em lugar seguro."), t, msg, h("footer", {}, h("button", { type: "button", className: "p", onclick: async () => { try { await navigator.clipboard.writeText(t.value); poe(msg, h("p", { className: "peq" }, "Copiado.")); } catch { t.select(); poe(msg, h("p", { className: "peq" }, "Aperte Ctrl+C para copiar.")); } } }, "Copiar"),
    h("button", { type: "button", onclick: async () => { try { const d = JSON.parse(t.value); if (!Array.isArray(d.posicoes)) throw 0; await salvaPos(d.posicoes); if (Array.isArray(d.ofertas)) { ofertas = d.ofertas; await salvar(); } janela.close(); vMeus(); } catch (e) { poe(msg, erro(e instanceof Error && !(e instanceof SyntaxError) ? e : new Error("Este texto não é uma cópia do invest-lab."))); } } }, "Usar o texto colado"), h("button", { type: "button", onclick: () => janela.close() }, "Fechar"))); janela.showModal();
}
function vendeOuSegura(p) {
  const x = { papel: "CDB", idx: "CDI_PCT", taxa: 1.1 }, sai = h("div"), est = { meses: p.vencimento ? null : 24, oferta: null };
  const roda = () => carrega(sai, async () => { const r = await api("/api/trocar", { posicao: p, nova: comoOferta(x), ...(est.meses ? { meses: est.meses } : { fim: p.vencimento }), cenario: cenarioDe(), oferta_hoje: est.oferta }), d = r.diferenca, igual = Math.abs(d) < r.fica * .002;
    return [h("p", { className: "resposta" }, igual ? "Dá praticamente no mesmo." : d > 0 ? ["Trocar deixa ", h("b", {}, brl(d) + " a mais"), " no fim."] : ["Segurar deixa ", h("b", {}, brl(-d) + " a mais"), " no fim."]),
      h("dl", { className: "conta" }, [["Se segurar, você termina com", brl(r.fica)], ["Se trocar, você termina com", brl(r.troca)], ["Saindo hoje, cai na conta", brl(r.sai_hoje)], ["Imposto que você adianta", brl(r.imposto_agora)], r.empate_cdi && x.idx === "CDI_PCT" && ["O novo só empata pagando", nf(r.empate_cdi * 100, 1) + "% do CDI"]].filter(Boolean).map(([a, b]) => [h("dt", {}, a), h("dd", {}, b)])),
      r.preso && h("div", { className: "aviso" }, "Este papel não tem resgate diário. Só dá para sair se a corretora comprar de volta, e ela costuma pagar menos que o valor acumulado. Peça a proposta e digite o valor acima."), r.vence_antes && h("p", { className: "peq" }, "Ele vence antes do prazo escolhido: a conta supõe reaplicar em um CDB de 100% do CDI."), h("p", { className: "peq" }, "Já sem imposto dos dois lados. Os juros futuros seguem o cenário: " + nomeCen() + ".")]; });
  poe(janela, h("h2", {}, "Vender ou segurar?"), h("p", { className: "sub" }, p.nome), h("div", { className: "form" }, sobMedida(x, roda), campo(p.vencimento ? "Meses (vazio = até vencer)" : "Comparar por quantos meses", est.meses ?? "", v => { if (v == null ? p.vencimento : v >= 1) { est.meses = v && Math.round(v); roda(); } }, { cl: "curto" }), campo("Quanto pagam por ele hoje (R$)", "", v => { est.oferta = v; roda(); }, { dica: nf(p.bruto) })), sai, h("footer", {}, h("button", { type: "button", onclick: () => janela.close() }, "Fechar"))); janela.showModal(); roda();
}
function vMeus() {
  const saida = h("div"), roda = () => carrega(saida, async () => {
    if (!posicoes.length) return h("section", { className: "bloco" }, h("h2", {}, "Cadastre o que você já tem"), h("p", {}, "O lab mostra quanto cada um vale hoje sem imposto, quando vence, se está ganhando do CDI e se algum banco passou do limite do FGC."), h("p", { className: "sub" }, cat.web ? "Tudo fica neste navegador. Se limpar os dados dele, some: use Levar para outro aparelho para guardar uma cópia." : "Tudo fica em um arquivo no seu computador."), h("button", { className: "p", onclick: () => editaPos(null, vMeus) }, "Cadastrar o primeiro"));
    const r = await api("/api/meus", { posicoes, custo_mes: meuCusto, cenario: cenarioDe() }), t = r.total, L = r.linhas, prox = L.filter(l => l.dias > 0).sort((a, b) => a.dias - b.dias), venc = L.filter(l => l.vencido), est = L.filter(l => l.vencido || l.dias == null || l.dias > 0), orig = l => posicoes.find(q => q.id === l.id), lim = cat.regras.fgc.limite_emissor;
    const det = l => { const o = orig(l); poe(janela, h("h2", {}, l.nome), h("dl", { className: "conta" }, [["Aplicado em " + dia(l.data), brl(l.valor)], ["Vale hoje, antes do imposto", brl(l.bruto)], ["Imposto se sair hoje" + (l.aliquota ? ` (${pct(l.aliquota, 1)})` : ""), brl(l.ir + l.iof)], ["Fica com você saindo hoje", brl(l.liquido)], l.no_fim && [`Fica com você em ${dia(l.vencimento)}, no cenário atual`, brl(l.no_fim.liquido)]].filter(Boolean).map(([a, b]) => [h("dt", {}, a), h("dd", {}, b)])), l.obs && h("p", { className: "peq", style: "margin-top:12px" }, l.obs), !l.saca_hoje && h("p", { className: "peq", style: "margin-top:12px" }, "Sem resgate diário: o valor de hoje é o acumulado, não o que a corretora pagaria."),
      h("footer", {}, l.tipo !== "BOLSA" && !l.vencido && h("button", { className: "p", onclick: () => vendeOuSegura(l) }, "Vender ou segurar?"), h("button", { onclick: () => editaPos(o, vMeus) }, "Editar"), h("button", { onclick: () => pergunta(`Tirar ${l.nome} da lista?`, "Tirar", async () => { await salvaPos(posicoes.filter(q => q.id !== l.id)); vMeus(); }) }, "Tirar"), h("button", { onclick: () => janela.close() }, "Fechar"))); janela.showModal(); };
    return [semente(r.da_semente), r.erros.length > 0 && h("div", { className: "aviso erro" }, h("b", {}, "Não entraram na soma: "), r.erros.map(e => h("div", {}, e.erro, " ", h("button", { className: "l", onclick: () => editaPos(posicoes.find(q => q.id === e.id), vMeus) }, "Corrigir")))), venc.length > 0 && h("div", { className: "aviso" }, `Já venceu: ${venc.map(l => l.nome).join(", ")}. O dinheiro deve estar parado na conta e não rende mais.`),
      L.length > 0 && h("section", { className: "bloco" }, h("div", { className: "tres" }, [["Vale hoje, sem imposto", brl(t.liquido), `${brl(t.bruto)} antes de ${brl(t.ir + t.iof)} de imposto`], ["Rendeu até aqui", brl(t.bruto - t.valor), r.pct_cdi != null ? `${nf(r.pct_cdi * 100, 0)}% do que o CDI rendeu nas mesmas datas` : "cedo demais para comparar com o CDI"], ["Seu rendimento por ano, sem imposto", r.aa == null ? "–" : pct(r.aa, 1), r.aa == null ? "aparece depois de um mês" : "conta a data em que cada valor entrou"]].map(([a, g, d]) => h("div", {}, h("div", { className: "sub" }, a), h("div", { className: "g" }, g), h("div", { className: "peq" }, d))))),
      L.length > 0 && h("section", { className: "bloco" }, h("h2", {}, prox.length ? `Próximo a vencer: ${prox[0].nome}, em ${dia(prox[0].vencimento)}` : "O que você tem"), h("p", { className: "sub" }, "Clique em uma linha para ver a conta, editar ou simular a troca."),
        tabelaOrd(meuTab, [{ n: "Investimento", t: 1, v: l => l.nome, f: l => l.nome }, { n: "Apliquei", v: l => l.valor, f: l => brl(l.valor) }, { n: "Vale hoje sem IR", v: l => l.liquido, f: l => h("b", {}, brl(l.liquido)), aj: "liquido" }, { n: "Rendeu", v: l => l.ganho / l.valor, f: l => pct(l.ganho / l.valor, 1) }, { n: "% do CDI", v: l => l.pct_cdi, f: l => l.pct_cdi == null ? "–" : nf(l.pct_cdi * 100, 0) + "%", aj: "cdi" }, { n: "Vence", v: l => l.vencimento, cresce: 1, f: l => l.vencido ? sel("atencao", "Venceu") : l.vencimento ? dia(l.vencimento) : "–" }, { n: "Saque", t: 1, v: l => l.saca_hoje ? 0 : 1, f: l => l.saca_hoje ? "Quando quiser" : "No vencimento" }], L, { clica: det, rotulo: "investimentos" })),
      h("div", { className: "dois" }, h("section", { className: "bloco" }, h("h2", {}, r.fgc.some(g => g.fora > 0) ? "Há dinheiro acima do limite do FGC" : r.fgc.some(g => g.fora_pico > 0) ? "Com os juros, vai passar do limite do FGC" : "Limite do FGC por grupo de bancos", aj("fgc")), r.fgc.length ? h("ul", { className: "rank" }, r.fgc.map(g => h("li", { style: "padding:9px 0" }, h("div", { className: "linha", style: "justify-content:space-between" }, h("b", {}, bonito(g.nome)), h("span", { className: "num" }, `${brl0(g.hoje)} de ${brl0(lim)}`)), h("div", { className: "med" }, h("i", { className: g.fora ? "ruim" : "", style: `width:${Math.min(100, g.hoje / lim * 100)}%` })), h("span", { className: "peq" }, g.fora ? `${brl0(g.fora)} sem garantia se o banco quebrar hoje.` : g.fora_pico ? `No vencimento, ${brl0(g.fora_pico)} ficam sem garantia.` : `Ainda cabem ${brl0(g.cabe)}, já contando os juros até o vencimento.`)))) : h("p", { className: "sub" }, "Nenhum papel coberto com banco informado."),
          r.fgc_total.sem_banco > 0 && h("div", { className: "aviso" }, `${brl0(r.fgc_total.sem_banco)} estão em papéis sem banco emissor informado e não entraram na conta. Edite e escolha o banco.`), r.fgc_total.passa_global > 0 && h("div", { className: "aviso" }, `Somando os grupos, você passa em ${brl0(r.fgc_total.passa_global)} do teto de R$ 1 milhão a cada 4 anos.`)),
        h("section", { className: "bloco" }, h("h2", {}, "Reserva de emergência"), h("p", { className: "sub" }, "Só conta o que dá para sacar hoje sem perder valor: poupança, Tesouro Selic e papel com resgate diário."), h("p", { className: "resposta", style: "margin:10px 0" }, brl(r.reserva.valor), r.reserva.meses != null && ` pagam ${nf(r.reserva.meses, 1)} meses de gastos.`), campo("Quanto você gasta por mês (R$)", meuCusto ? nf(meuCusto) : "", v => { meuCusto = v || 0; guarda.gravar("custo", meuCusto); roda(); }, { dica: "5.000" }), h("p", { className: "peq", style: "margin-top:8px" }, "Uma referência comum é de 6 meses, e mais para quem tem renda variável."),
          h("h3", {}, "De que depende o seu dinheiro"), h("ul", { className: "rank" }, r.por_tipo.map(([k, v]) => h("li", { style: "padding:7px 0" }, h("div", { className: "linha", style: "justify-content:space-between" }, k, h("span", { className: "num" }, pct(v / t.bruto, 0))), h("div", { className: "med" }, h("i", { style: `width:${v / t.bruto * 100}%` }))))))) ]; });
  poe(tela, h("div", { className: "topo" }, h("div", {}, h("h1", {}, "Meus investimentos"), h("p", { className: "sub" }, "Quanto vale hoje, quando vence e onde está o risco.")), h("div", { className: "esc" }, posicoes.length > 0 && h("button", { className: "p", onclick: () => editaPos(null, vMeus) }, "Cadastrar outro"), h("button", { onclick: copiaTudo }, "Levar para outro aparelho"))), saida); roda();
}

/* ---------- rotas ---------- */
const ROTAS = { meus: ["Meus investimentos", vMeus], comparar: ["Comparar", vComparar], ofertas: ["Ofertas dos bancos", vOfertas], tesouro: ["Tesouro Direto", vTesouro], simular: ["Simular o futuro", vSimular], calculadoras: ["Calculadoras", vCalc], carteira: ["Carteira", vCarteira], historico: ["Histórico", vHistorico], painel: ["Painel", vPainel], emissores: ["Bancos emissores", vEmissores], metodo: ["Como é calculado", vMetodo] };
const GRUPOS = [["Acompanhar", ["meus"]], ["Escolher", ["comparar", "ofertas", "tesouro", "simular"]], ["Planejar", ["calculadoras", "carteira", "historico"]], ["Consultar", ["painel", "emissores", "metodo"]]];
/* na internet nem todo ativo vem no arquivo de dados: tira das escolhas o que não tem */
function soComDados() {
  if (!cat.web) return; const tem = id => !id.startsWith("yf:") || cat.ativos.some(a => a.id === id);
  hi.ids = hi.ids.filter(tem); hi.livres = hi.livres.filter(tem); if (!hi.ids.length) hi.ids = ["cdi", "poupanca", "ipca"];
  for (const [n, p] of Object.entries(MODELOS)) if (!Object.keys(p).every(tem)) delete MODELOS[n];
  if (!Object.keys(ca.pesos).every(tem)) ca.pesos = { ...Object.values(MODELOS)[0] };
  const d = cat.dados_de, velho = d && Date.now() - d.quando * 1000 > 5 * 864e5; if (!d) return;
  poe($(".rodape"), h("b", { style: velho ? "color:var(--grave)" : "" }, "Dados de " + new Date(d.quando * 1000).toLocaleDateString("pt-BR") + (velho ? ": já estão velhos. " : ". ")), "Compara e calcula com as premissas que você define. Não é recomendação de investimento.");
}
function rota(mantem) { if (janela.open) janela.close(); const [k, ...p] = location.hash.slice(1).split("/"), r = Object.hasOwn(ROTAS, k) ? k : "comparar"; poe($("#nav"), GRUPOS.map(([g, l]) => h("div", {}, h("span", {}, g), l.map(a => h("a", { href: "#" + a, "aria-current": a === r ? "page" : null }, ROTAS[a][0]))))); document.title = ROTAS[r][0] + " | invest-lab"; ROTAS[r][1](p[0]); if (mantem !== true) scrollTo(0, 0); }
(async () => { await carrega(tela, async () => { cat = await api("/api/catalogo"); if (cat.ofertas) cat.ofertas = cat.ofertas.filter(o => !o.exemplo); ofertas = cat.ofertas || inicial(); posicoes = cat.posicoes || []; soComDados(); sincronizaTesouro(); return []; }); if (cat) { addEventListener("hashchange", () => rota()); rota(); if (cat.tesouro_baixando) esperaTesouro(); listaDoMercado(); } })();
