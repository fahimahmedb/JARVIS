"""Signature and fixture-literal witness, not a package or runtime test."""
import ast
import inspect

# Exact declaration lines 16-17 at controller blob 77450c3f...; body deliberately absent.
DECL = '''def guarded_document_controller(*, repo, grant, m03_scope, gh, home, token,
                                max_calls, wall_seconds, is_running, timeout=12.0):'''
ns = {}
exec(DECL + '\n    pass\n', ns)
sig = inspect.signature(ns['guarded_document_controller'])
# Exact argument names at size-recovery L30-32 and mission-budget L94-96,106.
size = dict.fromkeys(('repo','grant','gh','home','token','max_calls','wall_seconds','timeout','is_running'))
mission = dict(size)
for name, kwargs in [('size_recovery', size), ('mission_budget', mission)]:
    try:
        sig.bind(**kwargs)
    except TypeError as exc:
        assert str(exc) == "missing a required argument: 'm03_scope'", str(exc)
        print('RED', name, str(exc))
    else:
        raise AssertionError(name)
# Exact reader fixture L35 and shared controller fixture L32.
grant = ast.parse('self.grant=DocumentGrant("synthetic-p",self.commit,((self.path,self.blob),))').body[0].value.args[0].value
old = ast.literal_eval(ast.parse('self.m03_scope=["fixture-root","fixture"]').body[0].value)
assert old[1] != grant
print('RED shared_fixture', repr(old[1]), '!=', repr(grant))
# Proposed independent fixture literal, not inferred from the grant in product/test code.
for name, kwargs in [('size_recovery', size), ('mission_budget', mission)]:
    corrected = {**kwargs, 'm03_scope':['fixture-root','synthetic-p']}
    bound = sig.bind(**corrected)
    assert bound.arguments['m03_scope'][1] == grant
    print('GREEN signature_and_literal', name)
new = ['fixture-root','synthetic-p']
assert new[1] == grant
print('GREEN shared_fixture', repr(new[1]), '==', repr(grant))
print('PASS_SCOPE_SIGNATURE_AND_LITERAL_WITNESS 6/6; FULL_PACKAGE_NON_EXECUTED')
