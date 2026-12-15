"""Contrato de contexto para quienes usan Codex en este repositorio."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CodexContextTest(unittest.TestCase):
    def test_entry_point(self):
        data = (ROOT / 'AGENTS.md').read_bytes()
        self.assertLessEqual(len(data), 2048)
        guide = data.decode('utf-8')
        self.assertIn('.agents/skills/microsdd/SKILL.md', guide)
        for gate in ('aprobación humana', 'TDD', 'selladas', 'RDD', 'revisor independiente',
                     'seguridad', 'check', 'close'):
            with self.subTest(gate=gate):
                self.assertIn(gate, guide)

    def test_skill_links(self):
        skill = ROOT / '.agents/skills/microsdd/SKILL.md'
        body = skill.read_text(encoding='utf-8')
        self.assertRegex(body, r'^---\nname: microsdd\ndescription: .+\n---\n')
        links = re.findall(r'\]\(([^)]+)\)', body)
        self.assertIn('../../../docs/especificaciones.md', links)
        for link in links:
            with self.subTest(link=link):
                path = (skill.parent / link).resolve()
                self.assertTrue(path.is_relative_to(ROOT) and path.is_file())
