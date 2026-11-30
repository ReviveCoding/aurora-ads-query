"""Apply a read-only timing probe to a temporary copy of the locked simulator."""
from pathlib import Path
from hashlib import sha256
import subprocess

ROOT=Path(__file__).resolve().parents[1]
HEADER='scenario,pool,unack,singleton_events,events_with_peer,disjoint_pairs,largest_group,n\n'

def build(directory):
    src=ROOT/'src/natural.cpp'
    lock=(ROOT/'evidence/natural_pre_confirmation.sha256').read_text().splitlines()
    expected=next(s.split()[0] for s in lock if s.split()[1]=='src/natural.cpp')
    if sha256(src.read_bytes()).hexdigest()!=expected:raise ValueError('source differs from locked natural decision engine')
    code=src.read_text()
    replacements=[
        ('struct Metrics {','struct Metrics {\n    vector<int> opportunity_minutes;'),
        ('++r.m.unack;auto [event,q]', 'r.m.opportunity_minutes.push_back(clock);++r.m.unack;auto [event,q]'),
        ('    const auto& res=all[arm]; const auto& m=res.m;',
         '''    const auto& res=all[arm]; const auto& m=res.m;
    if(arm==5){
        int singles=0,grouped=0,pairs=0,peak=0;
        for(size_t i=0;i<m.opportunity_minutes.size();){
            size_t end=i+1;
            while(end<m.opportunity_minutes.size()&&m.opportunity_minutes[i]==m.opportunity_minutes[end])++end;
            int count=end-i;
            if(count==1)++singles;else grouped+=count;
            pairs+=count/2;peak=std::max(peak,count);i=end;
        }
        assert(singles+grouped==m.unack);
        std::cerr<<scenarios[env]<<','<<rep<<','<<m.unack<<','<<singles<<','<<grouped<<','<<pairs<<','<<peak<<','<<worlds.size()<<std::endl;
    }''')]
    for before,after in replacements:
        if code.count(before)!=1:raise ValueError('nonunique observer location')
        code=code.replace(before,after)
    generated=directory/'natural_observed.cpp';generated.write_text(code)
    target=directory/'observed'
    subprocess.run(['g++','-std=c++17','-O3','-I',str(src.parent),str(generated),'-o',str(target)],check=True)
    return target

def run(binary,table,env,pools,n,seed,destination):
    with destination.open('w') as f:
        f.write(HEADER);f.flush()
        subprocess.run([str(binary),str(table),str(env),str(pools),str(n),str(seed),'0'],
                       check=True,stdout=subprocess.DEVNULL,stderr=f)
