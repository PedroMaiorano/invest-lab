"""Inicia o painel. Uso: python run.py [--porta 8765] [--sem-navegador] [--atualizar]"""
import argparse
import sys

if sys.version_info < (3, 9):
    sys.exit("O invest-lab precisa de Python 3.9 ou mais novo.")
a = argparse.ArgumentParser()
a.add_argument("--porta", type=int, default=8765)
a.add_argument("--sem-navegador", action="store_true")
a.add_argument("--atualizar", action="store_true", help="baixa todas as fontes de novo e sai")
x = a.parse_args()
from investlab import servidor  # noqa: E402

if x.atualizar:
    f = servidor.atualizar()["falhas"]
    print("Tudo atualizado." if not f else "Falharam:\n" + "\n".join(f"  {i['fonte']}: {i['erro']}" for i in f))
    sys.exit(bool(f))
servidor.serve(x.porta, not x.sem_navegador)
