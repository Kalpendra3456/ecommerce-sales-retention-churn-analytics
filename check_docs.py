"""Check local Markdown links, gallery images, report packages and SQL."""
import json
import re
import sqlite3
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parent
readme = root / 'README.md'
for doc in [readme, *(root / 'docs').glob('*.md')]:
    for link in re.findall(r'\]\(([^)]+)\)', doc.read_text(encoding='utf8')):
        if not link.startswith(('https://', '#')):
            assert (doc.parent / link).exists(), (doc, link)

gallery = sorted((root / 'docs/screenshots').glob('*.png'))
assert len(gallery) == 5
for image in gallery:
    assert image.read_bytes().startswith(b'\x89PNG')
    assert image.name in readme.read_text(encoding='utf8')

for suffix in ('pbix', 'pbit'):
    with zipfile.ZipFile(root / 'dashboards' / f'Commerce.{suffix}') as package:
        assert package.testzip() is None
        pages = json.loads(package.read('Report/Layout').decode('utf-16le'))['sections']
        assert len(pages) == 5
        if suffix == 'pbit':
            tables = json.loads(package.read('DataModelSchema').decode('utf-16le'))['model']['tables']
            assert sum(len(t.get('measures', [])) for t in tables) == 32

with sqlite3.connect(root / 'data/processed/ecommerce.db') as db:
    rows = db.execute((root / 'sql/portfolio_checks.sql').read_text()).fetchall()
    assert len(rows) == 5 and rows[0][0] == 'Sports & Outdoors'
    assert max(row[-1] for row in rows) == 7.81
print('Documentation, gallery, Power BI and category checks passed.')
