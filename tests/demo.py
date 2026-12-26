"""Abre o painel com dados sintéticos, sem internet. Uso: python tests/demo.py"""
import sys
import tempfile
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent.parent), str(Path(__file__).parent)]
import rede_falsa  # noqa: E402
from investlab import servidor  # noqa: E402

pasta = tempfile.mkdtemp()
rede_falsa.instala(pasta)
servidor.OFERTAS = Path(pasta) / "ofertas.json"
print("DADOS SINTÉTICOS: não use estes números.")
servidor.serve(8766, "--sem-navegador" not in sys.argv)
