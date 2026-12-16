"""Static source-excerpt witness; no JARVIS package import or transport.
The signature and literals below were read at the pinned GitHub blobs.
No claim of a runtime or full-suite result is made.
"""
import ast
import inspect
import sys

# Controller blob 77450c3f3bdbb204b610fe25c7c974a6814b2a56, lines 16-17.
header = '''def guarded_document_controller(*, repo, grant, m03_scope, gh, home, token,
                                max_calls, wall_seconds, is_running, timeout=12.0):
    pass
'''
node = ast.parse(header).body[0]
assert isinstance(node, ast.FunctionDef)
assert [a.arg for a in node.args.kwonlyargs if a.arg == "m03_scope"] == ["m03_scope"]
ns = {}
exec(compile(header, '<signature-only>', 'exec'), ns)
sig = inspect.signature(ns['guarded_document_controller'])
assert sig.parameters['m03_scope'].default is inspect.Parameter.empty
# Only keyword names and synthetic values are used. No product body is executed.
required_old = dict(repo=None, grant=None, gh=None, home=None, token=None,
                    max_calls=None, wall_seconds=None, is_running=None)
# GitHubReaderTests grant blob a9bc739cba5fba73f6582f46c9c63b0e000487d9 L35.
# MissionBudgetTests grant blob d121edabb9377af46eea9ad3a157428781b7ae31 L40.
grant_project = ast.literal_eval('"synthetic-p"')
old_nominal_scope = ast.literal_eval('["fixture-root","fixture"]')
new_nominal_scope = ast.literal_eval('["fixture-root","synthetic-p"]')
assert old_nominal_scope[1] != grant_project
print('RED controller nominal scope project mismatch: fixture != synthetic-p')
for suite in ('controller_size_recovery', 'mission_budget'):
    try:
        sig.bind(**required_old)
    except TypeError as e:
        assert 'm03_scope' in str(e), str(e)
    else:
        raise AssertionError('missing required keyword accepted')
    print(f'RED {suite}: missing required keyword m03_scope')
for suite in ('controller', 'controller_size_recovery', 'mission_budget'):
    bound = sig.bind(**required_old, m03_scope=new_nominal_scope)
    assert bound.arguments['m03_scope'][1] == grant_project
    print(f'GREEN {suite}: synthetic keyword binding and project literal agree')
# The negative fixture values are unchanged in the actual Git diff, not replayed here.
print('PASS_STATIC_SIGNATURE_AND_LITERAL_WITNESS 6/6; package/runtime NOT_EXECUTED')
print('python=' + sys.version.split()[0])
