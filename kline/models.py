"""Gateway configuration shared by the parent and spawned judge workers."""
from pathlib import Path
import os
from .generation.generate_kline_rubrics_llm import Services

ROOT = Path(__file__).resolve().parents[2]
PROFILES = {'flash': ('gemini-3.8-flash','low','model_config'),
            'neon': ('gemini-4-neon','high','gemini_model_config')}


def service(profile):
    name = PROFILES[profile][2]
    path = Path(os.environ.get('KLINE_'+name.upper(),ROOT/name))
    config = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        key, _, value = line.strip().partition('=')
        if key.strip() in ('model_url','model_key'):
            config[key.strip()] = value.strip()
    if not all(config.get(k) for k in ('model_url','model_key')):
        raise ValueError(f'incomplete model configuration: {path}')
    base = config['model_url'].rstrip('/').removesuffix('/v1')
    return Services(base,config['model_key'],'','')
