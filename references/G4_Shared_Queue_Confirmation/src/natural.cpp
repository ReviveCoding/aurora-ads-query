#include "common.hpp"

struct PolicyRow {int simple,first,learned;bool deadline,alarm;};
using Table=vector<PolicyRow>;
Table read_table(const std::string& path){
    std::ifstream f(path); Table tab; PolicyRow row;
    while(f>>row.simple>>row.first>>row.learned>>row.deadline>>row.alarm)tab.push_back(row);
    if(tab.size()!=3*2*2*2*5*3*3*4)throw std::runtime_error("action table length");
    return tab;
}
struct State {
    int budget=-1,approval=-1,tried=0,last=0,waiting=-1,finish=-1,side_at=-1,audit_id=-1;
    bool pending=false,success=false,strict=false,early=false;
};
const PolicyRow& lookup(const Table& t,const World& w,const State& s,int age){
    int k=w.layout; k=k*2+w.tier;k=k*2+w.busy;k=k*2+s.pending;k=k*5+age;
    k=k*3+s.budget+1;k=k*3+s.approval+1;k=k*4+s.tried;return t.at(k);
}
struct Label {int issued;int shortfall;};
class AuditHistory {
    int seen=0;
    std::deque<Label> received;
    std::deque<int> history;
public:
    int published=0,negatives=0;
    void on_receipt(int issued,int shortfall){received.push_back({issued,shortfall});}
    std::pair<int,double> on_opportunity(){
        int id=seen++;
        for(auto it=received.begin();it!=received.end();){
            if(id-it->issued<16){++it;continue;}
            history.push_back(it->shortfall);++published;negatives+=it->shortfall;
            if(history.size()>24)history.pop_front();
            it=received.erase(it);
        }
        double q=.5;
        if(history.size()>=10)
            q=(1.+std::accumulate(history.begin(),history.end(),0))/(2.+history.size())>=.25?.75:1./6;
        return {id,q};
    }
};
struct Outcome {int u=0,w=0,b=0,a=0,expired=0,wait=0,late=0;};
struct Metrics {
    int side=0,side_veto=0,ext_veto=0,races=0,strict=0,unack=0,paid_unack=0,audits=0,received=0,
        hist=0,hist_neg=0,q_low=0,q_cold=0,q_high=0,late=0,positive_flag=0,clear=0,hold=0;
    vector<int> waits;
};
struct RunResult {vector<Outcome> out; Metrics m;};
const vector<std::string> arms={"rule","first_receipt","learned_2","fixed_low","fixed_high","adaptive"};
const vector<std::string> scenarios={"normal_uniform","congested_selective","normal_selective","congested_uniform","common_outage","switching","selective_archive25"};

bool crowded(int env){return env==1||env==3||env==4||env==6;}
// Generate the emitted observation; the decision rule only sees its three-valued status.
int warning(const World& w,int clock,int env,int phase){
    bool selective=env==1||env==2||env==4||env==6||(env==5&&((clock+phase)/140)%2);
    double coverage=selective?(w.bits[0]?.95:.60):.80;
    if(incident_at(clock,env==4,phase)||w.cover>=coverage) return -1;
    return int(w.label<(w.bits[0]?.05:.90));
}
RunResult simulate(const vector<World>& worlds,const Table& table,int arm,int env,int phase,bool unlimited){
    ServicePool servers(unlimited,env==4,phase);
    vector<vector<int>> calendar(worlds.back().arrival+horizon+1);
    vector<State> states(worlds.size()); RunResult r{vector<Outcome>(worlds.size()),{}};
    AuditHistory history; int terminals=0;
    for(int id=0;id<(int)worlds.size();++id){
        const auto& w=worlds[id];auto& s=states[id];s.pending=w.subscribed;
        s.budget=w.layout==0?w.bits[0]:-1;s.approval=w.layout!=2?w.bits[1]:-1;
        calendar[w.arrival].push_back(id);
    }
    for(int clock=0;clock<(int)calendar.size();++clock){
        auto& ready=calendar[clock];std::sort(ready.begin(),ready.end());
        for(int id:ready){
            const World& w=worlds[id];State& s=states[id];Outcome& o=r.out[id];
            int age=clock-w.arrival; bool open=age<w.expiry;
            bool paid=s.waiting==Budget||s.waiting==Approval;
            if(paid && clock==s.finish && s.success){
                if(s.waiting==Budget)s.budget=w.bits[0];else s.approval=w.bits[1];
                if(open && s.audit_id>=0){
                    ++r.m.received;
                    if(env!=6||w.bits[0]||w.archive<.25)history.on_receipt(s.audit_id,1-w.bits[0]);
                }
            }
            if(s.pending && w.push<=age){s.pending=false;s.budget=w.bits[0];}
            bool high=w.tier&&w.busy; bool suite=arm>=3;
            int move=Defer; bool strict_next=false,early_next=false;
            int audit_next=-1;
            if(open){
                const auto& row=lookup(table,w,s,age);
                bool can_budget=age<=2 && !(s.tried&1);
                move=arm==0?row.simple:(arm==1?row.first:(arm==2||high?row.learned:row.first));
                early_next=(arm==1||(suite&&!high))&&row.deadline;
                if(s.strict) move=s.budget==1?Run:Defer;
                else if(suite){
                    if(move==Run && s.side_at>=0 && s.budget==1 && s.approval<0 && clock>=s.side_at){
                        move=Defer;++r.m.side_veto;
                    }else if(high && move==Run && s.budget<0 && s.approval<0){
                        move=Defer;++r.m.hold;
                    }else if(high && row.alarm && move==Run){
                        int signal=warning(w,clock,env,phase);
                        bool verify=signal==1;
                        if(signal==1)++r.m.positive_flag;
                        if(signal==0)++r.m.clear;
                        if(signal<0){
                            ++r.m.unack;auto [event,q]=history.on_opportunity();
                            if(arm==3) q=1./6;
                            if(arm==4) q=.75;
                            r.m.q_low+=q<.4;r.m.q_cold+=q==.5;r.m.q_high+=q>.6;
                            verify=w.lottery<q;r.m.paid_unack+=verify;
                            if(w.lottery<1./6){audit_next=event;++r.m.audits;assert(verify);}
                        }
                        if(verify){move=Budget;strict_next=true;++r.m.strict;}
                    }else if(w.tier && move==Run && s.approval==1 && s.budget<0 && !can_budget
                             && warning(w,clock,env,phase)==1){
                        move=Defer;++r.m.ext_veto;
                    }else if(high && move==Wait && s.approval==1 && s.budget<0 && s.pending && can_budget){
                        move=Budget;early_next=true;++r.m.races;
                    }
                    if(high && move==Budget && w.layout==2 && !w.subscribed && s.budget<0 && s.approval<0 && s.tried==2){
                        ++r.m.side;
                        // The independent notification becomes available at t+2 only for an actual denial.
                        if(!w.bits[1] && !incident_at(clock+2,env==4,phase))s.side_at=clock+2;
                    }
                }
            }
            if(move==Run||move==Defer){
                bool feasible=w.bits[0]&&w.bits[1];o.u=move==Run&&feasible;o.w=move==Run&&!feasible;
                o.expired=!open&&feasible;
                ++terminals;continue;
            }
            s.last=age;s.waiting=move;s.strict=strict_next;s.audit_id=audit_next;s.early=early_next;
            int next=clock+1;
            if(move==Budget||move==Approval){
                int type=move-Budget; assert(age<=2 && !(s.tried&(1<<type)));
                auto booked=servers.book(clock,w.services[age][type]);
                s.tried|=1<<type;s.finish=booked.finish;s.success=booked.success;
                o.b+=type==0;o.a+=type==1;o.wait+=booked.wait;r.m.waits.push_back(booked.wait);
                bool late=s.finish>w.arrival+horizon || s.finish>=w.arrival+w.expiry;
                o.late+=late; r.m.late+=late;
                next=std::min(s.finish,w.arrival+horizon);
                if(early_next&&s.pending&&w.push<w.expiry)
                    next=std::min(next,w.arrival+w.push);
            }else{s.finish=-1;s.success=false;}
            assert(next>clock&&next<=w.arrival+horizon);
            calendar[next].push_back(id);
        }
    }
    assert(terminals==(int)worlds.size());r.m.hist=history.published;r.m.hist_neg=history.negatives;
    return r;
}
void print_header(){
    std::cout<<"scenario,pool,seed,arm,n,feasible,U,W,B,A,fees_cents,loss_cents,expired,wait_sum,wait_p95,late_calls,ordinary_n,ordinary_U,ordinary_W,ordinary_expired,ordinary_wait,ordinary_calls,ordinary_late,ordinary_use_gains,ordinary_use_losses,ordinary_wrong_new,ordinary_wrong_saved,ordinary_expired_new,ordinary_expired_saved,wrong_new_rule,wrong_saved_rule,use_gain_rule,use_loss_rule,use_gain_learned,use_loss_learned,side,side_veto,extension_veto,races,strict,unack,paid_unack,audits,signed,published,published_short,q_low,q_cold,q_high,positive_flag,clear,hold\n";
}
void emit(const vector<World>& worlds,const vector<RunResult>& all,int env,int rep,uint64_t seed,int arm){
    const auto& res=all[arm]; const auto& m=res.m;
    long vals[29]={};
    for(size_t i=0;i<worlds.size();i++){
        auto o=res.out[i],s=all[0].out[i],f=all[1].out[i],l=all[2].out[i];
        bool good=worlds[i].bits[0]&&worlds[i].bits[1];
        vals[0]+=good;vals[1]+=o.u;vals[2]+=o.w;vals[3]+=o.b;vals[4]+=o.a;
        vals[5]+=32*o.b+48*o.a;vals[6]+=1800*o.w+600*(int(good)-o.u)+32*o.b+48*o.a;
        vals[7]+=o.expired;vals[8]+=o.wait;
        if(!worlds[i].tier){
            ++vals[9];vals[10]+=o.u;vals[11]+=o.w;vals[12]+=o.expired;vals[13]+=o.wait;vals[14]+=o.a+o.b;vals[15]+=o.late;
            vals[16]+=o.u>f.u;vals[17]+=o.u<f.u;vals[18]+=o.w>f.w;vals[19]+=o.w<f.w;
            vals[20]+=o.expired>f.expired;vals[21]+=o.expired<f.expired;
        }
        vals[22]+=o.w>s.w;vals[23]+=o.w<s.w;vals[24]+=o.u>s.u;vals[25]+=o.u<s.u;
        vals[26]+=o.u>l.u;vals[27]+=o.u<l.u;
    }
    std::cout<<scenarios[env]<<','<<rep<<','<<seed<<','<<arms[arm]<<','<<worlds.size();
    for(int i=0;i<=8;i++)std::cout<<','<<vals[i];
    std::cout<<','<<p95(m.waits)<<','<<m.late;
    for(int i=9;i<28;i++)std::cout<<','<<vals[i];
    for(int x:{m.side,m.side_veto,m.ext_veto,m.races,m.strict,m.unack,m.paid_unack,m.audits,m.received,m.hist,m.hist_neg,m.q_low,m.q_cold,m.q_high,m.positive_flag,m.clear,m.hold})std::cout<<','<<x;
    std::cout<<'\n';
}
#ifndef G4_TEST
int main(int argc,char** argv){
    if(argc!=7){std::cerr<<"natural table scenario pools size seed_base unlimited\n";return 2;}
    auto table=read_table(argv[1]);int env=std::stoi(argv[2]),pools=std::stoi(argv[3]),n=std::stoi(argv[4]);
    uint64_t base=std::stoull(argv[5]);bool unlimited=std::stoi(argv[6]);assert(n%3==0);
    print_header();
    for(int rep=0;rep<pools;rep++){
        auto seed=base+10000*env+rep;Random rng(seed);int phase=int(840*rng.uniform());
        vector<int> layouts(n);for(int i=0;i<n;i++)layouts[i]=i%3;
        std::shuffle(layouts.begin(),layouts.end(),rng.engine);
        vector<World> worlds;worlds.reserve(n);
        for(int minute=0;(int)worlds.size()<n;minute++){
            int count=rng.poisson(crowded(env)?10.5:5.5);
            while(count-->0&&(int)worlds.size()<n){int layout=layouts[worlds.size()];worlds.push_back(make_world(rng,minute,layout));}
        }
        vector<RunResult> all;
        for(int arm=0;arm<6;arm++)all.push_back(simulate(worlds,table,arm,env,phase,unlimited));
        for(int arm=0;arm<6;arm++)emit(worlds,all,env,rep,seed,arm);
    }
}
#endif
