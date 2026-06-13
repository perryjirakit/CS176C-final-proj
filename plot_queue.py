import json
import matplotlib.pyplot as plt

samples = []
with open("qtrace_good.jsonl") as f:
    for line in f:
        s = json.loads(line)
        if s["iface"] == "veth4" and s["backlog_pkts"] is not None:
            samples.append(s)

times = [s["t"] for s in samples]
queues = [s["backlog_pkts"] for s in samples]

t0 = times[0]
times = [t - t0 for t in times]

plt.figure(figsize=(8, 4))
plt.plot(times, queues)
plt.xlabel("Time (s)")
plt.ylabel("Queue Size (packets)")
plt.title("Queue Size vs Time — CUBIC, 30 Mbps, 50 ms RTT")
plt.grid(True)
plt.savefig("queue_plot.png", dpi=200, bbox_inches="tight")
