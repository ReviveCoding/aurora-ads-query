#include <iomanip>
#include "f08_engine.hpp"

// An explicit execution adapter. Compilation does not generate or inspect any worlds.
int main(int argc, char** argv) {
    if (argc != 7) return 2;
    const uint64_t seed = std::stoull(argv[1]);
    const int scenario = std::stoi(argv[2]), n = std::stoi(argv[3]);
    const auto table = read_table(argv[4]);
    const auto tape = make_stream(seed, scenario, n);
    std::ofstream data(std::string(argv[5])+"/worlds"), ref(std::string(argv[5])+"/oracle");
    data.exceptions(std::ios::badbit | std::ios::failbit);
    ref.exceptions(std::ios::badbit | std::ios::failbit);
    data << std::setprecision(17) << tape.incident_phase << '\n';
    for (const auto& w : tape.worlds) {
        data << w.arrival << ' ' << w.layout << ' ' << w.tier << ' ' << w.busy << ' ' << w.expiry
             << ' ' << w.push << ' ' << w.bits[0] << ' ' << w.bits[1] << ' ' << w.subscribed
             << ' ' << w.cover << ' ' << w.label << ' ' << w.lottery << ' ' << w.archive;
        for (const auto& actions : w.services) for (const auto& j : actions)
            data << ' ' << j.success << ' ' << j.duration << ' ' << j.survive_incident;
        data << '\n';
    }
    if (std::string(argv[6]) == "tape-only") return 0;
    for (int arm : {0,1,2,3,5,6,7,8}) {
        const int env = scenario<5?scenario:scenario==5?0:2;
        RunResult result;
        if (arm < 7) {
            result = native(tape,table,env,arm==6?0:arm,arm==6);
        } else {
            auto f08 = replay(tape,table,env,arm==8);
            result=std::move(f08.run);
            reference_paths=std::move(f08.paths);
        }
        for (int i=0; i<n; ++i) {
            const auto& o=result.out[i];
            ref << arm << ' ' << i << ' ' << o.u << ' ' << o.w << ' ' << o.b << ' ' << o.a
                << ' ' << o.expired << ' ' << o.wait << ' ' << o.late;
            for (const auto& d : reference_paths[i]) ref << ' ' << d[0] << ' ' << d[2];
            ref << '\n';
        }
    }
}

