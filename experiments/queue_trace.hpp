// Observer for a temporary copy of the frozen G4 simulators.
#pragma once
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace observer {
using Options = std::vector<std::pair<std::string, double>>;
inline int scenario, pool;
inline uint64_t seed;

inline void begin_pool(int setting, int replica, uint64_t world_seed) {
    scenario = setting;
    pool = replica;
    seed = world_seed;
}

inline void write(const char* engine, const std::string& arm, int request, int step,
                  int clock, const std::string& state, const Options& options,
                  const std::string& chosen, bool sentinel = false, const std::string& law = "null") {
    static std::ofstream log(std::getenv("G4_TRACE_PATH"));
    if (!log) throw std::runtime_error("Cannot write decision trace");
    log << std::setprecision(17) << "{\"engine\":\"" << engine << "\",\"scenario\":" << scenario
        << ",\"pool\":" << pool << ",\"seed\":" << seed << ",\"policy_version\":\"shared-v1/" << arm
        << "\",\"request\":" << request << ",\"step\":" << step << ",\"state_version\":" << step
        << ",\"decided_at\":" << clock << ",\"state\":" << state
        << ",\"candidate_generator\":\"" << engine << "-v1\",\"candidates\":[";
    for (size_t i = 0; i < options.size(); ++i) {
        if (i) log << ',';
        log << '"' << options[i].first << '"';
    }
    log << "],\"probabilities\":[";
    double propensity = 0;
    for (size_t i = 0; i < options.size(); ++i) {
        if (i) log << ',';
        log << options[i].second;
        if (options[i].first == chosen) propensity = options[i].second;
    }
    log << "],\"chosen\":\"" << chosen << "\",\"p_chosen\":" << propensity
        << ",\"sentinel_assigned\":" << (sentinel ? "true" : "false") << ",\"law_inputs\":" << law << "}\n";
}

// Only public fields are passed across the observer boundary.
inline void natural(const std::string& arm, int id, int step, int clock, int age,
                    int layout, int tier, int busy, bool open, int budget, int approval,
                    bool pending, int tried, bool strict, bool denial, int signal,
                    const std::array<const char*,2>& paid, int move, double q, int published,
                    bool sentinel, int history_n, int history_short) {
    const char* names[] = {"execute", "defer", "wait", "budget", "approval"};
    const char* signals[] = {"not_checked", "no_warning", "clear", "alert"};
    std::ostringstream state;
    state << "{\"age\":" << age << ",\"layout\":" << layout << ",\"tier\":" << tier
          << ",\"busy\":" << busy << ",\"open\":" << open << ",\"budget\":" << budget
          << ",\"approval\":" << approval << ",\"pending_push\":" << pending
          << ",\"tried\":" << tried << ",\"strict\":" << strict << ",\"denial_visible\":" << denial
          << ",\"budget_paid\":\"" << paid[0] << "\",\"approval_paid\":\"" << paid[1] << '"'
          << ",\"warning\":\"" << signals[signal+2] << "\",\"published\":" << published
          << ",\"unack_quota\":";
    if (q >= 0) state << std::setprecision(17) << q;
    else state << "null";
    state << '}';
    Options options;
    auto add = [&](int action) {
        double probability = action == move ? 1. : 0.;
        if (q >= 0) probability = action == Budget ? q : (action == Run ? 1.-q : 0.);
        options.emplace_back(names[action], probability);
    };
    if (open) add(Run);
    add(Defer);
    if (open && age <= horizon-2 && !(tried & 1)) add(Budget);
    if (open && age <= horizon-2 && !(tried & 2)) add(Approval);
    if (open && age < horizon) add(Wait);
    const auto law = "[" + std::to_string(history_n) + "," + std::to_string(history_short) + "]";
    write("natural", arm, id, step, clock, state.str(), options, names[move], sentinel, law);
}

inline void matched(const std::string& arm, int slot, int published,
                    const std::array<double,4>& experts, double left, int chosen,
                    int lag, const std::array<double,4>& score, const std::array<double,4>& squared) {
    std::ostringstream state;
    state << std::setprecision(17) << "{\"published\":" << published << ",\"expert_left\":["
          << experts[0] << ',' << experts[1] << ',' << experts[2] << ',' << experts[3] << "]}";
    std::ostringstream law;
    law << std::setprecision(17) << '[' << lag;
    for (double x : score) law << ',' << x;
    for (double x : squared) law << ',' << x;
    law << ']';
    write("matched", arm, slot, 0, slot, state.str(), {{"left", left}, {"right", 1.-left}},
          chosen ? "right" : "left", false, law.str());
}
}
