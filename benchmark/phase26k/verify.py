"""Narrow experimental verification of explicit mandatory upper deadlines."""
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError


class Side(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    actor: str
    action: str
    trigger: str
    exception: str
    mandate: str
    deadline: str


class Proposal(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    rule: Side
    policy: Side
    same_obligation: bool
    relation: Literal['consistent', 'conflict', 'unknown']


def locate(text, side):
    spans = {}
    for field, quote in side.model_dump().items():
        if not quote:
            continue
        hits = list(re.finditer(r'(?<!\w)' + re.escape(quote) + r'(?!\w)', text))
        if len(hits) == 1:
            spans[field] = list(hits[0].span())
    return spans


def bound(text, side, spans):
    if any(value and key not in spans for key, value in side.model_dump().items()):
        raise ValueError('unverified quote')
    if side.exception:
        raise ValueError('exception')
    if not all(key in spans for key in ('actor','action','mandate','deadline')):
        raise ValueError('incomplete')
    if side.mandate.lower() not in ('shall','must','will'):
        raise ValueError('modality')
    if re.search(r'\b(not|unless|except|excluding|only|may|or|and|if|subject to)\b',
                 side.actor+' '+side.action, re.I):
        raise ValueError('qualified action')
    match = re.fullmatch(r'within ([1-9]\d{0,7}) ((?:(?:working|calendar|business) )?days?|hours?)',
                         side.deadline, re.I)
    if not match:
        raise ValueError('deadline form')
    order = sorted(spans, key=spans.get)
    core = ['actor','mandate','action','deadline']
    if order not in (core, ['trigger']+core, core+['trigger']):
        raise ValueError('field order')
    end = 0
    for field in order:
        start, stop = spans[field]
        if start < end or text[end:start].strip(' ,\t\n\r'):
            raise ValueError('unaccounted text')
        end = stop
    if text[end:].strip(' .\t\n\r') or re.search(r'[.;!?]',text[:end]):
        raise ValueError('additional context')
    return int(match[1]), match[2].lower().rstrip('s')


def verify(a,b,raw):
    try:
        p = Proposal.model_validate_json(raw)
    except ValidationError:
        return 'unknown','unknown','invalid output',{}
    spans = dict(rule=locate(a,p.rule), policy=locate(b,p.policy))
    try:
        x,u = bound(a,p.rule,spans['rule'])
        y,v = bound(b,p.policy,spans['policy'])
        for field in ('actor','trigger'):
            if getattr(p.rule,field).casefold()!=getattr(p.policy,field).casefold():
                raise ValueError(field+' differs')
        if not p.same_obligation:
            raise ValueError('model scope')
        if u != v:
            raise ValueError('unit differs')
        expected = 'consistent' if y<=x else 'conflict'
        if p.relation != expected:
            raise ValueError('no numeric agreement')
        return p.relation,expected,'verified',spans
    except ValueError as e:
        return p.relation,'unknown',str(e),spans
