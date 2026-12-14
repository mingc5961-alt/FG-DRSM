import shutil,time,datetime,pathlib,os,json
P=pathlib.Path
D=P(os.environ['OUT'])
while True:
 c=P('/sys/fs/cgroup')
 mem=int((c/'memory.current').read_text())
 avail={d:shutil.disk_usage(d).free for d in (str(D),'/root/run02-cache','/dev/shm')}
 stat=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),free=avail,memory=mem,cpu_max=(c/'cpu.max').read_text().strip(),io=(c/'io.stat').read_text()[:512],pressure=(c/'memory.pressure').read_text(),low=min(list(avail.values())[:2])<4*2**30)
 with (D/'resources.jsonl').open('a') as f:print(json.dumps(stat),file=f)
 time.sleep(60)
