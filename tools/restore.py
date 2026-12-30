"""Restore originals without overwriting local edits."""
from pathlib import Path
import hashlib
root = Path(__file__).resolve().parents[1]
for line in (root/'SHA256SUMS').read_text(encoding='utf8').splitlines():
    digest, name = line.split('  ',1)
    path = root/name
    if path.exists():
        data = path.read_bytes()
    else:
        data = b''.join((root/'reference'/'parts'/(path.suffix[1:]+suffix)).read_bytes() for suffix in ('.00','.01'))
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('Hash mismatch: '+name)
    if not path.exists():
        with path.open('xb') as out:
            out.write(data)
    print('OK',path.suffix)
