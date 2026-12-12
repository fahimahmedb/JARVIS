#!/usr/bin/env python3
"""Read-only metadata/inventory helper. Python 3.11+ stdlib; no network or install."""
import argparse
import csv
import hashlib
import pathlib
import sys
import tomllib
from urllib.parse import urlsplit, unquote

PINS = {
    'pyproject.toml': '8eeec941399dffb987df30cbb8ada7cd7b6cdabf',
    'uv.lock': '274f123cf618acc6ca87aaa55376dfb6f7abda34',
    'pm/lock.json': 'aebdcea15058750a7eb82f92b0c16e479fe474ac',
    'pm/pyproject.toml': 'dfb68a98918cd4a8e61b5dff8481fd489e92fd33',
    'pm/uv.lock': 'f0a7de5f4feaa3dfba68864d11f1ab613c11d88f',
}
PM_NAMES = {'packaging', 'ruamel-yaml', 'tomli-w', 'truststore'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


def match_wheel(packages, row):
    matches = [w for p in packages if p['name'] == row['name'] and p['version'] == row['version']
               for w in p.get('wheels', []) if w.get('hash') == 'sha256:' + row['sha256']
               and w.get('size') == int(row['bytes'])]
    require(len(matches) == 1, 'wheel exact introuvable ou ambigu: ' + row['name'])
    return matches[0]


def wheel_name(url):
    parsed = urlsplit(url)
    name = unquote(parsed.path.rsplit('/', 1)[-1])
    require(parsed.scheme == 'https' and parsed.hostname == 'files.pythonhosted.org' and
            name.endswith('.whl') and '/' not in name and '\\' not in name and
            not parsed.query and not parsed.fragment, 'URL inattendue: ' + url)
    return name


def inventory(folder, name, size, digest):
    file = folder / name
    if file.is_symlink():
        return 'REJECT_SYMLINK'
    if not file.exists():
        return 'MISSING'
    if not file.is_file() or file.stat().st_size != size:
        return 'REJECT_SIZE_OR_TYPE'
    with file.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    return 'PRESENT_HASH_MATCH' if actual == digest else 'REJECT_SHA256'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=pathlib.Path, help='checkout Hermes existant, exact')
    parser.add_argument('--wheelhouse', type=pathlib.Path, help='dossier local existant, inventaire facultatif')
    args = parser.parse_args()
    try:
        data = {p: (args.source / p).read_bytes() for p in PINS}
        for p, expected in PINS.items():
            require(blob(data[p]) == expected, 'blob different: ' + p)
        project = tomllib.loads(data['pyproject.toml'].decode())
        require(set(project['build-system']['requires']) == {'setuptools==84.1.0', 'wheel==0.48.0'}, 'build requirements different')
        packages = tomllib.loads(data['uv.lock'].decode())['package']
        pm_packages = tomllib.loads(data['pm/uv.lock'].decode())['package']
        with pathlib.Path(__file__).with_name('manifest.tsv').open(newline='', encoding='utf-8') as stream:
            rows = list(csv.DictReader(stream, delimiter='\t'))
        require(len(rows) == len({r['name'] for r in rows}) == 77, 'manifest count/duplicates')
        require(sum(int(r['bytes']) for r in rows if r['class'] != 'B') == 48691423, 'manifest payload mismatch')
        require(sum(r['class'] == 'D' for r in rows) == 39 and sum(r['class'] == 'T' for r in rows) == 37 and sum(r['class'] == 'B' for r in rows) == 1, 'manifest class mismatch')
        require(not any(p['name'] == 'wheel' for p in packages), 'build wheel lock changed')
        if args.wheelhouse is not None:
            require(args.wheelhouse.is_dir() and not args.wheelhouse.is_symlink(), 'wheelhouse not an existing directory')
        result = []
        for row in rows:
            w = match_wheel(packages, row)
            if row['name'] in PM_NAMES:
                match_wheel(pm_packages, row)
            name = wheel_name(w['url'])
            status = 'UNKNOWN_NOT_INVENTORIED' if args.wheelhouse is None else inventory(args.wheelhouse, name, int(row['bytes']), row['sha256'])
            result.append({**row, 'filename': name, 'url': w['url'], 'status': status})
        writer = csv.DictWriter(sys.stdout, fieldnames=['name', 'version', 'class', 'bytes', 'sha256', 'filename', 'url', 'status'], delimiter='\t', lineterminator='\n')
        writer.writeheader()
        writer.writerows(result)
        print('METADATA_MATCH: 76 base candidates + 1 build candidate; PM overlap 4/4.', file=sys.stderr)
        print('BLOCK_BUILD_WHEEL_PIN: wheel==0.48.0 absent du verrou racine; hash/taille a etablir separement si build retenu.', file=sys.stderr)
        print('NOT_A_CLOSURE_PASS: tags/libc, build, PM state, native imports and runtime remain unqualified.', file=sys.stderr)
        if args.wheelhouse is not None and any(r['status'] != 'PRESENT_HASH_MATCH' for r in result):
            return 2
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print('BLOCK_MANIFEST_INPUT:', exc, file=sys.stderr)
        return 3


if __name__ == '__main__':
    raise SystemExit(main())
