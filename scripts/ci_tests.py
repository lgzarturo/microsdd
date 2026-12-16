"""Ejecuta la suite completa de Windows por módulos sin dividir sus fixtures."""

import io
import sys
import time
import unittest
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / 'tests'


def case_ids(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from case_ids(item)
        else:
            yield item.id()


def collect_modules(suite):
    groups = {}
    seen = set()
    for name in case_ids(suite):
        if name in seen:
            raise ValueError(f'Prueba duplicada: {name}')
        seen.add(name)
        module = name.rsplit('.', 2)[0]
        groups.setdefault(module, []).append(name)
    if not groups:
        raise ValueError('No se descubrieron pruebas')
    return groups


def run_module(item):
    module, expected = item
    start = time.perf_counter()
    suite = unittest.TestLoader().loadTestsFromName(module)
    if list(case_ids(suite)) != expected:
        raise ValueError(f'Cambió el inventario de {module}')
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    return result.wasSuccessful(), result.testsRun, time.perf_counter() - start, stream.getvalue()


def main():
    loader = unittest.TestLoader()
    groups = collect_modules(loader.discover(str(TESTS)))
    if loader.errors:
        raise RuntimeError('\n'.join(loader.errors))
    # Iniciar primero el módulo con mayor coste medido en Windows.
    order = sorted(groups, key=lambda m: (m == 'test_sdd', len(groups[m])), reverse=True)
    total = 0
    success = True
    start = time.perf_counter()
    with ProcessPoolExecutor(max_workers=3) as pool:
        jobs = {pool.submit(run_module, (m, groups[m])): m for m in order}
        for job in as_completed(jobs):
            ok, count, seconds, log = job.result()
            print(log, flush=True)
            print(f'{jobs[job]}: {count} pruebas en {seconds:.2f} s', flush=True)
            total += count
            success &= ok
    expected = sum(map(len, groups.values()))
    print(f'Total: {total}/{expected} pruebas en {time.perf_counter() - start:.2f} s')
    return 0 if success and total == expected else 1


if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))
    sys.exit(main())
