#include "common.hpp"
#include <filesystem>
#include <string>
#include <tuple>

// The adapter adds only a decision observer and the released per-request arm assignment.
using Decision = array<int, 16>;
using Paths = vector<vector<Decision>>;
Paths reference_paths;
#include "load_router.cpp"
#include "scheduler.hpp"

void require(bool ok, const std::string& why) {
    if (!ok) throw std::runtime_error(why);
}

struct Replay {
    RunResult run;
    Paths paths;
    Fifo fifo;
};

Replay replay(const Stream& stream, const Table& table, int env, bool cancel_enabled) {
    const auto& worlds = stream.worlds;
    const int n = static_cast<int>(worlds.size()), phase = stream.incident_phase;
    Replay replayed{{vector<Outcome>(n), {}}, Paths(n), Fifo(env == 4, phase)};
    auto& r = replayed.run;
    auto& fifo = replayed.fifo;
    vector<State> states(n);
    vector<array<int, 2>> jobs(n, {-1, -1});
    vector<bool> terminal(n, false);
    AuditHistory history;
    const int end = worlds.back().arrival + horizon;
    int first = 0, arrived = 0;
    for (int clock = 0; clock <= end; ++clock) {
        fifo.dispatch(clock);
        while (arrived < n && worlds[arrived].arrival == clock) ++arrived;
        while (first < arrived && terminal[first]) ++first;
        for (int id = first; id < arrived; ++id) {
            if (terminal[id]) continue;
            const auto& w = worlds[id];
            auto& s = states[id];
            auto& o = r.out[id];
            const int age = clock - w.arrival, arm = stream.branches[id];
            const bool open = age < w.expiry;
            if (age == 0) {
                s.pending = w.subscribed;
                s.budget = w.layout == 0 ? w.bits[0] : -1;
                s.approval = w.layout != 2 ? w.bits[1] : -1;
            }
            if (s.waiting == Budget || s.waiting == Approval) {
                const auto& job = fifo.jobs.at(jobs[id][s.waiting - Budget]);
                const bool delivery = clock == job.finish;
                const bool early_push = s.early && s.pending && w.push == age && open;
                if (!delivery && !early_push && age != horizon) continue;
                if (delivery && job.success) {
                    if (s.waiting == Budget) s.budget = w.bits[0];
                    else s.approval = w.bits[1];
                    if (open && job.audit) {
                        ++r.m.received;
                        if (env != 6 || w.bits[0] || w.archive < .25)
                            history.on_receipt(s.audit_id, 1 - w.bits[0]);
                    }
                }
            }
            if (s.pending && w.push <= age) {
                s.pending = false;
                s.budget = w.bits[0];
            }
            // Exact policy from the pinned native simulate(), including sentinel assignment.
#include "choose.inc"
            replayed.paths[id].push_back(decision);
            const bool done = move == Run || move == Defer;
            if (cancel_enabled) {
                for (int kind : {0, 1}) {
                    const bool resolved = (kind == 0 ? s.budget : s.approval) >= 0;
                    if (done || resolved)
                        fifo.cancel(jobs[id][kind], clock,
                                    done ? CancelReason::terminal : CancelReason::resolved);
                }
            }
            if (done) {
                const bool feasible = w.bits[0] && w.bits[1];
                o.u = move == Run && feasible;
                o.w = move == Run && !feasible;
                o.expired = !open && feasible;
                terminal[id] = true;
            } else {
                s.last = age;
                s.waiting = move;
                s.strict = strict_next;
                s.early = early_next;
                s.audit_id = audit_next;
                if (move == Budget || move == Approval) {
                    const int kind = move - Budget;
                    require(age <= 2 && !(s.tried & (1 << kind)), "inadmissible lookup");
                    s.tried |= 1 << kind;
                    jobs[id][kind] = fifo.submit(id, kind, clock, w.services[age][kind], audit_next >= 0);
                    if (kind == 0) ++o.b;
                    else ++o.a;
                }
            }
        }
    }
    require(std::all_of(terminal.begin(), terminal.end(), [](bool t){ return t; }), "missing terminal");
    fifo.drain(end);
    for (const auto& j : fifo.jobs) {
        auto& o = r.out[j.request];
        if (j.canceled >= 0) {
            require(j.start < 0 && j.finish < 0 && !j.audit && j.canceled > j.issued, "invalid cancel");
            o.wait += j.canceled - j.issued;
        } else {
            require(j.start >= j.issued && j.finish > j.start, "unfinished service");
            o.wait += j.start - j.issued;
            const auto& w = worlds[j.request];
            o.late += j.finish > w.arrival + horizon || j.finish >= w.arrival + w.expiry;
        }
    }
    r.m.hist = history.published;
    r.m.hist_neg = history.negatives;
    return replayed;
}

Stream fixture() {
    auto request = [](int arrival, int duration) {
        World w{};
        w.arrival = arrival;
        w.layout = w.busy = 1;
        w.bits = {1, 1};
        w.expiry = w.push = horizon + 1;
        for (auto& pair : w.services)
            for (auto& service : pair) service = {true, duration, .1};
        return w;
    };
    Stream s{};
    s.worlds.assign(16, request(0, 2));
    auto target = request(0, 1);
    target.subscribed = true;
    target.push = 3;
    s.worlds.push_back(target);
    auto neighbor = request(3, 1);
    neighbor.expiry = 3;
    s.worlds.insert(s.worlds.end(), 8, neighbor);
    s.branches.assign(25, 1);
    return s;
}

void scheduler_checks() {
    Fifo fifo(true, 119);
    Service slow{true, 2, .9}, fast{true, 1, .9};
    for (int i = 0; i < 8; ++i) fifo.submit(i, 0, 0, slow, false);
    int remove = fifo.submit(8, 0, 0, fast, false);
    int audit = fifo.submit(9, 0, 0, fast, true);
    int survivor = fifo.submit(10, 1, 0, fast, false);
    fifo.dispatch(1);
    require(fifo.cancel(remove, 1, CancelReason::resolved), "waiting cancel");
    require(!fifo.cancel(remove, 1, CancelReason::terminal), "duplicate cancel");
    require(!fifo.cancel(audit, 1, CancelReason::terminal), "waiting sentinel canceled");
    fifo.dispatch(2);
    require(!fifo.cancel(survivor, 2, CancelReason::terminal), "start tie");
    require(!fifo.cancel(survivor, 3, CancelReason::resolved), "running cancel");
    for (int id : {audit, survivor})
        require(fifo.jobs[id].start == 2 && fifo.jobs[id].finish == 5 && !fifo.jobs[id].success,
                "incident must use actual service start");

    // Removing the first batch moves a survivor across the incident boundary.
    for (bool enabled : {false, true}) {
        Fifo boundary(true, 117);
        for (int i = 0; i < 8; ++i) boundary.submit(i, 0, 0, slow, false);
        for (int i = 0; i < 8; ++i) boundary.submit(8+i, 0, 0, slow, false);
        int last = boundary.submit(16, 0, 0, fast, false);
        boundary.dispatch(1);
        if (enabled) boundary.cancel(8, 1, CancelReason::terminal);
        boundary.drain(1);
        require(boundary.jobs[last].start == (enabled ? 2 : 4) &&
                boundary.jobs[last].finish == (enabled ? 3 : 7) &&
                boundary.jobs[last].success == enabled, "recompute incident after shift");
    }
}

auto outcome_key(const Outcome& o) {
    return std::make_tuple(o.u, o.w, o.b, o.a, o.expired, o.wait, o.late);
}

void write_choices(std::ostream& out, const Decision& d) {
    const int chosen = d[2], tried = d[6], quota = d[11], age = d[15];
    const bool open = d[7];
    std::string names, probabilities;
    const char* labels[] = {"execute", "defer", "wait", "budget", "approval"};
    int sum = 0, chosen_mass = 0;
    for (int action : {Run, Defer, Budget, Approval, Wait}) {
        if (!open && action != Defer) continue;
        if (action == Wait && age == horizon) continue;
        if ((action == Budget || action == Approval) &&
            (age > horizon-2 || (tried & (1 << (action-Budget))))) continue;
        int mass = action == chosen ? 12 : 0;
        if (quota >= 0) mass = action == Budget ? quota : (action == Run ? 12-quota : 0);
        if (!names.empty()) { names += '|'; probabilities += '|'; }
        names += labels[action];
        probabilities += std::to_string(mass);
        if (action == chosen) chosen_mass = mass;
        sum += mass;
    }
    require(sum == 12 && chosen_mass > 0, "inconsistent conditional action distribution");
    out << ',' << names << ',' << probabilities << ',' << chosen_mass;
}

RunResult native(const Stream& s, const Table& table, int env, int arm, bool routed) {
    reference_paths.assign(s.worlds.size(), {});
    return simulate(s.worlds, table, arm, env, s.incident_phase, false,
                    routed ? &s.branches : nullptr);
}

int main(int argc, char** argv) {
    if (argc != 7) return 2;
    try {
        auto table = read_table(argv[1]);
        const bool fixed = std::string(argv[2]) == "fixture";
        const int env = std::stoi(argv[3]), n = std::stoi(argv[4]);
        const auto seed = std::stoull(argv[5]);
        const std::filesystem::path out(argv[6]);
        scheduler_checks();
        const auto s = fixed ? fixture() : make_stream(seed, env, n);
        const auto rule = native(s, table, env, 0, false);
        const auto learned = native(s, table, env, 2, false);
        const auto frozen = native(s, table, env, 0, true);
        const auto off = replay(s, table, env, false);
        require(reference_paths == off.paths, "decision path differs from frozen");
        for (size_t i = 0; i < s.worlds.size(); ++i)
            require(outcome_key(frozen.out[i]) == outcome_key(off.run.out[i]),
                    "frozen outcome mismatch at request " + std::to_string(i));
        require(frozen.m.audits == off.run.m.audits && frozen.m.received == off.run.m.received &&
                frozen.m.hist == off.run.m.hist && frozen.m.hist_neg == off.run.m.hist_neg,
                "frozen audit mismatch");
        const auto on = replay(s, table, env, true);
        if (fixed) {
            for (const auto* result : {&off, &on})
                require(result->run.out[16].b == 1 && result->run.out[16].u == 1 &&
                        result->paths[16].back()[0] == 3, "target issue/terminal");
            require(off.run.out[24].wait == 2 && off.run.out[24].expired &&
                    on.run.out[24].wait == 1 && on.run.out[24].u, "neighbor counterfactual");
            require(std::any_of(on.fifo.jobs.begin(), on.fifo.jobs.end(), [](const Job& j){
                return j.request == 16 && j.issued == 2 && j.canceled == 3;
            }), "target cancellation at t=3");
        }
        std::ofstream requests(out/"requests.csv"), jobs(out/"jobs.csv"), decisions(out/"decisions.csv"),
                      audits(out/"audits.csv");
        for (auto* file : {&requests, &jobs, &decisions, &audits}) file->exceptions(std::ios::badbit | std::ios::failbit);
        requests << "arm,id,arrival,feasible,U,W,B,A,expired_feasible,wait,late,terminal,action,closed,rule_U,rule_W,learned_U\n";
        jobs << "arm,job_id,id,kind,issued,start,finish,canceled,reason,audit,fee_cents,service_success\n";
        decisions << "arm,id,step,t,policy,action,budget,approval,pending,tried,open,strict,denial,warning,quota_twelfths,audit_assigned,published,early,age,candidates,probabilities_twelfths,p_chosen_twelfths\n";
        audits << "arm,assigned,signed,published,published_short\n";
        for (const auto* result : {&off, &on}) {
            const auto arm = result == &off ? "off" : "on";
            const auto& m = result->run.m;
            audits << arm << ',' << m.audits << ',' << m.received << ',' << m.hist << ',' << m.hist_neg << '\n';
            for (size_t i = 0; i < s.worlds.size(); ++i) {
                const auto& w = s.worlds[i];
                const auto& o = result->run.out[i];
                const auto& path = result->paths[i];
                requests << arm << ',' << i << ',' << w.arrival << ',' << (w.bits[0] && w.bits[1])
                         << ',' << o.u << ',' << o.w << ',' << o.b << ',' << o.a << ',' << o.expired
                         << ',' << o.wait << ',' << o.late << ',' << path.back()[0] << ',' << path.back()[2]
                         << ',' << !path.back()[7]
                         << ',' << rule.out[i].u << ',' << rule.out[i].w << ',' << learned.out[i].u << '\n';
                for (size_t step = 0; step < path.size(); ++step) {
                    decisions << arm << ',' << i << ',' << step;
                    for (int x : path[step]) decisions << ',' << x;
                    write_choices(decisions, path[step]);
                    decisions << '\n';
                }
            }
            for (size_t i = 0; i < result->fifo.jobs.size(); ++i) {
                const auto& j = result->fifo.jobs[i];
                const char* reason = j.reason == CancelReason::terminal ? "terminal" :
                                     j.reason == CancelReason::resolved ? "resolved" : "";
                jobs << arm << ',' << i << ',' << j.request << ',' << j.kind << ',' << j.issued << ','
                     << j.start << ',' << j.finish << ',' << j.canceled << ',' << reason << ',' << j.audit
                     << ',' << (j.kind == 0 ? 32 : 48) << ',' << (j.start >= 0 ? int(j.success) : -1) << '\n';
            }
        }
        for (auto* file : {&requests, &jobs, &decisions, &audits}) file->close();
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
