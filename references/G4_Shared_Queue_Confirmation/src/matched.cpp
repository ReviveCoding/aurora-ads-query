#include "common.hpp"

// Each opportunity has two actual requests competing for a single paid call.
struct Task {bool clear; int expiry; Service service; double archive;};
struct Background {int type;Task job;};
struct Opportunity {
    array<Task,2> targets;
    vector<Background> other;
    int rank,high_side;
    double draw;
};
const vector<std::string> names={"stationary_normal","stationary_congested","switch128","switch16","equal_risk","lag32","archive25","common_outage","geometric128","geometric16","independent"};
const vector<std::string> methods={"uniform","memory48","signed_guard"};
struct Choice {array<double,4> experts;double left;};
struct Evidence {
    int choice=0,label=-1;
    array<double,4> score{};
};
class Router {
    int mode,lag;
    vector<Evidence> stored;
    vector<vector<std::pair<int,int>>> deliveries;
    vector<Choice> issued;
    array<array<int,2>,2> count{},negative{};
    array<double,4> score{},squared{};
    void update_window(int pos,int sign,int k){
        if(pos<0 || stored[pos].label<0) return;
        const auto& h=stored[pos];count[k][h.choice]+=sign;negative[k][h.choice]+=sign*h.label;
    }
public:
    int published=0;
    Router(int mode_,int lag_,int slots):mode(mode_),lag(lag_),stored(slots),deliveries(slots+6),issued(slots){}
    Choice choose(int t){
        // Deliveries are installed before this tick's decision. Late or lost observations were never scheduled.
        for(auto [slot,label]:deliveries[t]){
            auto& h=stored[slot]; h.label=label;
            const auto& plan=issued[slot];double chosen=h.choice?1-plan.left:plan.left;
            for(int j=0;j<4;j++){
                double pe=h.choice?1-plan.experts[j]:plan.experts[j];
                h.score[j]=(pe-.5)*(label-.25)/chosen;
            }
        }
        int stamp=t-lag;
        const int windows[]={12,48};
        for(int j=0;j<2;j++){update_window(stamp,1,j);update_window(stamp-windows[j],-1,j);}
        if(stamp>=0 && stored[stamp].label>=0) ++published;
        for(int j=0;j<4;j++){
            if(stamp>=0){auto v=stored[stamp].score[j];score[j]+=v;squared[j]+=v*v;}
            if(stamp>=192){auto v=stored[stamp-192].score[j];score[j]-=v;squared[j]-=v*v;}
        }
        array<double,4> experts{};
        for(int j=0;j<2;j++){
            double left=(1.+negative[j][0])/(4.+count[j][0]);
            double right=(1.+negative[j][1])/(4.+count[j][1]);
            double se=std::sqrt(left*(1-left)/(5.+count[j][0])+right*(1-right)/(5.+count[j][1]));
            experts[j]=std::abs(left-right)>se?(left>right?.85:.15):.5;
            experts[j+2]=1-experts[j];
        }
        double prob=.5;
        if(mode==1) prob=experts[1];
        if(mode==2 && stamp>=23){
            int best=-1;double best_lower=0;
            for(int j=0;j<4;j++){
                if(2*lag>windows[j%2]) continue;
                double lower=score[j]-1.64*std::sqrt(std::max(0.,squared[j]));
                if(lower>best_lower){best=j;best_lower=lower;}
            }
            if(best>=0) prob=experts[best];
        }
        return {experts,prob};
    }
    void record(int t,const Choice& choice,int selected){issued[t]=choice;stored[t].choice=selected;}
    void enqueue(int slot,int returned_at,int label){deliveries.at(returned_at).emplace_back(slot,label);}
};
struct Statistics {
    int pairs=0,background=0,U=0,W=0,feasible=0,background_U=0,background_feasible=0,
        b=0,a=0,late=0,bg_late=0,bg_wait=0,wait=0,focused=0,at_high=0,signed_labels=0,
        bg_loss_flips=0,bg_gain_flips=0;
    vector<int> bg_out,waits;
};
vector<Opportunity> generate(Random& r,int env,int slots){
    bool normal=env==0;
    int high=r.yes(.5);
    vector<Opportunity> tape; tape.reserve(slots);
    for(int t=0;t<slots;t++){
        if(t>0){
            if(env==10)high=r.yes(.5);
            else if(env==8||env==9){if(r.yes(1./(env==8?128:16)))high=1-high;}
            else if(env!=0&&env!=1&&env!=4 && t%(env==3?16:128)==0)high=1-high;
        }
        Opportunity slot{}; slot.high_side=high;slot.draw=r.uniform();
        for(int j=0;j<2;j++){
            double shortfall=(env!=4&&j==high)?8./17:.1;
            slot.targets[j]={!r.yes(shortfall),r.hazard(.16),make_service(r,1,0),r.uniform()};
        }
        int n=r.poisson(normal?2.:4.3);slot.rank=int(r.uniform()*(n+1));
        for(int j=0;j<n;j++){
            int type=r.yes(.6)?0:1;bool busy=r.yes(.4);
            slot.other.push_back({type,{r.yes(.72),r.hazard(busy?.16:.045),make_service(r,busy,type),1.}});
        }
        tape.push_back(std::move(slot));
    }
    return tape;
}
Statistics evaluate(const vector<Opportunity>& tape,int env,int method,int phase){
    Router router(method,env==5?32:4,tape.size());
    ServicePool work(false,env==7,phase);Statistics res;
    for(int t=0;t<(int)tape.size();t++){
        const auto& slot=tape[t];Choice choice=router.choose(t);
        int chosen=slot.draw>=choice.left;
        router.record(t,choice,chosen);res.focused+=choice.left!=.5;res.at_high+=chosen==slot.high_side;
        ++res.pairs;res.feasible+=slot.targets[0].clear+slot.targets[1].clear;
        res.U+=slot.targets[1-chosen].clear;res.W+=!slot.targets[1-chosen].clear;
        for(int k=0;k<=(int)slot.other.size();k++){
            if(k==slot.rank){
                const auto& job=slot.targets[chosen];auto b=work.book(t,job.service);++res.b;
                int age=b.finish-t;bool late=age>horizon||age>=job.expiry;
                bool observed=!late&&b.success;res.U+=observed&&job.clear;res.late+=late;
                res.wait+=b.wait;res.waits.push_back(b.wait);
                if(observed && (env!=6||job.clear||job.archive<.25))
                    router.enqueue(t,b.finish,!job.clear);
            } else {
                const auto& other=slot.other[k-(k>slot.rank)];const auto& job=other.job;
                auto b=work.book(t,job.service);res.b+=other.type==0;res.a+=other.type==1;
                int age=b.finish-t;bool late=age>horizon||age>=job.expiry;
                bool useful=job.clear&&b.success&&!late;
                ++res.background;res.background_feasible+=job.clear;res.background_U+=useful;
                res.bg_late+=late;res.bg_wait+=b.wait;res.bg_out.push_back(useful);
                res.waits.push_back(b.wait);res.wait+=b.wait;
            }
        }
    }
    res.signed_labels=router.published;
    return res;
}
int main(int argc,char** argv){
    if(argc!=5) return 2;
    int env=std::stoi(argv[1]),pools=std::stoi(argv[2]),slots=std::stoi(argv[3]);uint64_t seed0=std::stoull(argv[4]);
    std::cout<<"scenario,pool,seed,arm,pairs,background,feasible_target,U_target,W_target,feasible_bg,U_bg,B,A,fees_cents,loss_cents,late_target,late_bg,wait_bg,wait_all,wait_p95,focused,higher_side,mature_signed,bg_gains,bg_losses\n";
    for(int i=0;i<pools;i++){
        auto seed=seed0+10000*env+i;Random r(seed);int phase=int(r.uniform()*120);
        auto tape=generate(r,env,slots);vector<int> base;int count=-1,fees=-1;
        for(int m=0;m<3;m++){
            auto s=evaluate(tape,env,m,phase);int gain=0,loss=0;
            if(!m){base=s.bg_out;count=s.a+s.b;fees=32*s.b+48*s.a;}
            assert(count==s.a+s.b&&fees==32*s.b+48*s.a&&s.b+s.a==slots+s.background);
            for(size_t j=0;j<base.size();j++){gain+=s.bg_out[j]>base[j];loss+=s.bg_out[j]<base[j];}
            std::cout<<names[env]<<','<<i<<','<<seed<<','<<methods[m];
            for(int x:{s.pairs,s.background,s.feasible,s.U,s.W,s.background_feasible,s.background_U,s.b,s.a,
                       fees,1800*s.W+600*(s.feasible+s.background_feasible-s.U-s.background_U)+fees,
                       s.late,s.bg_late,s.bg_wait,s.wait,p95(s.waits),s.focused,s.at_high,s.signed_labels,gain,loss})
                std::cout<<','<<x;
            std::cout<<'\n';
        }
    }
}
