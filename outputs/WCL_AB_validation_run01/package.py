from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
d=Path(__file__).resolve().parent
folder=Path('/mnt/data');folder.mkdir(parents=True,exist_ok=True)
with ZipFile(folder/'WCL_run01.zip','w',ZIP_DEFLATED) as z:
    for path in d.rglob('*'):
        if not path.is_file():continue
        rel=path.relative_to(d)
        if rel.parts[0] in ('shards','world_cache','tune','calcheck','__pycache__'):continue
        if rel.parts[0]=='fit' and path.name!='trees.joblib':continue
        if path.suffix in ('.tmp','.lock','.pid'):continue
        z.write(path,'WCL_AB_validation_run01/'+str(rel))
for name in ['historical_anchors.csv','timing.csv','latency.csv','run_manifest.json','decision.md','per_world.csv.gz','per_day.csv.gz','repro.md','cell_status.csv']:
    f=d/name
    if f.exists():(folder/name).write_bytes(f.read_bytes())
