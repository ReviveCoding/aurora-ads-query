"""Explicit production-only world generation and frozen comparison adapter."""
import math
from dataclasses import asdict, replace
from pathlib import Path
import random
import subprocess
import tempfile
from experiments.cancel_queue import run as f08
from .design import ENVIRONMENTS, fingerprint, seed
from .engine import World

HERE=Path(__file__).resolve().parent


def compile_native(work):
    f08.build(work)
    expected={name:digest for digest,name in (line.split(maxsplit=1) for line in
              (f08.REF/"MANIFEST.sha256").read_text().splitlines())}
    if f08.digest(f08.REF/"src/matched.cpp")!=expected["src/matched.cpp"]:
        raise ValueError("matched source differs from frozen manifest")
    source=(f08.HERE/"pilot.cpp").read_text()
    (work/"f08_engine.hpp").write_text(source[:source.index("int main(int argc, char** argv)")])
    def compile_file(src,name,includes=()):
        binary=work/name
        subprocess.run(["g++","-O2","-std=c++17",*(str(x) for x in includes),str(src),"-o",str(binary)],check=True)
        return binary
    binary=compile_file(HERE/"native.cpp","export",("-I",work,"-I",f08.REF/"src","-I",f08.HERE))
    matched=compile_file(f08.REF/"src/matched.cpp","matched")
    return binary,matched


def poisson(rng, rate):
    value=1.
    k=0
    while value>math.exp(-rate):
        k+=1
        value*=rng.random()
    return k-1


def read_export(stream,n):
    phase=int(next(stream))
    rows=[]
    for line in stream:
        v=line.split()
        if len(v)!=31:
            raise ValueError("incomplete native request")
        services=tuple((bool(int(v[k])),int(v[k+1]),float(v[k+2])) for k in range(13,31,3))
        w=World(*map(int,v[:6]),tuple(map(int,v[6:8])),bool(int(v[8])),*map(float,v[9:13]),services,len(rows))
        if w.arrival<0 or rows and rows[-1].arrival>w.arrival:
            raise ValueError("out-of-order native arrivals")
        rows.append(w)
    if len(rows)!=n:
        raise ValueError("native export differs from original planned denominator")
    return rows,phase


def read_oracle(stream,n):
    arms=(0,1,2,3,5,6,7,8)
    rows={}
    for line in stream:
        arm,i,*values=map(int,line.split())
        if (arm not in arms or i not in range(n) or (arm,i) in rows or
                len(values)<9 or (len(values)-7)%2 or values[-1] not in (0,1)):
            raise ValueError("invalid frozen decision/outcome identity")
        rows[arm,i]=values
    if len(rows)!=len(arms)*n:
        raise ValueError("missing frozen decision/outcome rows")
    return rows


def tape_keys(worlds,phase):
    potentials=[]
    schedule=[]
    for i,w in enumerate(worlds):
        if w.request_id!=i:
            raise ValueError("arrival pair request ID or order changed")
        record=asdict(w)
        schedule.append((i,record.pop("arrival")))
        potentials.append(record)
    latent=fingerprint(dict(phase=phase,requests=potentials))
    arrivals=fingerprint(schedule)
    return dict(potential_hash=latent,arrival_hash=arrivals,world=fingerprint([latent,arrivals]))


def with_arrivals(worlds,arrivals):
    values=tuple(arrivals)
    if any(type(t) is not int or t<0 or i and t<values[i-1] for i,t in enumerate(values)):
        raise ValueError("invalid arrival schedule")
    return tuple(replace(w,arrival=t) for w,t in zip(worlds,values,strict=True))


def arrival_schedule(n,rate,stream,burst=False):
    if type(n) is not int or n<0 or not math.isfinite(rate) or rate<=0:
        raise ValueError("invalid planned arrivals or rate")
    rng=random.Random(stream)
    arrivals=[]
    t=0
    while len(arrivals)<n:
        current=rate*(1.8 if t%8<4 else .2) if burst else rate
        count=min(poisson(rng,current),n-len(arrivals))
        arrivals.extend([t]*count)
        t+=1
    return arrivals


def generate(binary,split,scenario,pool,n):
    world_seed=seed(split,scenario,pool)
    env=ENVIRONMENTS[scenario]
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)
        native_env=scenario if scenario<=6 else (1 if env.shortage_coverage!=.8 else 0)
        subprocess.run([binary,str(world_seed),str(native_env),str(n),f08.TABLE,path,
                        "compare-frozen" if scenario<=6 else "tape-only"],check=True)
        with (path/"worlds").open() as stream:
            rows,phase=read_export(stream,n)
        if scenario>=7:
            # Independent arrival stream: service potential draws do not shift when timing is perturbed.
            rows=with_arrivals(rows,arrival_schedule(n,env.rate,seed(split,scenario,pool,"stress"),env.arrival=="burst"))
        oracle=None
        if scenario<=6:
            with (path/"oracle").open() as stream:
                oracle=read_oracle(stream,n)
    return tuple(rows),phase,oracle

