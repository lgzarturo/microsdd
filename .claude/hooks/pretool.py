#!/usr/bin/env python3
"""Adaptador Claude Code PreToolUse -> .microharness/policy.py (best effort, NO sandbox)."""
import json
import sys
from pathlib import Path

_POLICY_PATH = Path(__file__).resolve().parents[2] / '.microharness' / 'policy.py'
if _POLICY_PATH.is_file():
    _hook_file = __file__
    exec(compile(_POLICY_PATH.read_text(encoding='utf-8'), str(_POLICY_PATH), 'exec'), globals())
    __file__ = _hook_file
else:
    def run(_event: dict) -> str | None:
        return f'Guardia inválida: falta {_POLICY_PATH}'


if __name__ == '__main__':
    try:
        # Claude Code intercambia JSON en UTF-8; en Windows las tuberías usan la página de códigos ANSI.
        for stream in (sys.stdin, sys.stdout):
            if hasattr(stream, 'reconfigure'):
                stream.reconfigure(encoding='utf-8')
        event = json.load(sys.stdin)
        reason = run(event)
        if reason:
            print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse',
                'permissionDecision': 'deny', 'permissionDecisionReason': reason}}, ensure_ascii=False))
        # Política OK: abstenerse (stdout vacío). No emitir permissionDecision: allow.
    except Exception as err:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse',
            'permissionDecision': 'deny', 'permissionDecisionReason': f'Guardia inválida: {err}'}}))
