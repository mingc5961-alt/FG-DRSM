from binding import *
import datetime,csv
def sign():
    file=D/'preregister.completed.json'
    if file.exists():return
    a=json.loads((D/'plan/preregister.json').read_bytes())
    b=a.pop('待服务器填写')
    values=[dict(commit=HEAD,release='wcl-v6-server-20261208',files=sha(ROOT/'server-files.json')),
            dict(source=str(ROOT),data=str(ROOT/'datasets/multilap_audit'),output=str(D)),
            dict(manifest=sha(D/'split_manifest.csv'),overlap=[],shift=0,scope='本机可见历史与提交分支'),
            dict(tune=json.loads((D/'tune_lock.json').read_bytes()),choices=list(csv.DictReader(open(D/'calibration_choices.csv')))),
            'RR 按机号轮询，原冻结 IMM 双源中心，零期限保留，超过 170 秒签发的计划末端删失。实飞按连续窗末端减 10 秒判定。',
            dict(main='ARCHIVE, EDF/RR, 650 Mbps, 3.1ms sensing, 0ms recovery, 32x32',latency=list(csv.DictReader(open(D/'latency.csv'))),protocol=sha(D/'protocol.md')),
            dict(cpu=sha(D/'cpu.txt'),libraries=sha(D/'environment.txt'),python=sys.version),
            dict(inference=sha(D/'wcl_inference.py'),runner=sha(D/'simulation.py'),stream='vtc_dec02_paired_v1'),
            dict(owner='Codex WCL run01',utc=datetime.datetime.now(datetime.timezone.utc).isoformat()),
            dict(selection_sha256=sha(D/'calibration_lock.json'),precision_sha256=sha(D/'precision.csv'))]
    a['实际登记']=dict(zip(b,values,strict=True))
    a['状态']='独立校准后、正式测试前锁定。代码和输入哈希详见 freeze.json。'
    a['版本']='run01'
    file.write_text(json.dumps(a,ensure_ascii=False,indent=2))
if __name__=='__main__':sign()
