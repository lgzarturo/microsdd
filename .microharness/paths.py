"""Normalización y matching de alcance compartidos por sdd.py y pretool.py."""
from __future__ import annotations

import fnmatch
from pathlib import PurePosixPath


def normalized_rel(raw: str) -> str:
    raw = raw.replace('\\', '/')
    path = PurePosixPath(raw)
    if path.is_absolute() or '..' in path.parts or raw.strip() != raw or not raw:
        raise ValueError(f'Ruta insegura: {raw!r}')
    return str(path)


def _match_segments(r_parts: tuple[str, ...], p_parts: tuple[str, ...]) -> bool:
    """Matching anclado a la raíz segmento a segmento con soporte recursivo de `**`."""
    memo: dict[tuple[int, int], bool] = {}
    nr, np = len(r_parts), len(p_parts)

    def dp(i: int, j: int) -> bool:
        key = (i, j)
        if key in memo:
            return memo[key]
        if j == np:
            res = i == nr
        elif p_parts[j] == '**':
            res = dp(i, j + 1) or (i < nr and dp(i + 1, j))
        elif i < nr and fnmatch.fnmatchcase(r_parts[i], p_parts[j]):
            res = dp(i + 1, j + 1)
        else:
            res = False
        memo[key] = res
        return res

    return dp(0, 0)


def path_allowed(relative: str, patterns: list[str], *, case_insensitive: bool = False) -> bool:
    """True si relative coincide con algún patrón glob de alcance anclado a la raíz.

    Semántica canónica: segmento a segmento desde la raíz con `**` recursivo.
    Con case_insensitive=True (Windows en el hook) se comparan formas casefold.
    """
    relative = normalized_rel(relative)
    rel_cmp = relative.casefold() if case_insensitive else relative
    r_parts = PurePosixPath(rel_cmp).parts
    for pattern in patterns:
        if not isinstance(pattern, str):
            continue
        try:
            pat = normalized_rel(pattern)
        except ValueError:
            continue
        pat_cmp = pat.casefold() if case_insensitive else pat
        if _match_segments(r_parts, PurePosixPath(pat_cmp).parts):
            return True
    return False
