#define G4_TEST
#include "natural.cpp"

int main(int argc,char** argv){
    if(argc!=6)return 2;
    Table original=read_table(argv[1]),alternative=original;
    // Only change entries used by the candidate in the ordinary tier.
    for(int layout=0;layout<3;layout++)for(int busy=0;busy<2;busy++)for(int p=0;p<2;p++)
        for(int age=0;age<=4;age++)for(int b=-1;b<=1;b++)for(int a=-1;a<=1;a++)for(int tried=0;tried<4;tried++){
            World key{};key.layout=layout;key.busy=busy;State s;s.pending=p;s.tried=tried;s.budget=b;s.approval=a;
            auto index=&lookup(original,key,s,age)-original.data();
            auto& row=alternative[index];
            row.first=(row.learned==Run&&(a!=1||b!=1))?Defer:row.learned;
            row.deadline=false;
        }
    int env=std::stoi(argv[2]),pools=std::stoi(argv[3]),n=std::stoi(argv[4]);uint64_t base=std::stoull(argv[5]);
    std::cout<<"scenario,pool,seed,arm,n,feasible,U,W,B,A,fees_cents,loss_cents,expired,ordinary_n,ordinary_U,ordinary_W,wait_sum,late_calls\n";
    for(int rep=0;rep<pools;rep++){
        auto seed=base+10000*env+rep;Random rng(seed);int phase=int(840*rng.uniform());vector<int> layout(n);
        for(int i=0;i<n;i++)layout[i]=i%3;
        std::shuffle(layout.begin(),layout.end(),rng.engine);
        vector<World> worlds;worlds.reserve(n);
        for(int tick=0;(int)worlds.size()<n;tick++){
            int count=rng.poisson(crowded(env)?10.5:5.5);
            while(count-->0&&(int)worlds.size()<n)worlds.push_back(make_world(rng,tick,layout[worlds.size()]));
        }
        for(int a:{0,1,2,5,6}){
            auto res=simulate(worlds,a==6?alternative:original,std::min(a,5),env,phase,false);
            array<int,13> sums{};
            for(size_t i=0;i<worlds.size();i++){
                auto& w=worlds[i];auto& o=res.out[i];int f=w.bits[0]*w.bits[1],fee=32*o.b+48*o.a;
                int ordinary=!w.tier;
                array<int,13> vals={f,o.u,o.w,o.b,o.a,fee,1800*o.w+600*(f-o.u)+fee,o.expired,
                    ordinary,ordinary*o.u,ordinary*o.w,o.wait,o.late};
                for(int j=0;j<13;j++)sums[j]+=vals[j];
            }
            std::cout<<scenarios[env]<<','<<rep<<','<<seed<<','<<(a==6?"ordinary_planner":arms[a])<<','<<n;
            for(int v:sums)std::cout<<','<<v;
            std::cout<<'\n';
        }
    }
}
