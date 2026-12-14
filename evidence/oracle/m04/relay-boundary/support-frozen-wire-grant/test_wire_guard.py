"""M04 DEV wire guard excerpts; no model, network, real registry or project."""
import copy
import hashlib
import json
import os
import sys
import textwrap
import unittest
from types import SimpleNamespace

OLD_PRE = '''    defs=get_tool_definitions(enabled_toolsets=[TOOLSET],quiet_mode=True)
    need([t["function"]["name"] for t in defs]==[TOOL_NAME],"PRE_AGENT_ALLOWLIST")
'''
NEW_PRE = OLD_PRE + '''    props=defs[0]["function"]["parameters"]["properties"]
    need(props["path"]["enum"]==list(dict(grant.sources)) and props["commit"]["enum"]==[grant.commit],"PRE_AGENT_GRANT_PIN")
    defs_wire=json.dumps(defs,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
'''
OLD_GUARD = '''    body=json.loads(req.content)
    need(body.get("model")=="jarvis-qwen35-4b" and not body.get("stream",False),"ALIAS_STREAM")
    need(body.get("tools")==defs,"EXACT_DOCUMENT_ALLOWLIST")'''
NEW_GUARD = '''    body=strict_json(req.content)
    need(type(body) is dict,"BODY_TYPE")
    need(body.get("model")=="jarvis-qwen35-4b" and not body.get("stream",False),"ALIAS_STREAM")
    need(json.dumps(body.get("tools"),sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)==defs_wire,"EXACT_DOCUMENT_ALLOWLIST")'''
STRICT = '''def unique_pairs(items):
    result={}
    for k,v in items:
        if k in result:
            raise Refusal("DUPLICATE_JSON_KEY")
        result[k]=v
    return result

def strict_json(value):
    try:
        return json.loads(value,object_pairs_hook=unique_pairs,parse_constant=lambda x: (_ for _ in ()).throw(Refusal("NONFINITE_JSON")))
    except (ValueError,TypeError,UnicodeError,RecursionError) as exc:
        raise Refusal("INVALID_JSON") from exc

'''


def pin(src, length, fnv):
    raw = src.encode('ascii')
    h = 2166136261
    for b in raw:
        h = ((h ^ b) * 16777619) & 0xffffffff
    assert (len(raw), h) == (length, fnv), (len(raw), hex(h))
    return hashlib.sha256(raw).hexdigest()


class Refusal(Exception):
    """Explicit double; actual strict_json functions are exact excerpts."""


def need(ok, msg):
    if not ok:
        raise RuntimeError(msg)


NAME = 'jarvis_document_page'
COMMIT = 'a' * 40


def schema():
    return [{'type': 'function', 'function': {'name': NAME,
        'description': 'fixture only', 'parameters': {'type': 'object',
        'additionalProperties': False, 'properties': {
            'path': {'type': 'string', 'enum': ['fixture.md']},
            'commit': {'type': 'string', 'enum': [COMMIT]},
            'index': {'type': 'integer', 'minimum': 0}}}}}]


def context(cached, patched):
    ns = dict(json=json, Refusal=Refusal, need=need, TOOL_NAME=NAME,
              TOOLSET='jarvis_m04_document',
              grant=SimpleNamespace(commit=COMMIT, sources=(('fixture.md', 'b' * 40),)),
              get_tool_definitions=lambda **_: list(cached))  # shallow-copy double
    exec(compile(STRICT, 'strict_json_excerpt', 'exec'), ns)
    exec(compile(textwrap.dedent(NEW_PRE if patched else OLD_PRE), 'pre_agent_excerpt', 'exec'), ns)
    return ns


def check(ns, body, patched):
    if type(body) is not bytes:
        body = json.dumps(body).encode()
    ns['req'] = SimpleNamespace(content=body)
    exec(compile(textwrap.dedent(NEW_GUARD if patched else OLD_GUARD), 'wire_excerpt', 'exec'), ns)


def body(tools):
    return {'model': 'jarvis-qwen35-4b', 'stream': False, 'tools': tools}


class TestWire(unittest.TestCase):
    def test_nominal_and_dict_key_order(self):
        cached = schema()
        ns = context(cached, True)
        check(ns, body(copy.deepcopy(cached)), True)
        check(ns, body([dict(reversed(list(cached[0].items())))]), True)

    def test_mutated_shared_schema(self):
        cached = schema()
        old, new = context(cached, False), context(cached, True)
        agent_defs = list(cached)
        agent_defs[0]['function']['parameters']['properties']['path']['enum'] = ['other.md']
        check(old, body(agent_defs), False)  # real counterexample on excerpt + double
        with self.assertRaisesRegex(RuntimeError, 'EXACT_DOCUMENT_ALLOWLIST'):
            check(new, body(agent_defs), True)

    def test_stale_grant_before_agent(self):
        for field, value in [('path', ['old.md']), ('commit', ['c' * 40])]:
            cached = schema()
            cached[0]['function']['parameters']['properties'][field]['enum'] = value
            context(cached, False)
            with self.assertRaisesRegex(RuntimeError, 'PRE_AGENT_GRANT_PIN'):
                context(cached, True)

    def test_duplicate_keys(self):
        cached = schema()
        raw = ('{"tools":[],"model":"jarvis-qwen35-4b","stream":false,"tools":'
               + json.dumps(cached) + '}').encode()
        check(context(cached, False), raw, False)
        with self.assertRaises(Refusal):
            check(context(cached, True), raw, True)

    def test_bool_int_collision(self):
        cached = schema()
        sent = copy.deepcopy(cached)
        sent[0]['function']['parameters']['additionalProperties'] = 0
        check(context(cached, False), body(sent), False)
        with self.assertRaisesRegex(RuntimeError, 'EXACT_DOCUMENT_ALLOWLIST'):
            check(context(cached, True), body(sent), True)

    def test_added_tool_and_nested_change(self):
        cached = schema()
        ns = context(cached, True)
        for sent in (cached * 2, [], None):
            with self.assertRaisesRegex(RuntimeError, 'EXACT_DOCUMENT_ALLOWLIST'):
                check(ns, body(sent), True)
        changed = copy.deepcopy(cached)
        changed[0]['function']['description'] = 'different'
        with self.assertRaisesRegex(RuntimeError, 'EXACT_DOCUMENT_ALLOWLIST'):
            check(ns, body(changed), True)

    def test_invalid_body_and_nonfinite(self):
        ns = context(schema(), True)
        with self.assertRaisesRegex(RuntimeError, 'BODY_TYPE'):
            check(ns, b'[]', True)
        with self.assertRaises(Refusal):
            check(ns, b'{"unused":NaN}', True)


if __name__ == '__main__':
    print('PRIMARY', os.getpid(), sys.version.split()[0], flush=True)
    for name, src, n, h in [('old_pre', OLD_PRE, 157, 0x9535b44b),
                            ('new_pre', NEW_PRE, 442, 0xcf579ea0),
                            ('old_guard', OLD_GUARD, 189, 0xf0d5f52b),
                            ('new_guard', NEW_GUARD, 319, 0x7e302f70),
                            ('strict_json', STRICT, 461, 0x0522500e)]:
        print('PIN', name, n, hex(h), pin(src, n, h), flush=True)
    unittest.main(verbosity=2)
