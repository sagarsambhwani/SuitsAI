"""Check local PDF history and the pre-selector Git tree before evaluation."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from urllib.parse import unquote

HERE = Path(__file__).parent


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def freeze():
    sources = json.loads((HERE/'sources.json').read_text())
    paths = [p for folder in Path('..').glob('VoyagerAI*/downloads')
             if folder.resolve()!=Path('downloads').resolve() for p in folder.rglob('*.pdf')]
    hashes = {digest(p) for p in paths}
    history = subprocess.check_output(['git','grep','-I','-h','-E','https?://|[0-9a-fA-F]{64}',
                                       '92278cf7ec46091358d672debb510eef0bd45649',
                                       '--','benchmark']).decode('utf8','replace')
    history = unquote(history).lower()
    files = {}
    for path in sorted(Path('downloads').glob('*.pdf')):
        url = sources[path.stem]
        fingerprint = digest(path)
        seen = (fingerprint in hashes or fingerprint in history or unquote(url).lower() in history)
        files[path.stem] = dict(url=url,sha256=fingerprint,excluded=seen)
        hashes.add(fingerprint)
    return dict(prior_pdf_files=len(paths),files=files)


if __name__=='__main__':
    data = freeze()
    print(data['prior_pdf_files'],[(k,v['excluded']) for k,v in data['files'].items()])
    with (HERE/'manifest.json').open('x') as f:
        print(json.dumps(data,indent=2),file=f)
