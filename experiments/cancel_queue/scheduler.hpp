#pragma once

// common.hpp is included by the frozen simulator before this file.
enum class CancelReason { none, terminal, resolved };

struct Job {
    int request, kind, issued;
    Service service;
    bool audit;
    int start = -1, finish = -1, canceled = -1;
    bool success = false;
    CancelReason reason = CancelReason::none;
};

class Fifo {
    array<int, 8> free_at{};
    std::deque<int> waiting;
    bool outage;
    int phase;

    void start(Job& job, int now, int& worker) {
        const bool disrupted = incident_at(now, outage, phase);
        job.start = now;
        job.finish = now + job.service.duration + 2 * disrupted;
        job.success = job.service.success && (!disrupted || job.service.survive_incident < .5);
        worker = job.finish;
    }

public:
    vector<Job> jobs;
    Fifo(bool outages, int offset) : outage(outages), phase(offset) {}

    // Called at each integer minute, before public decisions, then at each submission.
    void dispatch(int now) {
        while (!waiting.empty()) {
            auto& job = jobs[waiting.front()];
            if (job.canceled < 0) {
                auto worker = std::min_element(free_at.begin(), free_at.end());
                if (*worker > now) break;
                start(job, now, *worker);
            }
            waiting.pop_front();
        }
    }

    int submit(int request, int kind, int now, const Service& service, bool audit) {
        const int id = static_cast<int>(jobs.size());
        jobs.push_back({request, kind, now, service, audit});
        waiting.push_back(id);
        dispatch(now);
        return id;
    }

    bool cancel(int id, int now, CancelReason reason) {
        if (id < 0) return false;
        auto& job = jobs.at(id);
        if (job.audit || job.start >= 0 || job.canceled >= 0) return false;
        job.canceled = now;
        job.reason = reason;
        return true;
    }

    void drain(int now) {
        while (!waiting.empty()) dispatch(++now);
        // Running, nonpreemptible work has a known finish and no further client events.
    }
};
