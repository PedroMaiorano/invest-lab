/* Roda o motor Python (o mesmo do computador) fora da linha da tela. */
import { ARQ } from "./config.js";
const diz = (passo, fracao) => postMessage({ passo, fracao });
const total = Object.values(ARQ).reduce((s, a) => s + a.bytes, 0); let veio = 0;
async function traz(a) {
  const r = await fetch(new URL(a.nome, import.meta.url)); if (!r.ok) throw new Error(`${a.nome}: HTTP ${r.status}`);
  const lt = r.body.getReader(), ps = []; for (; ;) { const { done, value } = await lt.read(); if (done) break; ps.push(value); veio += value.length; diz(`Baixando: ${(Math.min(veio, total) / 1e6).toFixed(1).replace(".", ",")} de ${(total / 1e6).toFixed(0)} MB. Da próxima vez abre mais rápido.`, veio / total * .85); }
  return new Uint8Array(await new Blob(ps).arrayBuffer());
}
const abre = async b => new Uint8Array(await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
/* zip sem compressão, montado aqui: a página do Claude só entrega arquivos de texto */
function zipa(arqs) {
  const T = new Uint32Array(256).map((_, i) => { for (let k = 0; k < 8; k++) i = i & 1 ? 0xEDB88320 ^ i >>> 1 : i >>> 1; return i; }), te = new TextEncoder(), ps = [], dir = []; let pos = 0;
  for (const [nome, txt] of Object.entries(arqs)) {
    const n = te.encode(nome), d = te.encode(txt); let c = -1; for (const b of d) c = T[(c ^ b) & 255] ^ c >>> 8; c = ~c >>> 0;
    const cab = (sig, extra) => { const v = new DataView(new ArrayBuffer(sig === 0x04034b50 ? 30 : 46)), o = sig === 0x04034b50 ? 4 : 6; v.setUint32(0, sig, true); if (o === 6) v.setUint16(4, 20, true); v.setUint16(o, 20, true); v.setUint16(o + 2, 0x800, true); v.setUint16(o + 8, 0x21, true); v.setUint32(o + 10, c, true); v.setUint32(o + 14, d.length, true); v.setUint32(o + 18, d.length, true); v.setUint16(o + 22, n.length, true); if (extra != null) v.setUint32(42, extra, true); return new Uint8Array(v.buffer); };
    dir.push(cab(0x02014b50, pos), n); const l = cab(0x04034b50); ps.push(l, n, d); pos += l.length + n.length + d.length;
  }
  const td = dir.reduce((s, x) => s + x.length, 0), f = new DataView(new ArrayBuffer(22)), q = dir.length / 2; f.setUint32(0, 0x06054b50, true); f.setUint16(8, q, true); f.setUint16(10, q, true); f.setUint32(12, td, true); f.setUint32(16, pos, true);
  return new Blob([...ps, ...dir, f.buffer]);
}
let atende;
const pronto = (async () => {
  const [wasm, std, motor, dados] = await Promise.all([ARQ.wasm, ARQ.std, ARQ.motor, ARQ.dados].map(traz));
  diz("Ligando o motor de cálculo…", .88);
  // o wasm e a biblioteca já estão na memória: entrega ao Pyodide sem baixar de novo
  const txt = ARQ.std.nome.endsWith(".json"), t = new TextDecoder(), url = b => URL.createObjectURL(b), orig = self.fetch;
  self.fetch = (u, o) => String(u.url || u).endsWith(".wasm") ? Promise.resolve(new Response(wasm, { headers: { "Content-Type": "application/wasm" } })) : orig(u, o);
  const { loadPyodide } = await import("./pyodide.mjs");
  const py = await loadPyodide({ indexURL: new URL("./", import.meta.url).href, stdLibURL: url(txt ? zipa(JSON.parse(t.decode(std))) : new Blob([std])), lockFileContents: ARQ.trava, packageBaseUrl: new URL("./", import.meta.url).href });
  self.fetch = orig;
  diz("Abrindo os dados…", .95);
  const F = py.FS; for (const [p, c] of Object.entries(JSON.parse(t.decode(txt ? motor : await abre(motor))))) { const d = ("/lab/" + p).split("/").slice(0, -1).join("/"); F.mkdirTree(d); F.writeFile("/lab/" + p, c); }
  F.mkdirTree("/lab/dados"); F.writeFile(txt ? "/lab/dados/dados.json" : "/lab/dados/cache.db", txt ? dados : await abre(dados));
  atende = py.runPython("import sys\nsys.path.insert(0,'/lab')\nfrom investlab import web\nweb.prepara()\nweb.atende");
  postMessage({ pronto: 1 });
})().catch(e => { postMessage({ morreu: "Não deu para abrir: " + (e.message || e) + ". Confira a internet e recarregue a página." }); throw e; });
onmessage = async ({ data: { n, rota, corpo } }) => { await pronto; let cod, json; try { const r = atende(rota, corpo); [cod, json] = r.toJs(); r.destroy(); } catch (e) { cod = 500; json = JSON.stringify({ erro: "Erro interno no cálculo: " + String(e.message || e).trim().split("\n").at(-1).slice(0, 160) }); } postMessage({ n, cod, json }); };
