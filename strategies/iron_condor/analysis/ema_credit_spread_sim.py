"""Option C: every month, NIFTY close before entry vs 20 & 50 EMA (NSE closes): above both -> 20Δ put credit spread (200-pt),
below both -> 20Δ call credit spread (200-pt), in between -> skip. TP 50% / SL 100% of own credit, 15:16 check, 18 DTE."""
import sys, pandas as pd, numpy as np
sys.path.insert(0,'.')
from shared import spread_sim
from shared.calendar import contract_key, cache_file, load_calendar, time_exit_day, lot_size
from shared.pricing import price_at
N='output/iron_condor/'
nd=pd.read_csv('data/shared/nifty_daily.csv',parse_dates=['date']).set_index('date').close
E20=nd.ewm(span=20,adjust=False).mean(); E50=nd.ewm(span=50,adjust=False).mean()
def state(e):
    d=nd.index[nd.index<pd.Timestamp(e)][-1]; c=nd[d]; a,b=E20[d],E50[d]
    s='UP' if c>a and c>b else ('DOWN' if c<a and c<b else 'MIXED')
    return s,round(c,1),round(a,1),round(b,1),bool(a>b)
def cached_full(x,k,o,e,tx):
    key=contract_key(x.strftime('%Y-%m-%d'),k,o); cal=load_calendar(e,x)
    return all(cache_file(key,d).exists() for d in cal if e<=d<=tx)
NEED=set()      # (expiry, strike, opt, day) contract-days to download
import argparse
_ap=argparse.ArgumentParser(); _ap.add_argument('--download',action='store_true'); _ap.add_argument('--delta',type=int,default=20); _ap.add_argument('--width',type=int,default=200)
ARGS=_ap.parse_args()
W=ARGS.width
TRIES=[(0,W),(-50,W),(50,W),(-100,W),(100,W),(0,W+50),(0,W+100)]   # rulebook fallback: move the spread, then widen the hedge
SETS={20:(['d20_all'],['d20_2019_2020','d20_icm_2019_2020']),30:(['d30_ref'],['d30_2019_2020'])}[ARGS.delta]


def px_ok(x,k,o,d):
    p,q,_=price_at(contract_key(x.strftime('%Y-%m-%d'),k,o),d,'11:16')
    return p if (p and q in ('EXACT','FFILL')) else None


def spread(tid,e,x,o,k):
    """Rulebook fallback: first (shift, width) whose sold and hedge legs have an 11:16 price (EXACT/FFILL) with hedge < sold,
    and full candles to 18 DTE. Missing files are added to NEED (entry day first, then the whole range for the chosen pair)."""
    sg=1 if o=='CE' else -1; cal=load_calendar(e,x); tx=time_exit_day(x,cal,18); days=[d for d in cal if e<=d<=tx]
    for sh,w in TRIES:
        ks,kh=k+sg*sh,k+sg*(sh+w)
        miss_entry=[kk for kk in (ks,kh) if not cache_file(contract_key(x.strftime('%Y-%m-%d'),kk,o),e).exists()]
        if miss_entry:
            NEED.update((x,kk,o,e) for kk in miss_entry); return None
        ps,ph=px_ok(x,ks,o,e),px_ok(x,kh,o,e)
        if not ps or not ph or ph>=ps: continue
        rest=[(x,kk,o,d) for kk in (ks,kh) for d in days if not cache_file(contract_key(x.strftime('%Y-%m-%d'),kk,o),d).exists()]
        if rest:
            NEED.update(rest); return None
        cr=ps-ph; q=lot_size(x)
        r=spread_sim.run(e,x,[(-1,o,ks),(1,o,kh)],q,tp_pts=0.5*cr,sl_pts=1.0*cr,exit_dte=18)
        if r is None: continue
        note='' if (sh,w)==(0,W) else f'fallback: spread {sh:+d}, hedge {w}'
        return dict(tid=tid,entry=e,expiry=x,side=o,sold=ks,hedge=kh,width=w,credit=round(cr,2),lot=q,exit=r['exit_day'],reason=r['reason'],net=round(r['net']),note=note)
    return None


def download():
    from types import SimpleNamespace
    from shared.breeze_client import connect
    from shared.breeze_data import Api, fetch_chunk
    from shared.pricing import candles
    by={}
    for x,k,o,d in NEED: by.setdefault((x,k,o),[]).append(d)
    api=Api(connect())
    for (x,k,o),ds in by.items():
        ds=sorted(ds); lg=SimpleNamespace(expiry=x.strftime('%Y-%m-%d'),opt_type=o,strike=int(k),key=contract_key(x.strftime('%Y-%m-%d'),int(k),o))
        for i in range(0,len(ds),2):
            st,msg=fetch_chunk(api,lg,ds[i:i+2])
            if st=='ERROR': print('  error',lg.key,ds[i],msg)
    candles.cache_clear(); print('API calls',api.calls); return api.calls


def build(ref,sets):
    S=pd.concat([pd.read_csv(f'data/iron_condor/strike_sets/strikes_{s}.csv') for s in sets]).drop_duplicates(['trade_id','opt_type']).set_index(['trade_id','opt_type']).strike
    R=pd.read_csv(ref,parse_dates=['entry_date','expiry'])
    rows=[]
    for r in R.itertuples():
        e,x=r.entry_date.date(),r.expiry.date(); st,c,a,b,cross=state(e)
        base=dict(tid=r.trade_id,entry=e,state=st,close=c,ema20=a,ema50=b,ema20_above_50=cross)
        for o in ('PE','CE'):
            k=S.get((r.trade_id,o)); res=spread(r.trade_id,e,x,o,int(k)) if k is not None and not pd.isna(k) else None
            base[f'{o}_net']=res['net'] if res else None; base[f'{o}_reason']=res['reason'] if res else None; base[f'{o}_note']=res['note'] if res else 'no data'
            base[f'{o}_credit']=res['credit'] if res else None; base[f'{o}_exit']=res['exit'] if res else None
        rows.append(base)
    return pd.DataFrame(rows)
def stats(name,df,col):
    d=df.dropna(subset=[col]).copy()
    if not len(d): return dict(rule=name,n=0)
    d['exitd']=pd.to_datetime(d[col.replace('net','exit')]) if col.endswith('_net') else pd.to_datetime(d['exit'])
    d=d.sort_values('exitd'); cum=d[col].cumsum(); dd=(cum-cum.cummax().clip(lower=0)).min()
    y=d.groupby(d.exitd.dt.year)[col].sum()
    w=d[col][d[col]>0].sum(); l=-d[col][d[col]<=0].sum()
    return dict(rule=name,n=len(d),net=round(d[col].sum()),max_dd=round(dd),worst=round(d[col].min()),W=int((d[col]>0).sum()),PF=round(w/l,2) if l else None,losing_years=int((y<0).sum()),by_year={int(k):int(v) for k,v in y.items()})
if __name__=='__main__':
    if ARGS.download:
        for rnd in range(6):
            NEED.clear()
            build('data/iron_condor/reference/ic_reference_trades.csv',SETS[0]); build('data/iron_condor/reference/ic_trades_2019_2020.csv',SETS[1])
            print('round',rnd,'contract-days missing',len(NEED))
            if not NEED: break
            download()
    out={}
    for per,ref,sets in (('2021-26','data/iron_condor/reference/ic_reference_trades.csv',SETS[0]),('2019-20','data/iron_condor/reference/ic_trades_2019_2020.csv',SETS[1])):
        df=build(ref,sets)
        df['C_net']=np.where(df.state=='UP',df.PE_net,np.where(df.state=='DOWN',df.CE_net,np.nan))
        df['C_exit']=np.where(df.state=='UP',df.PE_exit,np.where(df.state=='DOWN',df.CE_exit,None))
        df['A_net']=np.where(df.ema20_above_50,df.PE_net,df.CE_net); df['A_exit']=np.where(df.ema20_above_50,df.PE_exit,df.CE_exit)
        df['UPonly_net']=np.where(df.state=='UP',df.PE_net,np.nan); df['UPonly_exit']=df.PE_exit
        R=[stats('Option C: above both → put spread, below both → call spread, else skip',df,'C_net'),
           stats('  of which put spreads (above both EMAs)',df[df.state=='UP'],'PE_net'),
           stats('  of which call spreads (below both EMAs)',df[df.state=='DOWN'],'CE_net'),
           stats('Put spread only when above both EMAs (no calls)',df,'UPonly_net'),
           stats('Option A: 20 EMA > 50 EMA → put, else call (every month)',df,'A_net'),
           stats('Put spread EVERY month',df,'PE_net'),stats('Call spread EVERY month',df,'CE_net'),
           stats('MIXED months – put spread',df[df.state=='MIXED'],'PE_net'),stats('MIXED months – call spread',df[df.state=='MIXED'],'CE_net')]
        out[per]=(pd.DataFrame(R),df)
        print('=====',per,'states',df.state.value_counts().to_dict()); pd.set_option('display.width',300); pd.set_option('display.max_colwidth',200)
        print(pd.DataFrame(R).to_string())
        print('notes:',df[['tid','PE_note','CE_note']][(df.PE_note!='')|(df.CE_note!='')].to_string(index=False))
    fn='output/iron_condor/ema_credit_spread_option_c.xlsx' if (ARGS.delta,W)==(20,200) else f'output/iron_condor/ema_credit_spread_option_c_d{ARGS.delta}_w{W}.xlsx'
    with pd.ExcelWriter(fn) as w:
        pd.DataFrame({'Read me':["Option C (user, 26-Nov-2026): every condor cycle (Monday 11:16, 43 DTE). NIFTY's NSE close before entry vs its 20- and 50-day EMA (NSE closes): above both → sell ~20Δ put, buy 200 lower; below both → sell ~20Δ call, buy 200 higher; in between → no trade. TP 50% / SL 100% of the spread's own credit, one 15:16 check incl. entry day, time exit 18 DTE, 1 lot at the actual lot size, approximate costs.",
          "Strikes: 2021–26 20Δ puts/calls from strike sets d20_skip / d20_rest / d20_icm + the Batman 20Δ calls (d20_all); 2019–20 d20_2019_2020 / d20_icm_2019_2020. A 'hedge 250/300' note = the 200-pt hedge strike was not downloaded (re-run after downloading)."]}).to_excel(w,sheet_name='Read me',index=False)
        for per,(R,df) in out.items():
            R.to_excel(w,sheet_name=f'Summary {per}',index=False); df.to_excel(w,sheet_name=f'Months {per}',index=False)
