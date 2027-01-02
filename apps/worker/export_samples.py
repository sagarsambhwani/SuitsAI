"""Offline, manual export of the pinned Phase 28 public/synthetic archives."""
import json
from pathlib import Path

from benchmark.phase28.release import guarded
from benchmark.phase28.trial import MODELS, replay

OUTPUT = Path(__file__).resolve().parents[1] / 'web' / 'public' / 'examples.json'


def examples():
    runs = []
    for provider,model in MODELS.items():
        for index,(case,result) in enumerate(replay(provider),1):
            runs.append(dict(id=f'{provider}-{index}',title=case['title'],model=model,
                             sources=case.get('sources',[]),
                             pages={k:case[k] for k in ('rule','policy')},
                             review=guarded(result)))
    return dict(version=1,runs=runs)


if __name__=='__main__':
    OUTPUT.write_text(json.dumps(examples(),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
