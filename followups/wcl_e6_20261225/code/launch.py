"""Resolve the signed E6 statistics module explicitly after loading upstream modules."""
import sys,runpy,importlib.util
from pathlib import Path
stage=sys.argv[1]
if stage not in ('pool','validate','register','fixed','flight_e6','cal','tune','check','worlds','primary','scan','final'):raise RuntimeError(stage)
code=Path(__file__).resolve().parent
if stage in ('fixed','flight_e6','tune','check','primary','scan','final'):
    import base
    path=code/'stats.py'
    assert base.sha(path)==base.read(base.base/'design.lock.json')['files']['code/stats.py']
    loader=importlib.util.spec_from_file_location('e6_statistics',path)
    selected=importlib.util.module_from_spec(loader)
    loader.loader.exec_module(selected)
    assert hasattr(selected,'exploratory') and hasattr(selected,'absolute')
    sys.modules['stats']=selected
    print('E6 stats resolution',selected.__file__,base.sha(path))
sys.argv=[str(code/(stage+'.py'))]
runpy.run_path(sys.argv[0],run_name='__main__')
