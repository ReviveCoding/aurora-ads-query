#define G4_TEST
#include "../src/natural.cpp"

int main(int argc,char** argv){
    if(argc!=2)return 2;
    auto table=read_table(argv[1]);int n;std::cin>>n;
    vector<World> worlds(n);
    for(auto& w:worlds){
        std::cin>>w.arrival>>w.layout>>w.tier>>w.busy>>w.subscribed>>w.expiry>>w.push>>w.bits[0]>>w.bits[1];
        for(auto& pair:w.services)for(auto& srv:pair){std::cin>>srv.success>>srv.duration;srv.survive_incident=0.;}
        std::cin>>w.cover>>w.label>>w.lottery>>w.archive;
    }
    for(int arm=0;arm<6;arm++){
        auto r=simulate(worlds,table,arm,2,0,true);
        for(int i=0;i<n;i++){
            auto o=r.out[i];std::cout<<arm<<' '<<i<<' '<<o.u<<' '<<o.w<<' '<<32*o.b+48*o.a<<' '<<o.expired<<'\n';
        }
    }
}
