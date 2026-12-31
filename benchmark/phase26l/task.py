import hashlib
import json
from pathlib import Path

HERE = Path(__file__).parent
FIELDS = ('actor','modal','action','deadline','trigger','exception')
COMMON = """Extract the single required duty. Return JSON with six string fields in this order:
actor (responsible party including article), modal (explicit must, shall or will),
action (verb with object), deadline (maximum time including introducer and unit,
exclude retention durations), trigger (event including connective), exception
(exclusion including connective). Ignore permissions. For a direct command extract
its action even without actor or modal. Exclude final punctuation. Use empty strings
for absent fields. If no duty exists leave all fields empty."""
SCHEMA = dict(type='object', properties={f:dict(type='string') for f in FIELDS},
              required=list(FIELDS), additionalProperties=False)


def cases():
    raw = (HERE/'cases.json').read_text().encode()
    if hashlib.sha256(raw).hexdigest().upper()!='AC2D291AE4B88D023BB72F10D92A995B5671EDDEC983FB8E15FB61521B17AF88':
        raise ValueError('Unapproved input')
    return json.loads(raw)


def jobs(inputs=None):
    for i,(text,*_) in enumerate(cases() if inputs is None else inputs,1):
        for arm in (('copy','select') if i%2 else ('select','copy')):
            source = text
            instruction = 'Copy each field verbatim as a contiguous phrase.'
            if arm=='select':
                source = ' '.join(f'{n}:{w}' for n,w in enumerate(text.split(),1))
                instruction = ('Select one inclusive contiguous word range per present field. '
                               'Use only start-end strings like "2-4" or "7-7".')
            msgs = [dict(role='system',content=COMMON+' '+instruction),
                    dict(role='user',content=source)]
            params = dict(messages=msgs, temperature=0, seed=26)
            fingerprint = hashlib.sha256(json.dumps(params,sort_keys=True).encode()).hexdigest()
            yield dict(case=i,arm=arm,input=fingerprint),params
