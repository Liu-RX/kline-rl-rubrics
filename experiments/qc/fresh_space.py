"""Losslessly compress completed raw canvas traces for small-disk replays."""
from .fresh_run import D
import gzip,time
def pack():
 for done in (D/'visual/results').glob('*.json'):
  directory=D/'visual/browser'/done.stem/'geometry'/done.stem
  for path in directory.glob('*.json'):
   if path.stem in ('frames','capture','sweep','slider') or path.stat().st_size<75000:continue
   target=path.with_suffix('.json.gz')
   data=path.read_bytes()
   target.write_bytes(gzip.compress(data,compresslevel=2))
   assert gzip.decompress(target.read_bytes())==data
   path.unlink()
if __name__=='__main__':
 while (D/'inspecting').exists():
  pack();time.sleep(15)
 pack()
