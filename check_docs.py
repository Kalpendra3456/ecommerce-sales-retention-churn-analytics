"""Check local Markdown links, gallery images, report packages and SQL."""
from hashlib import sha256

import json
import re
import sqlite3
import zipfile
from pathlib import Path

from PIL import Image

root = Path(__file__).resolve().parent
readme = root / 'README.md'
for doc in [readme, *(root / 'docs').glob('*.md')]:
    for link in re.findall(r'\]\(([^)]+)\)', doc.read_text(encoding='utf8')):
        if not link.startswith(('https://', '#')):
            assert (doc.parent / link).exists(), (doc, link)

gallery = sorted((root / 'docs/screenshots').glob('*.png'))
assert len(gallery) == 5
markdown = readme.read_text(encoding='utf8')
images = re.findall(r'!\[([^\]]*)\]\((docs/screenshots/[^)]+)\)', markdown)
assert [root / path for _, path in images] == gallery, 'Check gallery order and links'
assert all(alt.strip() for alt, _ in images), 'Missing image description'
seen = set()
for image in gallery:
    with Image.open(image) as png:
        assert png.format == 'PNG' and png.width >= 1000, image
        png.verify()
    with Image.open(image) as png:
        digest = sha256(png.convert('RGB').tobytes()).digest()
        assert digest not in seen, f'Duplicate dashboard capture: {image}'
        seen.add(digest)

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
