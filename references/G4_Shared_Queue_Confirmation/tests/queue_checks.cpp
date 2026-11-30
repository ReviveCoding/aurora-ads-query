#define G4_TEST
#include "../src/natural.cpp"

int main(){
    Service s{true,2,0.2};
    ServicePool q(false,false,0);
    for(int j=0;j<8;j++){auto b=q.book(0,s);assert(b.finish==2&&b.wait==0);}
    auto ninth=q.book(0,s);assert(ninth.wait==2&&ninth.finish==4);
    // An unneeded response still has to finish on its worker.
    auto tenth=q.book(1,s);assert(tenth.wait==1&&tenth.finish==4);
    ServicePool bad(false,true,0);
    auto o=bad.book(0,Service{true,1,.9});assert(!o.success&&o.finish==3);
    ServicePool unlimited(true,false,0);
    for(int j=0;j<40;j++)assert(unlimited.book(0,s).wait==0);
    AuditHistory a;auto first=a.on_opportunity();assert(first.first==0&&first.second==.5);
    for(int j=0;j<10;j++)a.on_receipt(j,1);
    for(int j=1;j<16;j++){auto x=a.on_opportunity();assert(x.second==.5&&a.published==0);}
    for(int j=16;j<25;j++)assert(a.on_opportunity().second==.5);
    assert(a.on_opportunity().second==.75&&a.published==10);
    AuditHistory late;
    for(int j=0;j<80;j++)assert(late.on_opportunity().second==.5);
    for(int j=0;j<10;j++)late.on_receipt(j,0);
    assert(late.on_opportunity().second==1./6);
    std::cout<<"FIFO, late booking, incident loss and latency, no-contention, audit clock, signed receipt-only cold/low/high checks passed\n";
}
