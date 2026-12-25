
def schedule_processes(processes, algorithm="FCFS", quantum=2):
    """
    Simulates FCFS, SJF, Priority and Round Robin scheduling.
    Lower priority number means higher priority.
    """

    if not processes:
        return []

    for p in processes:
        if p["arrival_time"] < 0 or p["burst_time"] <= 0:
            raise ValueError("Arrival time must be >= 0 and burst time > 0")

    algorithm = algorithm.upper()
    if algorithm not in ("FCFS", "SJF", "PRIORITY", "RR"):
        raise ValueError("Choose FCFS, SJF, PRIORITY or RR")

    if algorithm == "RR" and quantum <= 0:
        raise ValueError("Quantum must be greater than zero")

    jobs = []
    for index, p in enumerate(processes):
        jobs.append({
            **p,
            "_order": index,
            "remaining": p["burst_time"]
        })

    results = {}
    current_time = 0

    def record(p, start, finish):
        if p["process_id"] not in results:
            results[p["process_id"]] = {
                "process_id": p["process_id"],
                "arrival_time": p["arrival_time"],
                "burst_time": p["burst_time"],
                "start_time": start,
                "completion_time": finish,
                "waiting_time": 0,
                "turnaround_time": 0
            }
        else:
            results[p["process_id"]]["completion_time"] = finish

    if algorithm == "RR":
        from collections import deque

        jobs.sort(key=lambda p: (p["arrival_time"], p["_order"]))
        ready = deque()
        i = 0
        current_time = jobs[0]["arrival_time"]

        while i < len(jobs) or ready:
            if not ready and i < len(jobs):
                current_time = max(current_time, jobs[i]["arrival_time"])

            while i < len(jobs) and jobs[i]["arrival_time"] <= current_time:
                ready.append(jobs[i])
                i += 1

            if not ready:
                continue

            p = ready.popleft()
            start = current_time
            run_time = min(quantum, p["remaining"])
            current_time += run_time
            p["remaining"] -= run_time

            if p["process_id"] not in results:
                results[p["process_id"]] = {
                    "process_id": p["process_id"],
                    "arrival_time": p["arrival_time"],
                    "burst_time": p["burst_time"],
                    "start_time": start,
                    "completion_time": 0,
                    "waiting_time": 0,
                    "turnaround_time": 0
                }

            while i < len(jobs) and jobs[i]["arrival_time"] <= current_time:
                ready.append(jobs[i])
                i += 1

            if p["remaining"] > 0:
                ready.append(p)
            else:
                results[p["process_id"]]["completion_time"] = current_time

    else:
        pending = jobs[:]

        while pending:
            available = [
                p for p in pending
                if p["arrival_time"] <= current_time
            ]

            if not available:
                current_time = min(p["arrival_time"] for p in pending)
                available = [
                    p for p in pending
                    if p["arrival_time"] <= current_time
                ]

            if algorithm == "SJF":
                p = min(
                    available,
                    key=lambda x: (x["burst_time"], x["arrival_time"], x["_order"])
                )
            elif algorithm == "PRIORITY":
                p = min(
                    available,
                    key=lambda x: (
                        x.get("priority", 3),
                        x["arrival_time"],
                        x["_order"]
                    )
                )
            else:
                p = min(
                    available,
                    key=lambda x: (x["arrival_time"], x["_order"])
                )

            start = current_time
            current_time += p["burst_time"]
            record(p, start, current_time)
            pending.remove(p)

    output = []

    for p in jobs:
        result = results[p["process_id"]]
        result["turnaround_time"] = (
            result["completion_time"] - result["arrival_time"]
        )
        result["waiting_time"] = (
            result["turnaround_time"] - result["burst_time"]
        )
        output.append(result)

    return sorted(output, key=lambda x: x["start_time"])


if __name__ == "__main__":
    sample = [
        {"process_id": "P1", "arrival_time": 0, "burst_time": 5, "priority": 2},
        {"process_id": "P2", "arrival_time": 1, "burst_time": 3, "priority": 1},
        {"process_id": "P3", "arrival_time": 2, "burst_time": 2, "priority": 3}
    ]

    for algorithm in ("FCFS", "SJF", "PRIORITY", "RR"):
        print("\nAlgorithm:", algorithm)
        output = schedule_processes(sample, algorithm, quantum=2)

        for p in output:
            print(p)

        print("Average waiting time:",
              round(sum(p["waiting_time"] for p in output) / len(output), 2))
