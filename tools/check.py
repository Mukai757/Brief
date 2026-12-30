"""Run with Python 3.9+ from any directory."""
from pathlib import Path
import base64, hashlib, zipfile
root = Path(__file__).resolve().parents[1]
files = {}
for line in (root/'SHA256SUMS').read_text(encoding='utf8').splitlines():
    sha, name = line.split('  ', 1)
    path = root/name
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        raise ValueError(name)
    files[path.suffix] = path
if set(files) != {'.pdf','.zip','.md','.html'}:
    raise ValueError('missing format')
html = files['.html'].read_bytes()
with zipfile.ZipFile(files['.zip']) as z:
    images = [n for n in z.namelist() if n.startswith('images/')]
    if z.testzip() or len(images) != 14:
        raise ValueError('archive')
    for n in images:
        if base64.b64encode(z.read(n)) not in html:
            raise ValueError(n)
print('OK: 4 files, 14 embedded images')
