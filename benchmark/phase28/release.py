"""Post-trial export safeguards. Never use these to improve frozen scores."""
from copy import deepcopy
import re
from services.review.compare import conflicts


def actor(text):
    return re.sub(r'^(?:the|an|a) ', '', ' '.join(text.casefold().split()))


def guarded(result):
    out = deepcopy(result)
    for f in out['findings']:
        if f['flags']:
            continue
        if f['status']=='insufficient':
            rule,policy = [f['quotes'][side]['text'] for side in ('rule','policy')]
            if conflicts(rule,policy):
                f['flags'].append('Possible numeric conflict despite insufficient verdict. Check scope.')
                f['status']='review'
            continue
        actors = []
        for side in ('rule','policy'):
            site = out[side]['sites'][f['links'][side][0]]
            actors.append(actor(site['variants'][0]['fields'].get('actor',{}).get('text','')))
        if not actors[0] or actors[0]!=actors[1]:
            f['flags'].append('Responsible parties differ or are unconfirmed. Check equivalence.')
        if f['draft'] and not re.search(r'(?<!\w)'+re.escape(actors[0])+r'(?!\w)',actor(f['draft'])):
            f['flags'].append('Draft does not preserve the identified actor.')
        if f['flags']:
            f.update(status='review',draft='')
    by_action = {}
    for original,f in zip(result['findings'],out['findings'],strict=True):
        if not original['flags']:
            by_action.setdefault(f['links']['rule'][0], []).append(f)
    for group in by_action.values():
        if len({(f['status'],f['draft']) for f in group})>1:
            for f in group:
                f['flags'].append('Conflicting conclusions for the same rule action.')
                f.update(status='review',draft='')
    covered = {i for f in out['findings'] if not f['flags'] for i in f['links']['rule']}
    out['uncovered'] = sorted(set(range(len(out['rule']['sites'])))-covered)
    return out
