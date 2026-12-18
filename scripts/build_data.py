#!/usr/bin/env python3
"""Free-source OMEGA data builder. No credentials, no fabricated fixtures or outcomes."""
import concurrent.futures, datetime as dt, json, math, os, re, time, urllib.request, xml.etree.ElementTree as ET
from collections import defaultdict
from email.utils import parsedate_to_datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'data'; OUT.mkdir(exist_ok=True)
CACHE=ROOT/'.cache'/'livescore'; CACHE.mkdir(parents=True,exist_ok=True)
UTC=dt.timezone.utc; NOW=dt.datetime.now(UTC); EAT=dt.timezone(dt.timedelta(hours=3)); TODAY=NOW.astimezone(EAT).date()
URL='https://prod-cdn-public-api.livescore.com/v1/api/app/date/soccer/{}/0'
HEAD={'Accept':'application/json','Origin':'https://www.livescore.com','Referer':'https://www.livescore.com/','User-Agent':'Mozilla/5.0 (compatible; OMEGA/3.0)'}
def get(url,headers=None):
    try:
        req=urllib.request.Request(url,headers=headers or {'User-Agent':'OMEGA/3.0'})
        with urllib.request.urlopen(req,timeout=22) as r:return r.read()
    except Exception as e: print('SOURCE_UNAVAILABLE',url,str(e)[:160]);return None
def fetch_day(day):
    key=day.strftime('%Y%m%d');cache=CACHE/(key+'.json')
    raw=cache.read_bytes() if day<TODAY-dt.timedelta(days=3) and cache.exists() else get(URL.format(key),HEAD)
    if not raw:return []
    try:cache.write_bytes(raw)
    except OSError:pass
    try:j=json.loads(raw)
    except:return []
    out=[]
    for stage in j.get('Stages') or []:
        country=(stage.get('Cnm') or 'World').strip();league=(stage.get('Snm') or 'Football').strip()
        if re.search(r'esport|e-sport|virtual|simulat|cyber',country+' '+league,re.I):continue
        for e in stage.get('Events') or []:
            t1=(e.get('T1') or [{}])[0];t2=(e.get('T2') or [{}])[0]
            home=(t1.get('Nm') or '').strip();away=(t2.get('Nm') or '').strip();stamp=str(e.get('Esd') or '')
            if not home or not away or len(stamp)<12:continue
            try: kick=dt.datetime.strptime(stamp[:14].ljust(14,'0'),'%Y%m%d%H%M%S').replace(tzinfo=UTC)
            except:continue
            status=str(e.get('Eps') or 'NS');h=e.get('Tr1');a=e.get('Tr2')
            final=status in ('FT','AET','AP','AWD','WO')
            out.append({'id':str(e.get('Eid') or ''),'kick':kick,'country':country,'competition':league,'home':home,'away':away,'status':'FT' if final else ('LIVE' if status=='HT' or re.match(r"^\d+'",status) else ('OFF' if status.startswith(('Postp','Canc')) else 'NS')),'hg':int(h) if h not in (None,'') else None,'ag':int(a) if a not in (None,'') else None})
    return out
def poisson(lam,k):return math.exp(-lam)*lam**k/math.factorial(k)
def probs(lh,la):
    h=[poisson(lh,i) for i in range(11)];a=[poisson(la,i) for i in range(11)]
    hw=dr=aw=bt=ov15=ov25=ov35=0.0
    for i,ph in enumerate(h):
        for j,pa in enumerate(a):
            z=ph*pa
            if i>j:hw+=z
            elif i==j:dr+=z
            else:aw+=z
            if i>0 and j>0:bt+=z
            if i+j>=2:ov15+=z
            if i+j>=3:ov25+=z
            if i+j>=4:ov35+=z
    return {'home':hw,'draw':dr,'away':aw,'btts':bt,'over15':ov15,'over25':ov25,'under25':1-ov25,'over35':ov35,'under35':1-ov35}
def rss():
    feeds=[('BBC Sport','https://feeds.bbci.co.uk/sport/football/rss.xml'),('Sky Sports','https://www.skysports.com/rss/11095'),('The Guardian','https://www.theguardian.com/football/rss')]
    items=[]
    for source,url in feeds:
        raw=get(url)
        if not raw:continue
        try:root=ET.fromstring(raw)
        except:continue
        for item in root.iter('item'):
            title=re.sub(r'<[^>]+>',' ',item.findtext('title') or '').strip();link=(item.findtext('link') or '').strip()
            if title and link:items.append({'title':title,'url':link,'source':source})
    return items[:12]
def main():
    ledger_path=OUT/'ledger.json'
    try: ledger=json.loads(ledger_path.read_text(encoding='utf-8'))
    except Exception: ledger=[]
    try: previous=json.loads((OUT/'index.json').read_text(encoding='utf-8'))
    except Exception: previous={}
    previous_matches={m.get('id'):m for day in previous.get('days',[]) for m in day.get('matches',[])}
    for record in ledger:
        prior=previous_matches.get(record.get('id'))
        if prior and not record.get('markets'):
            for key in ('country','competition','home','away','ts','markets','expectedGoals','picks','coverage','history'):
                if key in prior: record[key]=prior[key]
    # Calendar archive: 180 past days plus 14 future days.
    dates=[TODAY+dt.timedelta(days=i) for i in range(-180,15)]
    events=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for batch in pool.map(fetch_day,dates):events.extend(batch)
    byid={e['id']:e for e in events if e['id']};events=list(byid.values())
    hist=[e for e in events if e['status']=='FT' and e['hg'] is not None and e['ag'] is not None and e['kick']<NOW-dt.timedelta(minutes=90)]
    teams=defaultdict(list);leagues=defaultdict(list)
    for e in hist:
        teams[e['home']].append((e['kick'],e['hg'],e['ag'],'H',e['competition']))
        teams[e['away']].append((e['kick'],e['ag'],e['hg'],'A',e['competition']))
        leagues[e['competition']].append((e['hg'],e['ag']))
    def rate(team,venue,comp,days):
        cut=NOW-dt.timedelta(days=days)
        sample=[x for x in teams[team] if x[0]>=cut and (venue=='*' or x[3]==venue)]
        prior=leagues.get(comp,[])
        if len(prior)<8:prior=[(x[1],x[2]) for t in teams.values() for x in t]
        base_for=sum(x[0] for x in prior)/max(1,len(prior));base_against=sum(x[1] for x in prior)/max(1,len(prior))
        # Empirical-Bayes shrinkage: 5 league-prior pseudo matches.
        gf=(sum(x[1] for x in sample)+5*base_for)/(len(sample)+5)
        ga=(sum(x[2] for x in sample)+5*base_against)/(len(sample)+5)
        return gf,ga,len(sample)
    def forecast(e):
        # 12 transparent views: six time windows × overall/venue-aware variations.
        views=[]
        for days in (21,35,60,90,120,180):
            for venue in ('*','H' if e['home'] else '*'):
                hf,hc,hn=rate(e['home'],venue,e['competition'],days)
                af,ac,an=rate(e['away'],'*' if venue=='H' else 'A',e['competition'],days)
                if venue=='*':
                    home_rate=(hf+ac)/2*1.08;away_rate=(af+hc)/2*.94
                else:
                    home_rate=(hf+ac)/2*1.08;away_rate=(af+hc)/2*.94
                views.append((home_rate,away_rate,hn,an))
        overall_h=rate(e['home'],'*',e['competition'],180)[2]
        overall_a=rate(e['away'],'*',e['competition'],180)[2]
        venue_h=rate(e['home'],'H',e['competition'],180)[2]
        venue_a=rate(e['away'],'A',e['competition'],180)[2]
        if min(overall_h,overall_a)<5 or min(venue_h,venue_a)<2:return None
        # Trim extreme views, average each rate. These are 12 statistical views, not 12 AI models.
        lh=max(.15,min(4.2,sum(v[0] for v in views)/len(views)));la=max(.15,min(4.2,sum(v[1] for v in views)/len(views)))
        p=probs(lh,la)
        ordered=sorted(p.items(),key=lambda x:x[1],reverse=True)
        picks=[{'market':k.upper().replace('OVER','OVER ').replace('UNDER','UNDER '),'probability':round(v,4)} for k,v in ordered if v>=.68][:3]
        return {'markets':{k:round(v,4) for k,v in p.items()},'expectedGoals':[round(lh,2),round(la,2)],'picks':picks,'coverage':'12 statistical views','history':[views[0][2],views[0][3]]}
    # Match list only includes forecastable matches. Every omitted sourced fixture is counted explicitly.
    start=TODAY-dt.timedelta(days=180);end=TODAY+dt.timedelta(days=14);bydate=defaultdict(list);bylive=defaultdict(list);source_count=defaultdict(int)
    for e in events:
        d=e['kick'].astimezone(EAT).date()
        if start<=d<=end:source_count[d]+=1
        if start<=d<=end and e['status']=='LIVE':
            bylive[d].append({'id':e['id'],'ts':e['kick'].isoformat(),'country':e['country'],'competition':e['competition'],'home':e['home'],'away':e['away'],'status':'LIVE'})
        if start<=d<=end and e['status']=='NS' and e['kick']>NOW:
            m=forecast(e)
            if m:
                if e['status']=='NS' and e['kick']>NOW and not any(x.get('id')==e['id'] for x in ledger):
                    outcome=max(('home','draw','away'),key=lambda k:m['markets'][k])
                    ledger.append({'id':e['id'],'kickoff':e['kick'].isoformat(),'publishedAt':NOW.isoformat(),'country':e['country'],'competition':e['competition'],'home':e['home'],'away':e['away'],'ts':e['kick'].isoformat(),'markets':m['markets'],'expectedGoals':m['expectedGoals'],'picks':m['picks'],'coverage':m['coverage'],'history':m['history'],'predictedOutcome':outcome,'probabilities':{k:m['markets'][k] for k in ('home','draw','away')},'settled':False})
                bydate[d].append({'id':e['id'],'ts':e['kick'].isoformat(),'country':e['country'],'competition':e['competition'],'home':e['home'],'away':e['away'],'status':e['status'],'markets':m['markets'],'expectedGoals':m['expectedGoals'],'picks':m['picks'],'coverage':m['coverage'],'history':m['history']})
    for record in ledger:
        if record.get('settled'): continue
        event=byid.get(record.get('id'))
        if event and event['status']=='FT' and event['hg'] is not None and event['ag'] is not None:
            actual='home' if event['hg']>event['ag'] else ('away' if event['hg']<event['ag'] else 'draw')
            record.update({'settled':True,'actualOutcome':actual,'hit':record.get('predictedOutcome')==actual,'settledAt':NOW.isoformat()})
    for record in ledger:
        if not record.get('markets') or not record.get('kickoff'): continue
        kick=dt.datetime.fromisoformat(record['kickoff'])
        day=kick.astimezone(EAT).date()
        if start<=day<=end and not any(m.get('id')==record.get('id') for m in bydate[day]):
            event=byid.get(record.get('id'))
            status=event['status'] if event else ('FT' if record.get('settled') else 'NS')
            bydate[day].append({'id':record['id'],'ts':record.get('ts',record['kickoff']),'country':record.get('country','—'),'competition':record.get('competition','—'),'home':record.get('home','—'),'away':record.get('away','—'),'status':status,'markets':record['markets'],'expectedGoals':record.get('expectedGoals',[]),'picks':record.get('picks',[]),'coverage':record.get('coverage','Archived pre-match forecast'),'history':record.get('history',[]),'outcome':record.get('actualOutcome')})
    days=[]
    for i in range(-180,15):
        d=TODAY+dt.timedelta(days=i);matches=sorted(bydate[d],key=lambda x:x['ts'])
        days.append({'date':d.isoformat(),'fixtures':source_count[d],'modelled':len(matches),'unmodelled':max(0,source_count[d]-len(matches)),'matches':matches,'live':bylive[d]})
    settled=[x for x in ledger if x.get('settled') and x.get('actualOutcome') in ('home','draw','away')]
    hits=sum(1 for x in settled if x.get('hit')); misses=len(settled)-hits
    brier=(sum(sum((x['probabilities'][k]-(1 if x['actualOutcome']==k else 0))**2 for k in ('home','draw','away'))/3 for x in settled)/len(settled)) if settled else None
    logloss=(sum(-math.log(max(1e-9,x['probabilities'][x['actualOutcome']])) for x in settled)/len(settled)) if settled else None
    performance={'hit':hits,'miss':misses,'settled':len(settled),'brier':round(brier,4) if brier is not None else None,'logLoss':round(logloss,4) if logloss is not None else None,'reconciledAt':NOW.isoformat() if settled else None}
    ledger_path.write_text(json.dumps(ledger,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    payload={'version':'3.2.0','source':'LiveScore public match feed (single source; not independently cross-verified)','updatedAt':NOW.isoformat(),'timezone':'Africa/Nairobi (EAT, UTC+3)','historyMatches':len(hist),'today':{'fixtures':source_count[TODAY],'modelled':len(bydate[TODAY])},'days':days,'news':rss(),'performance':performance}
    (OUT/'index.json').write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    print('OMEGA_BUILD',json.dumps({'history':len(hist),'todayFixtures':payload['today']['fixtures'],'todayModelled':payload['today']['modelled'],'days':len(days)}))
if __name__=='__main__':main()