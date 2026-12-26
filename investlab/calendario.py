"""Dias úteis bancários do Brasil (feriados nacionais, base 252)."""
from bisect import bisect_left
from calendar import monthrange
from datetime import date, timedelta
from functools import lru_cache


def pascoa(a):
    g, c = a % 19, a // 100
    h = (c - c // 4 - (8 * c + 13) // 25 + 19 * g + 15) % 30
    i = h - (h // 28) * (1 - (29 // (h + 1)) * ((21 - g) // 11))
    j = (a + a // 4 + i + 2 - c + c // 4) % 7
    mes = 3 + (i - j + 40) // 44
    return date(a, mes, i - j + 28 - 31 * (mes // 4))


@lru_cache(None)
def feriados(a):
    p = pascoa(a)
    f = {date(a, 1, 1), p - timedelta(48), p - timedelta(47), p - timedelta(2), date(a, 4, 21), date(a, 5, 1),
         p + timedelta(60), date(a, 9, 7), date(a, 10, 12), date(a, 11, 2), date(a, 11, 15), date(a, 12, 25)}
    if a >= 2024:
        f.add(date(a, 11, 20))
    return frozenset(f)


def eh_util(d):
    return d.weekday() < 5 and d not in feriados(d.year)


@lru_cache(None)
def _uteis_ano(a):
    d, fim, out = date(a, 1, 1), date(a, 12, 31), []
    while d <= fim:
        if eh_util(d):
            out.append(d)
        d += timedelta(1)
    return tuple(out)


def dias_uteis(ini, fim):
    """Lista de dias úteis em [ini, fim)."""
    return [d for a in range(ini.year, fim.year + 1) for d in _uteis_ano(a) if ini <= d < fim]


def du(ini, fim):
    if fim <= ini:
        return 0
    if ini.year == fim.year:
        u = _uteis_ano(ini.year)
        return bisect_left(u, fim) - bisect_left(u, ini)
    ui, uf = _uteis_ano(ini.year), _uteis_ano(fim.year)
    return len(ui) - bisect_left(ui, ini) + sum(len(_uteis_ano(a)) for a in range(ini.year + 1, fim.year)) + bisect_left(uf, fim)


def soma_meses(d, n):
    m = d.month - 1 + n
    a, m = d.year + m // 12, m % 12 + 1
    return date(a, m, min(d.day, monthrange(a, m)[1]))
