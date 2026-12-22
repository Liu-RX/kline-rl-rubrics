"""Import only common rules, never the case examples or reference verdicts."""
import json, re, sys
from pathlib import Path

FILE = Path(__file__).with_name('catalog.json')
DIMS = dict(zip('FBKMV', 'fetch basis knowledge math viz'.split()))


def extract(text):
    rules = {}
    for line in text.splitlines():
        if not re.match(r'^\| [FBKMV]\d+ \|',line):
            continue
        key,statement,evidence,failure = map(str.strip,line.strip('|').split(' | '))
        if key in rules:
            raise ValueError(key)
        rules[key] = dict(dimension=DIMS[key[0]], statement=statement,
                          evidence=evidence, failure=failure)
    expected = {f'{d}{i+1}' for d,n in zip(DIMS,[10,9,9,13,12]) for i in range(n)}
    if rules.keys()!=expected:
        raise ValueError(expected ^ rules.keys())
    return rules


if __name__ == '__main__':
    FILE.write_text(json.dumps(extract(Path(sys.argv[1]).read_text()),ensure_ascii=False,indent=2)+'\n')
