# AI生成
"""Offline documentation and evidence-integrity checks.

These tests exist because the repository once shipped links to deleted evidence
files. Any future drift between docs, the API catalog and the file tree fails
here instead of in front of a user.
"""
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skill'
MARKDOWN = sorted(p for p in ROOT.rglob('*.md') if not {'.git', 'node_modules'}.intersection(p.parts))
IGNORED_PREFIXES = ('http://', 'https://', '#', 'mailto:')


def link_targets(text):
    return re.findall(r'\]\(([^)\s]+)\)', text)


class DocumentationTests(unittest.TestCase):
    def test_no_relative_link_is_broken(self):
        broken = []
        for path in MARKDOWN:
            for target in link_targets(path.read_text(encoding='utf-8')):
                if target.startswith(IGNORED_PREFIXES):
                    continue
                resolved = (path.parent / target.split('#')[0]).resolve()
                if not resolved.exists():
                    broken.append(f'{path.relative_to(ROOT)} -> {target}')
        self.assertEqual(broken, [], 'Broken relative links: ' + '; '.join(broken))

    def test_no_reference_to_undistributed_sources(self):
        stale = []
        for path in list(MARKDOWN) + sorted((SKILL / 'references').glob('*.json')):
            if 'source-evidence' in path.read_text(encoding='utf-8'):
                stale.append(str(path.relative_to(ROOT)))
        self.assertEqual(stale, [], 'Docs still promise local source-evidence: ' + '; '.join(stale))

    def test_api_catalog_evidence_uses_reproducible_paths(self):
        catalog = json.loads((SKILL / 'references/api-catalog.json').read_text(encoding='utf-8'))
        self.assertIn('evidencePolicy', catalog)
        entries = []
        for interface in catalog['interfaces']:
            entries.extend(interface.get('evidence', []))
            entries.extend(interface.get('requestModels', []))
            entries.extend(interface.get('responseModels', []))
        self.assertTrue(entries)
        for item in entries:
            if 'sourcePath' in item:
                self.assertNotIn('file', item)
                self.assertFalse(item['sourcePath'].startswith('source-evidence/'))
                self.assertTrue(item['sourcePath'].endswith(('.java', '.kt', '.txt', '.xml')), item['sourcePath'])

    def test_provenance_declares_what_is_actually_distributed(self):
        provenance = json.loads((SKILL / 'references/apk-provenance.json').read_text(encoding='utf-8'))
        self.assertFalse(provenance['evidenceDistribution']['decompiledSourcesInRepo'])
        self.assertRegex(provenance['sha256'], r'^[0-9a-f]{64}$')


if __name__ == '__main__':
    unittest.main()
