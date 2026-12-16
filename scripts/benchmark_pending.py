"""Validación local del informe del benchmark manual, sin llamadas al proveedor."""


def _states(report):
    if not isinstance(report, dict) or report.get('schema') != 'microsdd-bench-report/v1':
        raise ValueError('Formato de informe desconocido')
    cells = report.get('cells')
    if not isinstance(cells, list) or not cells:
        raise ValueError('Faltan las celdas del informe')
    states = {}
    for cell in cells:
        if not isinstance(cell, dict):
            raise ValueError('Celda inválida')
        task, variant, rep = (cell.get(k) for k in ('taskId', 'variant', 'repetition'))
        if (not isinstance(task, str) or not task or variant not in ('base', 'treatment')
                or type(rep) is not int or rep < 0 or type(cell.get('pending')) is not bool):
            raise ValueError('Identidad o estado de celda inválido')
        key = task, variant, rep
        if key in states:
            raise ValueError('Celda duplicada')
        states[key] = cell['pending']
    return states


def pending_cells(report):
    pending = [key for key, state in _states(report).items() if state]
    return [dict(taskId=t, variant=v, repetition=r)
            for t, v, r in sorted(pending, key=lambda k: (k[2], k[0], k[1]))]


def verify_progress(prior, result, exit_code):
    before, after = _states(prior), _states(result)
    if before.keys() != after.keys():
        raise ValueError('Cambió el conjunto de celdas')
    remaining = {k for k, pending in after.items() if pending}
    if not remaining < {k for k, pending in before.items() if pending}:
        raise ValueError('Sin avance o con regresión')
    partial = remaining and result.get('topeAlcanzado') is True and exit_code == 1
    if result.get('aborted') or (exit_code != 0 and not partial):
        raise ValueError('El benchmark falló o fue abortado')
