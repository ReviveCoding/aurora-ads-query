#define G4_TEST
#include "routed_natural.cpp"

const vector<std::string> settings = {
    "normal_uniform", "congested_selective", "normal_selective", "congested_uniform",
    "common_outage", "alternating_load_uniform", "alternating_load_selective"
};

class LoadGate {
    array<int, 16> arrivals{};
    int minutes = 0;
    int sum = 0;
public:
    int policy() const { return minutes >= 16 && sum >= 128 ? 2 : 3; }
    void close_minute(int count) {
        int index = minutes % 16;
        sum += count - arrivals[index];
        arrivals[index] = count;
        ++minutes;
    }
};

void check_gate() {
    LoadGate gate;
    for (int i = 0; i < 16; ++i) {
        assert(gate.policy() == 3);
        gate.close_minute(8);
    }
    assert(gate.policy() == 2);
    gate.close_minute(7);
    assert(gate.policy() == 3);
    gate.close_minute(9);
    assert(gate.policy() == 2);
    for (int i = 0; i < 16; ++i) gate.close_minute(0);
    assert(gate.policy() == 3);
}

struct Stream {
    vector<World> worlds;
    vector<int> branches;
    vector<int> high_load;
    int incident_phase;
};

Stream make_stream(uint64_t seed, int scenario, int n) {
    Random rng(seed);
    Random load_rng(seed + 240000000);
    const int load_phase = int(240 * load_rng.uniform());
    Stream stream;
    stream.incident_phase = int(840 * rng.uniform());
    stream.worlds.reserve(n);
    stream.branches.reserve(n);
    stream.high_load.reserve(n);
    vector<int> layouts(n);
    for (int i = 0; i < n; ++i) layouts[i] = i % 3;
    std::shuffle(layouts.begin(), layouts.end(), rng.engine);
    LoadGate gate;
    for (int minute = 0; int(stream.worlds.size()) < n; ++minute) {
        const int branch = gate.policy();
        const bool high = scenario < 5 ? crowded(scenario) : ((minute + load_phase) / 120) % 2 != 0;
        int arrivals = rng.poisson(high ? 10.5 : 5.5);
        int emitted = std::min(arrivals, n - int(stream.worlds.size()));
        for (int i = 0; i < emitted; ++i) {
            int layout = layouts.at(stream.worlds.size());
            stream.worlds.push_back(make_world(rng, minute, layout));
            stream.branches.push_back(branch);
            stream.high_load.push_back(high);
        }
        gate.close_minute(emitted);
    }
    return stream;
}

struct Counts {
    long long n=0, feasible=0, useful=0, wrong=0, budget=0, approval=0;
    long long expiry=0, wait=0, late=0, low_n=0, low_u=0, low_w=0;
    long long planned_low=0, planned_high=0;
};

Counts collect(const Stream& stream, const RunResult& run) {
    Counts c;
    for (size_t id = 0; id < stream.worlds.size(); ++id) {
        const auto& world = stream.worlds[id];
        const auto& o = run.out[id];
        ++c.n;
        c.feasible += world.bits[0] * world.bits[1];
        c.useful += o.u; c.wrong += o.w; c.budget += o.b; c.approval += o.a;
        c.expiry += o.expired; c.wait += o.wait; c.late += o.late;
        bool planned = stream.branches[id] == 2;
        if (stream.high_load[id]) c.planned_high += planned;
        else {
            ++c.low_n; c.low_u += o.u; c.low_w += o.w;
            c.planned_low += planned;
        }
    }
    return c;
}

void check_constant_assignment(const Stream& stream, const Table& table, int native_env, int arm,
                               const RunResult& reference) {
    vector<int> assignments(stream.worlds.size(), arm);
    auto routed = simulate(stream.worlds, table, 0, native_env, stream.incident_phase, false, &assignments);
    for (size_t id = 0; id < stream.worlds.size(); ++id) {
        auto& a = reference.out[id];
        auto& b = routed.out[id];
        assert(a.u==b.u && a.w==b.w && a.a==b.a && a.b==b.b && a.expired==b.expired
               && a.wait==b.wait && a.late==b.late);
    }
}

int main(int argc, char** argv) {
    if (argc != 6) return 2;
    const auto table = read_table(argv[1]);
    int scenario = std::stoi(argv[2]);
    int pools = std::stoi(argv[3]);
    int n = std::stoi(argv[4]);
    uint64_t base = std::stoull(argv[5]);
    if (scenario < 0 || scenario >= int(settings.size()) || pools <= 0 || n <= 0 || n % 3 != 0) return 2;
    const int native_env = scenario < 5 ? scenario : (scenario == 5 ? 0 : 2);
    check_gate();
    std::cout << "scenario,pool,seed,arm,n,feasible,U,W,B,A,fees_cents,loss_cents,expired,wait_sum,"
                 "late_calls,low_n,low_U,low_W,router_learned_in_low,router_learned_in_high\n";
    for (int rep = 0; rep < pools; ++rep) {
        uint64_t seed = base + 10000 * scenario + rep;
        const auto stream = make_stream(seed, scenario, n);
        for (int arm : {0, 1, 2, 3, 5, 6}) {
            auto result = simulate(stream.worlds, table, arm == 6 ? 0 : arm, native_env, stream.incident_phase,
                                   false, arm == 6 ? &stream.branches : nullptr);
            if (rep == 0 && (arm == 2 || arm == 3)) check_constant_assignment(stream, table, native_env, arm, result);
            const auto c = collect(stream, result);
            long long fee = 32*c.budget + 48*c.approval;
            long long loss = 1800*c.wrong + 600*(c.feasible-c.useful) + fee;
            std::cout << settings[scenario] << ',' << rep << ',' << seed << ','
                      << (arm == 6 ? "load_router" : arms[arm]);
            for (auto v : {c.n,c.feasible,c.useful,c.wrong,c.budget,c.approval,fee,loss,c.expiry,c.wait,c.late,
                           c.low_n,c.low_u,c.low_w,c.planned_low,c.planned_high}) std::cout << ',' << v;
            std::cout << '\n';
        }
    }
}
