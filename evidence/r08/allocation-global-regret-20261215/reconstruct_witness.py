#!/usr/bin/env python3
from pathlib import Path
import base64
import gzip

root = Path(__file__).parent
encoded = ''.join((root / f'witness.part{i:02d}').read_text() for i in range(1, 7))
(root / 'witness.py').write_bytes(gzip.decompress(base64.b64decode(encoded)))
print('WITNESS_RECONSTRUCTION=PASS')
