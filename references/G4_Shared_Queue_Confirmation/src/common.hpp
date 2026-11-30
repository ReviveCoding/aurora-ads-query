#pragma once
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <deque>
#include <fstream>
#include <iostream>
#include <numeric>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>
using std::array;
using std::vector;
constexpr int horizon = 4;
enum Move { Run, Defer, Wait, Budget, Approval };

struct Random {
    std::mt19937_64 engine;
    explicit Random(uint64_t seed):engine(seed){}
    double uniform(){return (engine() >> 11) * 0x1.0p-53;}
    bool yes(double p){return uniform() < p;}
    int hazard(double p){for(int t=1;t<=horizon;t++) if(yes(p)) return t; return horizon+1;}
    int poisson(double rate){
        double threshold=std::exp(-rate), product=1;
        int draws=0; do { ++draws; product*=uniform(); } while(product>threshold);
        return draws-1;
    }
};
struct Service { bool success; int duration; double survive_incident; };
Service make_service(Random& rng, bool busy, int type){
    constexpr double ok[2][2]={{.94,.96},{.80,.84}};
    constexpr double fast[2][2]={{.80,.52},{.34,.61}};
    constexpr double slow[2][2]={{.32,.28},{.16,.26}};
    bool success=rng.yes(ok[busy][type]);
    int duration=rng.yes(success?fast[busy][type]:slow[busy][type])?1:2;
    return {success,duration,rng.uniform()};
}
struct World {
    int arrival,layout,tier,busy,expiry,push;
    array<int,2> bits;
    bool subscribed;
    Service services[3][2];
    double cover,label,lottery,archive;
};
World make_world(Random& r,int arrival,int layout){
    World w{};
    w.arrival=arrival; w.layout=layout;
    w.tier=r.yes(.35); w.busy=r.yes(.40);
    w.bits={r.yes(w.tier?.90:.62),r.yes(w.tier?.87:.64)};
    const double sub[]={0,.40,.18};
    w.subscribed=r.yes(sub[layout]); w.expiry=r.hazard(w.busy?.16:.045);
    w.push=w.subscribed?r.hazard(w.busy?.48:.74):horizon+1;
    for(auto& pair:w.services) for(int k=0;k<2;k++) pair[k]=make_service(r,w.busy,k);
    w.cover=r.uniform();w.label=r.uniform();w.lottery=r.uniform();w.archive=r.uniform();
    return w;
}
bool incident_at(int minute,bool enabled,int phase){return enabled && (minute+phase)%120<20;}
struct Booking {int finish,wait; bool success;};
class ServicePool {
    vector<int> available;
    bool no_contention,incident;
    int phase;
public:
    ServicePool(bool unlimited,bool outages,int ph):available(8,0),no_contention(unlimited),incident(outages),phase(ph){}
    Booking book(int now,const Service& job){
        auto worker=std::min_element(available.begin(),available.end());
        int start=no_contention?now:std::max(now,*worker);
        bool disrupted=incident_at(start,incident,phase);
        int finish=start+job.duration+2*disrupted;
        if(!no_contention) *worker=finish;
        return {finish,start-now,job.success && (!disrupted || job.survive_incident<.5)};
    }
};
inline int p95(vector<int> x){if(x.empty()) return 0;size_t i=(95*x.size()+99)/100-1;
    std::nth_element(x.begin(),x.begin()+i,x.end());return x[i];}
