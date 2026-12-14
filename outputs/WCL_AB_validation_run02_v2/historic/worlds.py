from binding import *
from concurrent.futures import ProcessPoolExecutor
A=Path(os.environ['A'])
expected=json.loads((A/'world_hashes.json').read_bytes())
def generate(k):
 g,s=k
 w=world_for(g,s)
 f=D/'world_cache'/f'physical-v1-{s}-{g}.npz'
 print(f.name,sha(f)==expected[f.name],flush=True)
if __name__=='__main__':
 with ProcessPoolExecutor(8) as pool:list(pool.map(generate,[(g,s) for s in range(9614000,9614004) for g in ('R16','M8')]))
