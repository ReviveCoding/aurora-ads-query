#define G4_TEST
#include "natural.cpp"

int main(int argc,char** argv){
    if(argc!=7) return 2;
    auto table=read_table(argv[1]);int env=std::stoi(argv[2]),pools=std::stoi(argv[3]),n=std::stoi(argv[4]);
    uint64_t base=std::stoull(argv[5]);bool unlimited=std::stoi(argv[6]);
    std::cout<<"scenario,pool,capacity,arm,layout,tier,busy,n,feasible,U,W,B,A,wait,late,expired\n";
    for(int rep=0;rep<pools;rep++){
        Random rng(base+10000*env+rep);int phase=int(840*rng.uniform());vector<int> layout(n);
        for(int i=0;i<n;i++)layout[i]=i%3;
        std::shuffle(layout.begin(),layout.end(),rng.engine);
        vector<World> worlds;worlds.reserve(n);
        for(int tick=0;(int)worlds.size()<n;tick++){
            int count=rng.poisson(crowded(env)?10.5:5.5);
            while(count-->0&&(int)worlds.size()<n)worlds.push_back(make_world(rng,tick,layout[worlds.size()]));
        }
        for(int arm:{0,1,2,5}){
            auto res=simulate(worlds,table,arm,env,phase,unlimited);
            int sums[3][2][2][9]={};
            for(size_t i=0;i<worlds.size();i++){
                auto& w=worlds[i];auto& o=res.out[i];int* s=sums[w.layout][w.tier][w.busy];
                int values[]={1,w.bits[0]*w.bits[1],o.u,o.w,o.b,o.a,o.wait,o.late,o.expired};
                for(int j=0;j<9;j++)s[j]+=values[j];
            }
            for(int l=0;l<3;l++)for(int tier=0;tier<2;tier++)for(int busy=0;busy<2;busy++){
                std::cout<<scenarios[env]<<','<<rep<<','<<(unlimited?"unlimited":"shared8")<<','<<arms[arm]<<','<<l<<','<<tier<<','<<busy;
                for(int x:sums[l][tier][busy])std::cout<<','<<x;
                std::cout<<'\n';
            }
        }
    }
}
