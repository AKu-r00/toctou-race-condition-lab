"""Dependency-free checks usable even before dependencies are installed."""
import ast
from pathlib import Path
root=Path(__file__).resolve().parents[1]
files=list((root/'app').rglob('*.py'))+list((root/'migrations').rglob('*.py'))+list((root/'tests').rglob('*.py'))+list((root/'scripts').glob('*.py'))
for path in files: ast.parse(path.read_text(encoding='utf-8'),filename=str(path))
for name in ['laptop','mouse','keyboard','headset','monitor','ssd','hub']:
    path=root/'app/static/images'/f'{name}.png'
    assert path.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'),str(path)
for path in (root/'app/templates').glob('*.html'):
    assert 'https://' not in path.read_text(encoding='utf-8'),str(path)
print(f'PASS: {len(files)} Python files parsed; 7 local PNG assets; no remote template resources.')
