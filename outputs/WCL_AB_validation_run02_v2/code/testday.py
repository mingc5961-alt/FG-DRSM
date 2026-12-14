from v2_common import *
for g in ('AMOV','IDF'):
 for bank in (['PAST_OTHER_UAV','PAST_DAY','NO_BANK'] if g=='AMOV' else ['PAST_DAY','SIM_BANK','NO_BANK']):
  c=next(r for r in rows(PLAN/'matrix.csv') if r['panel']==g and r['bank']==bank and r['arm']=='F' and r['cadence']=='6.7')
  s=DESIGN['seeds'][g][1];r=config(c,{'F.32x32':.008})
  a,e,_=simulate(c,s,r,1)
  print(g,bank,s,len(e),max(z['donors'] for z in e),flush=True)
