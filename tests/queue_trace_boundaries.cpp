// Fixed worlds for receipt timing, propensities, and a shared FIFO externality.
#define G4_TEST
#include "natural.cpp"

World request(int arrival, int duration) {
    World w{};
    w.arrival = arrival;
    w.layout = 1;
    w.busy = 1;
    w.bits = {1,1};
    w.expiry = horizon + 1;
    w.push = horizon + 1;
    for (auto& row : w.services)
        for (auto& job : row) job = {true, duration, .1};
    return w;
}

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    const Table table = read_table(argv[1]);
    vector<World> worlds(16, request(0, 2));
    World target = request(0, 1);
    target.subscribed = true;
    target.push = 3;
    worlds.push_back(target);
    World neighbor = request(3, 1);
    neighbor.expiry = 3;
    worlds.insert(worlds.end(), 8, neighbor);
    observer::begin_pool(0, 0, 0);
    auto retained = simulate(worlds, table, 1, 0, 0, false);
    assert(retained.out[16].b == 1 && retained.out[16].u == 1 && retained.out[16].late == 1);
    assert(retained.out[24].wait == 2 && retained.out[24].expired == 1);
    // A matched control with no target submission. The frozen queue has no cancel operation.
    worlds[16].layout = 0;
    observer::begin_pool(0, 1, 0);
    auto no_submission = simulate(worlds, table, 1, 0, 0, false);
    assert(no_submission.out[16].b == 0 && no_submission.out[16].u == 1);
    assert(no_submission.out[24].wait == 1 && no_submission.out[24].u == 1);

    World alarm = request(0, 1);
    alarm.tier = 1;
    alarm.cover = .99;  // Silence at decision even when the future paid response changes.
    alarm.lottery = .3;
    for (int change = 0; change < 2; ++change) {
        alarm.bits[0] = change;
        alarm.services[0][0].duration = 2-change;
        observer::begin_pool(0, 2+change, 0);
        simulate({alarm}, table, 5, 0, 0, false);
    }
    alarm.cover = 0; alarm.label = .99;
    observer::begin_pool(0, 4, 0);
    simulate({alarm}, table, 5, 0, 0, false);
    observer::begin_pool(0, 5, 0);
    alarm.label = 0;
    simulate({alarm}, table, 5, 0, 0, false);
    alarm.cover = .99;
    for (int arm : {3, 4}) {
        observer::begin_pool(0, arm+3, 0);
        simulate({alarm}, table, arm, 0, 0, false);
    }
}
