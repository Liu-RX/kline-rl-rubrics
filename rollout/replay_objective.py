"""Paired post-judgment audit on the frozen five-query batch."""
import hashlib,subprocess,sys
from .challenge import OUT,BASE,load,write

def main():
    cases=sorted((OUT/'B').glob('k*'))
    if len(cases)!=25:raise ValueError('require all 25 frozen deliveries')
    BASE.mkdir(exist_ok=True)
    manifest={}
    for case in cases:
        for name,digest in load(case/'hashes.json').items():
            if hashlib.sha256((case/'submission'/name).read_bytes()).hexdigest()!=digest:
                raise ValueError(f'changed delivery {case.name}')
        manifest[case.name]=[load(case/'hashes.json'),load(case/'criteria.json')]
    path=BASE/'inputs.json'
    if path.exists() and load(path)!=manifest:raise ValueError('archive previous recovery directory before changing inputs')
    write(path,manifest)
    for step in ('challenge','referee','interaction_replay','boundary','action_review','paint','surface','recover','recovery_report'):
        subprocess.run([sys.executable,'-m','rollout.'+step],check=True)

if __name__=='__main__':main()
