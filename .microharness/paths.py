"""Normalización y matching de alcance compartidos por sdd.py y pretool.py."""
from __future__ import annotations

from pathlib import PurePosixPath


def normalized_rel(raw: str) -> str:
    raw = raw.replace('\\', '/')
    path = PurePosixPath(raw)
    if path.is_absolute() or '..' in path.parts or raw.strip() != raw or not raw:
        raise ValueError(f'Ruta insegura: {raw!r}')
    return str(path)


def path_allowed(relative: str, patterns: list[str], *, case_insensitive: bool = False) -> bool:
    """True si relative coincide con algún patrón glob de alcance.

    Semántica canónica: PurePosixPath.match más prefijo explícito `/**`.
    Con case_insensitive=True (Windows en el hook) se comparan formas casefold.
    """
    relative = normalized_rel(relative)
    rel_cmp = relative.casefold() if case_insensitive else relative
    for pattern in patterns:
        if not isinstance(pattern, str):
            continue
        try:
            pat = normalized_rel(pattern)
        except ValueError:
            continue
        pat_cmp = pat.casefold() if case_insensitive else pat
        if PurePosixPath(rel_cmp).match(pat_cmp):
            return True
        if pat_cmp.endswith('/**') and rel_cmp.startswith(pat_cmp[:-3] + '/'):
            return True
    return False
