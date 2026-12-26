"use strict";
/* Versão na internet: a API roda no próprio navegador, num processo separado, e nada do que a pessoa digita sai daqui. */
(() => {
  const W = new Worker("obreiro.js", { type: "module" }), espera = new Map(), MEU = { "/api/ofertas": "ofertas", "/api/posicoes": "posicoes" };
  let n = 0, pronto = false, morto = null;
  const le = k => { try { return JSON.parse(localStorage.getItem("il:meu:" + k)); } catch { return null; } };
  const tela = document.getElementById("tela"), caixa = document.createElement("section"); caixa.className = "bloco abrindo"; caixa.setAttribute("role", "status");
  caixa.innerHTML = '<h1>Abrindo o invest-lab</h1><p class="sub"></p><div class="med"><i style="width:2%"></i></div>'; tela.append(caixa);
  const diz = (t, f) => { caixa.querySelector("p").textContent = t; if (f != null) caixa.querySelector("i").style.width = Math.max(2, f * 100) + "%"; };
  diz("Baixando o motor de cálculo e os dados do dia…");
  const falha = t => { morto = t; for (const [, r] of espera.values()) r(new Error(t)); espera.clear(); };
  W.onerror = e => falha("Este navegador não conseguiu abrir o motor de cálculo. Atualize o navegador e tente de novo. " + (e.message || ""));
  W.onmessage = ({ data: d }) => {
    if (d.passo) return diz(d.passo, d.fracao);
    if (d.pronto) { pronto = true; return; }
    if (d.morreu) return falha(d.morreu);
    const p = espera.get(d.n); if (!p) return; espera.delete(d.n);
    const j = JSON.parse(d.json); d.cod === 200 ? p[0](j) : p[1](new Error(j.erro || "Falha no cálculo."));
  };
  const pede = (rota, corpo) => new Promise((ok, nao) => { if (morto) return nao(new Error(morto)); espera.set(++n, [ok, nao]); W.postMessage({ n, rota, corpo: corpo ? JSON.stringify(corpo) : null }); });
  window.PONTE = async (rota, corpo) => {
    const k = MEU[rota];
    if (k) {
      if (k === "posicoes") await pede("/api/confere", corpo);
      try { localStorage.setItem("il:meu:" + k, JSON.stringify(corpo[k])); } catch { throw new Error("O navegador não deixou guardar. Saia do modo anônimo ou libere espaço."); }
      return { ok: true };
    }
    const r = await pede(rota, corpo); if (rota === "/api/catalogo") { r.ofertas = le("ofertas"); r.posicoes = le("posicoes") || []; } return r;
  };
  if ("serviceWorker" in navigator && window.USA_SW) navigator.serviceWorker.register("sw.js").catch(() => { });
})();
