import json
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import numpy as np


def load_veth4(path):
    samples = []
    with open(path) as f:
        for line in f:
            s = json.loads(line)
            if s["iface"] == "veth4" and s["backlog_pkts"] is not None:
                samples.append(s)
    t0 = samples[0]["t"]
    times = [s["t"] - t0 for s in samples]
    queues = [s["backlog_pkts"] for s in samples]
    # Trim to first 30s of active traffic
    pairs = [(t, q) for t, q in zip(times, queues) if t <= 31]
    times, queues = zip(*pairs)
    return list(times), list(queues)


cubic_t, cubic_q = load_veth4("qtrace_cubic_iperf3.jsonl")
bbr_t, bbr_q = load_veth4("qtrace_bbr.jsonl")

fig, axes = plt.subplots(2, 1, figsize=(10, 7), sharex=False)

# CUBIC plot
axes[0].plot(cubic_t, cubic_q, color="steelblue", linewidth=0.6, alpha=0.85)
axes[0].axhline(200, color="red", linestyle="--", linewidth=0.8, label="Queue limit (200 pkts)")
axes[0].set_ylabel("Queue Size (packets)")
axes[0].set_title(
    f"CUBIC — 30 Mbps, 50 ms RTT, pfifo, 200-pkt buffer\n"
    f"max={max(cubic_q)} pkts, avg={np.mean(cubic_q):.1f} pkts"
)
axes[0].set_ylim(0, 215)
axes[0].legend(fontsize=8)
axes[0].grid(True, alpha=0.3)

# BBR plot
axes[1].plot(bbr_t, bbr_q, color="darkorange", linewidth=0.6, alpha=0.85)
axes[1].axhline(200, color="red", linestyle="--", linewidth=0.8, label="Queue limit (200 pkts)")
axes[1].set_xlabel("Time (s)")
axes[1].set_ylabel("Queue Size (packets)")
axes[1].set_title(
    f"BBR — 30 Mbps, 50 ms RTT, pfifo, 200-pkt buffer\n"
    f"max={max(bbr_q)} pkts, avg={np.mean(bbr_q):.1f} pkts"
)
axes[1].set_ylim(0, 215)
axes[1].legend(fontsize=8)
axes[1].grid(True, alpha=0.3)

fig.suptitle("Queue Dynamics: CUBIC vs BBR\n(iperf3 upload, veth4 bottleneck)", fontsize=13, fontweight="bold")
plt.tight_layout()
plt.savefig("queue_comparison.png", dpi=200, bbox_inches="tight")
print("Saved queue_comparison.png")

# Summary stats
print("\nSummary:")
print(f"CUBIC: max={max(cubic_q)}, avg={np.mean(cubic_q):.1f}, "
      f"fills_buffer={sum(1 for q in cubic_q if q >= 198)/len(cubic_q)*100:.1f}%")
print(f"BBR:   max={max(bbr_q)}, avg={np.mean(bbr_q):.1f}, "
      f"fills_buffer={sum(1 for q in bbr_q if q >= 198)/len(bbr_q)*100:.1f}%")
