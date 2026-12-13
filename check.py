"""Score synthetic WorkElate replays offline. Reads no data outside the given files."""
import argparse, json, hashlib, sys
from pathlib import Path
from collections import Counter
def records(path):
    with path.open(encoding='utf8') as f:
        for i,s in enumerate(f,1):
            if not s.strip(): continue
            row=json.loads(s)
            if not isinstance(row,dict) or not isinstance(row.get('q'),str):
                raise ValueError(f'Expected one object with a string q at line {i}')
            yield row
def sha(x):
    if isinstance(x,dict) and 'riders' in x:
        if not isinstance(x['riders'],list):raise ValueError('riders must be a list')
        x=dict(x,riders=sorted(x['riders']))
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def check(folder,file):
    target={r['q']:r for r in records(folder/'checks.jsonl')}
    groups=[x for x in next(iter(target.values())) if x!='q']
    seen=set();correct=Counter();complete=0;errors=[]
    for r in records(file):
        key=r['q']
        if key not in target or key in seen:raise ValueError('Repeated or unknown q: '+key)
        if set(r)-set(groups)-{'q'}:raise ValueError('Unexpected top-level field. Keep prose in your demo.')
        seen.add(key);bad=[]
        for k in groups:
            if k in r and sha(r[k])==target[key][k]:correct[k]+=1
            else:bad.append(k)
        if not bad:complete+=1
        elif len(errors)<6:errors.append((key,bad))
    print(f'{complete}/{len(target)} complete | {len(target)-len(seen)} missing')
    print(' | '.join(f'{g} {correct[g]}/{len(target)}' for g in groups))
    count=len(groups)*len(target)
    print(f"Correct groups {sum(correct.values())}/{count} | {20*sum(correct.values())/count:.2f}/20")
    for k,v in errors:print('Inspect',k,', '.join(v))
    if complete==len(target):print('PASS');return 0
    return 1
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('track',choices=['renewal'])
    parser.add_argument('size',choices=['1000','10000'])
    parser.add_argument('output',type=Path)
    parser.add_argument('--data',type=Path,default=Path(__file__).resolve().parent/'data')
    args=parser.parse_args()
    try:sys.exit(check(args.data/args.size/args.track,args.output))
    except (ValueError,TypeError,OSError) as error:sys.exit('Could not grade: '+str(error))
