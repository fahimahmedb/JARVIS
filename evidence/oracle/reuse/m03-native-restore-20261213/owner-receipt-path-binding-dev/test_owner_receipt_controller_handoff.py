"""M03 DEV handoff to existing M04 controller: no replay of first suite."""
import hashlib
import sys
import types
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PINS = {
    'native_bound_read_guard_v2_dev.py': '12f113cfd7aa3d6e563eb3f501aa8be093c040c9',
    'native_admissions.sql': '24fc7ecb94ed238ce9f4f8662084f736e009555a',
    'owner_receipt_read_dev.py': '4cc354e13887c030813426251b69c5158afa4e80',
    'test_owner_receipt_read_dev.py': '33a46f06a5c3e0968a95332fc6cf67b26f9d4da4',
    'jarvis/m04_controller.py': '0ba9a83d3bdc655f5b3603d786f6dd0321d448a6',
}
for name, expected in PINS.items():
    raw = (ROOT / name).read_bytes()
    got = hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()
    assert got == expected, (name, got)
    print('PIN_HANDOFF', name, got, flush=True)
sys.path.insert(0, str(ROOT))


class Refusal(Exception):
    pass


@dataclass(frozen=True)
class DocumentGrant:
    project: str


counts = dict(transport=0, reader=0, projection=0, guard=0)


class Transport:
    def __init__(self, *args, **kwargs):
        counts['transport'] += 1


class Reader:
    def __init__(self, *args, **kwargs):
        counts['reader'] += 1

    def read_document(self, *args):
        raise AssertionError('No document access in M03 handoff fixture')


def projection(*args):
    counts['projection'] += 1
    return 'FIXTURE_CALLBACK_REACHED'


for name, attrs in {
    'core': dict(Refusal=Refusal),
    'memory': dict(DocumentGrant=DocumentGrant),
    'github_document': dict(GhReadOnlyGet=Transport, GitHubDocumentReader=Reader),
    'hermes_document': dict(document_result=projection),
}.items():
    module = types.ModuleType('jarvis.' + name)
    vars(module).update(attrs)
    sys.modules[module.__name__] = module
from jarvis.m04_controller import guarded_document_controller

# Reuse only the exact first test's fixture setup and cleanup, not its cases.
source = (ROOT / 'test_owner_receipt_read_dev.py').read_text()
start = source.index('        new = candidate()\n')
end = source.index('\n    finally:\n        for p in children:', start)
finish = source.index("print('PASS_SCOPE_M03_OWNER_RECEIPT_PATH_IDENTITY_DEV_ONLY'", end)
assert source.count('        new = candidate()\n') == 1
assert start < end < finish
cases = '''        grant = DocumentGrant('fixture')

        def context(reader):
            def gate():
                counts['guard'] += 1
                return check(reader)
            return guarded_document_controller(repo='fixture', grant=grant, gh='NOT_EXECUTED', home=td,
                token='SYNTHETIC_NOT_USED', max_calls=1, wall_seconds=60, is_running=gate)

        new = candidate()
        # A replaced owner DB can still open the old exact M04 consumer.
        replace_copy()
        with context(original_reader) as (read, running):
            assert read(grant,{}) == 'FIXTURE_CALLBACK_REACHED'
        assert (counts['transport'],counts['reader'],counts['projection']) == (1,1,1)
        print('RED_PATH_ONLY_REACHES_EXISTING_M04_TRANSPORT_AND_CALLBACK', flush=True)
        before = counts.copy()
        try:
            with context(new):
                raise AssertionError('replacement admitted')
        except Refusal as exc:
            assert str(exc) == 'DOCUMENT_REVOKED'
        assert all(counts[k] == before[k] for k in ('transport','reader','projection'))
        assert counts['guard'] == before['guard'] + 1
        print('PASS_PINNED_RECEIPT_REFUSES_BEFORE_M04_TRANSPORT', flush=True)
        restore()

        # The same context must refuse a later authority loss, without reset.
        before = counts.copy()
        with context(new) as (read, running):
            assert read(grant,{}) == 'FIXTURE_CALLBACK_REACHED'
            assert all(counts[k] == before[k]+1 for k in ('transport','reader','projection'))
            replace_copy()
            before = counts.copy()
            try:
                read(grant,{})
                raise AssertionError('replacement reached projection')
            except Refusal as exc:
                assert str(exc) == 'DOCUMENT_REVOKED'
            assert all(counts[k] == before[k] for k in ('transport','reader','projection'))
            restore()
            after = counts.copy()
            assert running() is False
            try:
                read(grant,{})
                raise AssertionError('revoked callback reopened')
            except Refusal as exc:
                assert str(exc) == 'DOCUMENT_REVOKED'
            assert counts == after
        assert running() is False and counts == after
        assert board.read_bytes() and hashlib.sha256(board.read_bytes()).digest() == board_hash
        assert odb.read_bytes() == owner_bytes
        assert sorted(x.name for x in root.iterdir()) == ['board.db','owner.db']
        print('PASS_EXISTING_M04_CONTEXT_REVOKES_ON_OWNER_DB_REPLACEMENT_STICKY', flush=True)
        print('PASS_BOTH_DATABASES_UNCHANGED_AFTER_FIXTURE_RESTORE_NO_SIDECARS', flush=True)
'''
composed = source[:start] + cases + source[end:finish]
exec(compile(composed, 'pinned_owner_receipt_fixture_plus_handoff', 'exec'), globals())
print('PASS_SCOPE_M03_OWNER_RECEIPT_M04_CONTROLLER_HANDOFF_DEV_ONLY', flush=True)
