"""Porta da versão na internet: o mesmo motor, sem rede e sem gravar nada."""
import json

from . import fontes, servidor

fontes.OFFLINE = True
PROIBIDO = {"/api/atualizar", "/api/ofertas", "/api/posicoes"}


def prepara():
    """Na página do Claude os dados chegam como texto: {tabela: {colunas, grupos}}. Remonta o banco."""
    arq = fontes.BANCO.parent / "dados.json"
    if not arq.exists():
        return
    d = json.loads(arq.read_text(encoding="utf-8"))
    arq.unlink()
    with fontes.con() as c:
        for tab, x in d.items():
            c.executemany(f"INSERT INTO {tab} VALUES({','.join('?' * x['n'])})", (tuple(g[0]) + tuple(r) for g in x["grupos"] for r in g[1]))


def exporta(con):
    """O inverso de prepara(). Agrupa pelas primeiras colunas para não repetir o nome da série em cada linha."""
    from itertools import groupby
    out = {}
    for tab, k in (("serie", 1), ("meta", 0), ("tesouro", 2), ("bancos", 0), ("banco_hist", 1), ("papeis", 2)):
        r = con.execute(f"SELECT * FROM {tab}" + (" ORDER BY 1,2,3" if tab in ("serie", "tesouro") else " ORDER BY 1,2" if k else "")).fetchall()
        out[tab] = {"n": len(con.execute(f"PRAGMA table_info({tab})").fetchall()), "grupos": [[g, [x[k:] for x in ls]] for g, ls in groupby(r, key=lambda x: x[:k])]}
    return json.dumps(out, ensure_ascii=False, separators=(",", ":"))


def _confere(p):
    if not isinstance(p.get("posicoes"), list) or len(p["posicoes"]) > 300:
        raise ValueError("Lista de investimentos inválida.")
    for x in p["posicoes"]:
        servidor.posicao(x)
    return {"ok": True}


servidor.POST["/api/confere"] = _confere


def atende(rota, corpo):
    if rota in PROIBIDO:
        return 404, '{"erro": "não existe na versão web"}'
    cod, r = servidor.atende(rota, json.loads(corpo) if corpo else None)
    return cod, json.dumps(r, ensure_ascii=False, default=str)
