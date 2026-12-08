"""Check three nonadjacent GPS records per lap against the original flight-controller log."""
import hashlib
import io
import json
from zipfile import ZipFile
import pandas as pd
from prepare_data import OUT,ARCHIVE,signed_varint


def unsigned(u):
    return bytes(((u>>s)&127)|(128 if u>>(s+7) else 0) for s in range(0,max(1,u.bit_length()),7))


def frame_payload(row,home):
    lat,lon=[int(round(row['GPS_coord['+str(k)+']']*1e7))-home[k] for k in range(2)]
    signed=(lat,lon,int(row.GPS_altitude))
    numbers=[int(round(row['GPS_speed (m/s)']*100)),int(round(row.GPS_ground_course*10)),
             int(row.GPS_hdop),int(row.GPS_eph),int(row.GPS_epv)]
    return (unsigned(int(row.GPS_fixType))+unsigned(int(row.GPS_numSat))+
            b''.join(map(signed_varint,signed))+b''.join(map(unsigned,numbers))+
            b''.join(signed_varint(int(row['GPS_velned['+str(k)+']'])) for k in range(3)))


if __name__=='__main__':
    spec=json.loads((OUT/'manifest.json').read_text());rows=[]
    with ZipFile(ARCHIVE) as z:
        for unit in spec['cohort']:
            raw=z.read('Speedybee DataSet/rawdata/'+unit['log']+'.TXT')
            assert hashlib.sha256(raw).hexdigest()==unit['raw_sha']
            ptr=-1
            for member in unit['members']:
                d=pd.read_csv(io.BytesIO(z.read(member)))
                for i in (len(d)//5,len(d)//2,4*len(d)//5):
                    payload=frame_payload(d.iloc[i],unit['home'])
                    where=raw.find(payload,ptr+1)
                    assert where>ptr,(unit['log'],member,i)
                    ptr=where
                    rows.append(dict(log=unit['log'],date=unit['date'],gps_member=member,row=i,raw_offset=where))
    pd.DataFrame(rows).to_csv(OUT/'原始飞控配对核验.csv',encoding='utf-8-sig',index=False)
    print('verified',len(rows),'ordered payloads')
