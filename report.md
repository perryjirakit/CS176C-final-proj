---
title: "CS176C Final Project"
author: "Perry Thampiratwong -- CS176C, Spring 2026"
geometry: margin=1in
fontsize: 11pt
---

## 1. Introduction

This project replicates the core insight of CCAnalyzer [Ware et al., SIGCOMM 2024]: congestion control algorithms (CCAs) leave distinct signatures in the queue occupancy of a bottleneck link, and these signatures are distinct enough that even a human observer -- or a simple classifier -- can identify which CCA a flow is using. Rather than estimating the congestion window (CWND) by injecting losses as prior work (Gordon, Inspector Gadget) does, CCAnalyzer inserts a deliberately slow bottleneck and records the queue occupancy time series. It then applies Dynamic Time Warping (DTW) with a 1-Nearest Neighbor (1NN) classifier to match an unknown trace to the closest labeled training trace across 15 Linux CCAs.

We implement a simplified version of this approach using the **Agentic Thin Waist (ATW)** platform: we configure an emulated bottleneck, drive traffic with iperf3, and collect queue traces via the substrate worker's `/qtrace` API at 5 ms sampling granularity. We focus on two CCAs (CUBIC and BBR) and use visual inspection plus a simple avg-queue threshold as a stand-in for the full DTW/1NN classifier. Our goal is to confirm the paper's core claim: that queue occupancy time-series are sufficient to distinguish CCAs without any active flow manipulation.

**Network settings:** We use 30 Mbps / 50 ms RTT / pfifo / 200-packet buffer. The CCAnalyzer paper recommends 5--10 Mbps and a ~1 BDP queue (which at 30 Mbps / 50 ms RTT would be ~125 packets). Our settings use higher bandwidth than the paper recommends; nevertheless, the 200-packet buffer is near 1.6 BDP and we observe clear, distinguishable queue behavior for both CCAs.

---

## 2. Part 1 -- Controlled Emulation: CUBIC vs BBR

### 2.1 Experimental Setup

The ATW substrate worker manages two network namespaces:

- **ns1** (client, 172.16.1.1): traffic source; congestion control algorithm set via `POST /congestion`
- **ns2** (server, 172.16.2.1): iperf3 server, acts as remote endpoint

Traffic path for upload (ns1 -> ns2): `ns1 veth1 -> host veth2 -> bridge -> host veth4 (shaped) -> ns2 veth3`

The bottleneck queue observed is on **veth4** (upstream_iface, 30 Mbps HTB + pfifo 200 pkts). Both CUBIC and BBR experiments use `iperf3 -c 172.16.2.1 -t 30` from ns1, with the namespace-level CCA set before each run.

### 2.2 CUBIC Results

```
Throughput:      29.0 Mbps (sender) / 28.2 Mbps (receiver)
Retransmissions: 35
Queue max:       200 packets (buffer full)
Queue avg:       104.8 packets
Buffer-full:     2.2% of samples
```

CUBIC exhibits the classic sawtooth pattern: it probes aggressively until the buffer fills (triggering packet drops), then backs off by multiplicative decrease, and immediately resumes probing. As a result, the average queue occupancy is extremely high (~105 packets on a 200-packet buffer), and the buffer fills to capacity multiple times throughout the 30-second trace.

### 2.3 BBR Results

```
Throughput:      28.6 Mbps (sender) / 27.6 Mbps (receiver)
Retransmissions: 0
Queue max:       104 packets
Queue avg:       9.5 packets
Buffer-full:     0.0% of samples
```

BBR operates at an estimated bandwidth-delay product (BDP) and actively avoids filling the buffer. During its ProbeBW phase BBR periodically up-probes (visible as brief queue spikes to ~100 packets); during ProbeRTT it intentionally reduces its sending rate to drain the queue toward zero -- a signature pattern that appears roughly every 10 seconds and is absent in all loss-based CCAs. The average occupancy is 11x lower than CUBIC, and no buffer-filling events occur.

### 2.4 CCA Identification via Queue Statistics

Both algorithms achieve similar throughput (~28-29 Mbps) under identical bottleneck conditions, confirming that queue dynamics -- not throughput -- are the discriminating signal.

| Feature | CUBIC | BBR | Separation |
|---|---|---|---|
| Avg queue depth | 104.8 pkts | 9.5 pkts | **11x** |
| Max queue depth | 200 pkts | 104 pkts | **1.9×** |
| Retransmissions (30s) | 35 | 0 | large |
| Buffer saturation events | frequent | none | definitive |

A simple threshold on average queue depth (> 50 pkts -> CUBIC, <= 50 pkts -> BBR) correctly classifies both experiments. This aligns with CCAnalyzer's observation that loss-based CCAs (CUBIC, Reno) systematically inflate queue depth to probe available bandwidth, whereas model-based CCAs (BBR) target the BDP inflection point and keep queues shallow.

**Throughput** is nearly identical for both -- CUBIC 29.1 Mbps vs BBR 28.7 Mbps -- confirming that throughput alone cannot distinguish the two CCAs under these conditions. Queue dynamics are the discriminating signal.

![Throughput over time (1-second rolling average from 5 ms qtrace samples). CUBIC and BBR achieve similar mean rates; the ProbeRTT dip at ~13 s in the BBR trace (brief drop to ~11 Mbps) is a distinctive BBR signature absent in CUBIC.](throughput_comparison.png)

![Queue depth over time for CUBIC (blue), BBR (orange), and real-world (green). Red dashed line marks the 200-packet buffer limit.](queue_all_three.png)

---

## 3. Part 2 -- Real-World Validation: speedtest.serverius.net

### 3.1 Setup

To test the CCA inference approach on real-world traffic, we run iperf3 in reverse mode (`-R`) from ns1 to the public iperf3 server **speedtest.serverius.net** (Amsterdam, NL) on port 5002. In reverse mode the remote server sends data to ns1, traversing the emulated 30 Mbps / 50 ms / pfifo / 200-packet bottleneck. Traffic enters ns1 via the download path (veth2 egress), so the queue observed shifts to **veth2**.

### 3.2 Results

```
Remote server:   speedtest.serverius.net (5.178.66.18, Amsterdam)
Throughput:      21.1 Mbps (receiver) -- below 30 Mbps bottleneck
Retransmissions: 154
Queue max:       200 packets
Queue avg:       15.3 packets
```

The lower throughput (21 vs 30 Mbps) reflects the real-world path between the TA VM and Amsterdam (~100+ ms true RTT), which interacts with the emulated 50 ms netem delay to make the effective RTT larger than in the controlled case. With a larger RTT the BDP-based sending rate is lower, so the bottleneck is not fully utilized.

The 154 retransmissions and the slow, step-wise rate ramp-up (1 Mbps -> 17 Mbps over the first 10 seconds) are consistent with **CUBIC** (loss-based, slow-start followed by multiplicative decrease on loss). The periodic queue spikes to 200 packets followed by brief collapses are the CUBIC sawtooth in the real-world setting.

However, the average queue depth (15.3 pkts) is much lower than the controlled CUBIC experiment (104.8 pkts). This is because the emulated bottleneck (30 Mbps) exceeds the server's actual delivery rate (21 Mbps), so the queue rarely has time to accumulate. This underscores a key challenge in real-world CCA inference: **the bottleneck must actually be the limiting resource** for queue dynamics to carry a clean CCA signal. When the bottleneck capacity exceeds the flow's rate, the queue stays shallow regardless of CCA.

### 3.3 Inference

Despite the attenuated signal, three features still suggest CUBIC:

1. **154 retransmissions** -- BBR would have had near-zero retransmissions at this rate
2. **Slow-start ramp** -- visible in the bitrate trace (1->22 Mbps over 20s), classic TCP slow-start
3. **Periodic buffer-filling events** -- queue hits 200 pkts several times despite the low average

Applying the avg-queue threshold (15.3 < 50) would incorrectly classify this as BBR; but combining avg queue with retransmission count and the presence of buffer-saturation events gives the correct CUBIC classification.

---

## 4. Discussion

The experiments confirm CCAnalyzer's core thesis: queue occupancy time-series is a powerful signal for CCA identification. The key findings are:

**Part 1:** Under controlled emulation, CUBIC and BBR are trivially distinguishable by average queue depth alone (11x difference). CUBIC fills the buffer, causes retransmissions, and produces a sawtooth; BBR stays near zero queue and never drops packets.

**Part 2:** Real-world CCA inference requires combining multiple features (avg depth, retransmission count, buffer-saturation frequency) because the bottleneck utilization affects the dynamic range of the queue signal. When the link is not fully utilized the avg-queue threshold approach degrades, but the qualitative pattern (periodic buffer saturation + high retransmissions) still distinguishes CUBIC from BBR.

**Limitations:** This project uses a single bottleneck link with fixed parameters. CCAnalyzer uses a richer feature set (queue statistics over multiple time windows, packet inter-arrival times) and a trained classifier across many CCAs. Our threshold approach works well for CUBIC vs BBR but would require extension for a full 10-CCA classifier.

---

## 5. Artifacts

| File | Description |
|---|---|
| `qtrace_cubic_iperf3.jsonl` | CUBIC queue trace (iperf3 upload, veth4, 30s) |
| `qtrace_bbr.jsonl` | BBR queue trace (iperf3 upload, veth4, 30s) |
| `qtrace_realworld.jsonl` | Real-world queue trace (serverius.net, veth2, 30s) |
| `qtrace_good.jsonl` | Original CUBIC queue trace (wget reference) |
| `queue_comparison.png` | CUBIC vs BBR two-panel plot |
| `queue_all_three.png` | Three-panel plot including real-world experiment |
| `throughput_comparison.png` | Throughput-over-time plot (all three experiments) |
| `plot_queue.py` | Original single-trace plotting script |
| `plot_queue_comparison.py` | CUBIC vs BBR comparison plot script |
| `intents_and_commands.md` | All intents submitted to ATW pipeline, LLM model used, direct API commands |

---
