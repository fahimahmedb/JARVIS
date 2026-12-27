"""Journey F16: Ground a brief from fresh source, quarantine stale citations."""
import sys
import pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m02"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_grounded_brief_judgment_budget import claim_token_cost, Refusal, canonical, digest, need
from v27_m02_judgment_abstention_pipeline import evaluate_pipeline_input


def ground_brief(brief):
    """Validate claims via token-cost computation; refuse malformed."""
    need(type(brief) is dict, 'BRIEF_MALFORMED')
    need(type(brief.get('claims')) is list and len(brief['claims']) > 0, 'BRIEF_EMPTY')
    need(type(brief.get('sources')) is list and len(brief['sources']) > 0, 'BRIEF_NO_SOURCES')
    total = 0
    for i, claim in enumerate(brief['claims']):
        need(type(claim) is dict, 'CLAIM_MALFORMED')
        citation = claim.get('citation')
        need(type(citation) is dict, 'CITATION_MISSING')
        need(type(citation.get('receipt_sha256')) is str, 'CITATION_SHA_MISSING')
        cost = claim_token_cost(claim)
        need(cost >= 1, 'CLAIM_COST_INVALID')
        total += cost
    return {'claims_count': len(brief['claims']), 'total_token_cost': total}


def quarantine_check(brief, known_good_sha):
    """Refuse if any receipt_sha256 in claims OR sources matches a stale digest."""
    need(type(brief) is dict, 'BRIEF_MALFORMED')
    need(type(known_good_sha) is str and len(known_good_sha) == 64, 'STALE_SHA_MALFORMED')
    for i, claim in enumerate(brief.get('claims', [])):
        need(type(claim) is dict, 'CLAIM_MALFORMED')
        citation = claim.get('citation')
        need(type(citation) is dict, 'CITATION_MALFORMED')
        sha = citation.get('receipt_sha256')
        if type(sha) is str and sha == known_good_sha:
            raise Refusal(f'STALE_CITATION_CLAIM_{i:04d}')
    for i, source in enumerate(brief.get('sources', [])):
        need(type(source) is dict, 'SOURCE_MALFORMED')
        sha = source.get('receipt_sha256')
        if type(sha) is str and sha == known_good_sha:
            raise Refusal(f'STALE_CITATION_SOURCE_{i:04d}')
    return True


def build_m02_envelope(brief, project, base_sha):
    """Build M02-compatible request from a validated brief."""
    need(type(brief) is dict, 'BRIEF_MALFORMED')
    need(type(brief.get('claims')) is list, 'BRIEF_MALFORMED')
    need(type(brief.get('sources')) is list, 'BRIEF_MALFORMED')
    claims = []
    for i, c in enumerate(brief['claims']):
        claims.append({'id': f'c{i:04d}', 'text': str(c.get('statement', ''))})
    pins = []
    for src in brief['sources']:
        need(type(src) is dict, 'SOURCE_MALFORMED')
        need(type(src.get('source')) is str, 'SOURCE_KEY_MISSING')
        pins.append({'source': src['source'], 'sha256': src.get('receipt_sha256', '')})
    return {'schema': 'm02.request.v1', 'project': project, 'base_sha': base_sha,
            'claims': claims, 'pins': pins}


def journey(brief, project, base_sha, known_good_sha):
    """Full journey: ground, quarantine (mandatory), encode, evaluate."""
    grounded = ground_brief(brief)
    quarantine_check(brief, known_good_sha)
    envelope = build_m02_envelope(brief, project, base_sha)
    result = evaluate_pipeline_input(envelope)
    return {'grounded': grounded, 'envelope_sha256': digest(canonical(envelope).encode('utf-8')),
            'pipeline_result': result, 'quarantine_passed': True}
