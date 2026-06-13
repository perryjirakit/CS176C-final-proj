# CS176C Final Project -- Intents and Commands

## ATW Pipeline Configuration

- **Orchestration model:** `gemini-3.1-flash-lite` (via `ORCHESTRATOR_LLM_PROVIDER=gemini`)
- **NetGent model:** `gemini-3.1-flash-lite` (via `NETGENT_LLM_PROVIDER=gemini`)
- **Stack:** Docker Compose with prebuilt images (`docker-compose.public.yml` overlay)

---

## Part 1 -- CUBIC Baseline (Checkpoint Data)

The CUBIC data was collected in a prior checkpoint session via the ATW orchestration intent API:

```bash
curl -s -X POST http://localhost:8005/intent \
  -H "Content-Type: application/json" \
  -d '{
    "intent": "Run a wget download from https://speed.cloudflare.com/__down?bytes=104857600 over a 30 Mbps bottleneck with 50 ms added latency, pfifo queue, queue size of 200 packets and cubic congestion control. One trial, 30 seconds.",
    "workflow_source": "library",
    "context": {
      "aqm_policy": "pfifo",
      "buffer_packets": 200,
      "cc_algorithms": ["cubic"],
      "capacities": [30],
      "latencies": [50],
      "duration_seconds": 30,
      "num_trials": 1
    }
  }'
```

Queue trace saved as: `qtrace_good.jsonl` (veth4 interface)

---

## Part 1 -- BBR Experiment (This Session)

The BBR orchestration intent was submitted but failed due to an ephemeral worker container startup issue:

```bash
curl -s -X POST http://localhost:8005/intent \
  -H "Content-Type: application/json" \
  -d '{
    "intent": "Run a wget download from https://speed.cloudflare.com/__down?bytes=104857600 over a 30 Mbps bottleneck with 50 ms added latency, pfifo queue, queue size of 200 packets and bbr congestion control. One trial, 30 seconds.",
    "workflow_source": "library",
    "context": {
      "aqm_policy": "pfifo",
      "buffer_packets": 200,
      "cc_algorithms": ["bbr"],
      "capacities": [30],
      "latencies": [50],
      "duration_seconds": 30,
      "num_trials": 1
    }
  }'
# orchestration_id: orch-062cd5ab  -- status: failed (container startup issue)
```

**Fallback:** BBR and matched CUBIC experiments were run directly via the Substrate Worker REST API (bypassing orchestration). The same bottleneck parameters were applied identically.

### Substrate Worker API commands used

```bash
# 1. Apply bottleneck shaping (identical for CUBIC and BBR)
curl -X POST http://localhost:8002/shape \
  -H "Content-Type: application/json" \
  -d '{
    "upstream_iface": "veth4",
    "downstream_iface": "veth2",
    "download_mbps": 30.0,
    "upload_mbps": 30.0,
    "latency_ms": 50.0,
    "latency_location": "both",
    "qdisc": "pfifo",
    "buffer_packets": 200
  }'

# 2a. Set CUBIC in ns1 (for CUBIC run)
curl -X POST http://localhost:8002/congestion \
  -H "Content-Type: application/json" \
  -d '{"algorithm": "cubic", "namespace": "ns1"}'

# 2b. Set BBR in ns1 (for BBR run)
curl -X POST http://localhost:8002/congestion \
  -H "Content-Type: application/json" \
  -d '{"algorithm": "bbr", "namespace": "ns1"}'

# 3. Start queue trace (35s, 5ms interval, veth4)
curl -X POST http://localhost:8002/qtrace \
  -H "Content-Type: application/json" \
  -d '{
    "interfaces": ["veth2", "veth4"],
    "filename": "cubic_iperf3_upload_qtrace",
    "duration_seconds": 35,
    "interval_ms": 5
  }'

# 4. Run iperf3 upload from ns1 for 30 seconds
docker exec substrate-worker ip netns exec ns1 iperf3 -c 172.16.2.1 -p 5201 -t 30

# 5. Download the queue trace
curl http://localhost:8002/qtrace/{qtrace_id}/trace > qtrace_cubic_iperf3.jsonl
# (repeat steps 2b-5 for BBR, saving to qtrace_bbr.jsonl)
```

---

## Part 2 -- Real-World Experiment

```bash
# Shape bottleneck (same as Part 1)
curl -X POST http://localhost:8002/shape ...  # same payload as above

# Start queue trace on both interfaces
curl -X POST http://localhost:8002/qtrace \
  -H "Content-Type: application/json" \
  -d '{
    "interfaces": ["veth2", "veth4"],
    "filename": "realworld_serverius_qtrace",
    "duration_seconds": 40,
    "interval_ms": 5
  }'

# Run iperf3 reverse-mode download from ns1 to external server
docker exec substrate-worker ip netns exec ns1 \
  iperf3 -c speedtest.serverius.net -p 5002 -t 30 -R

# Download queue trace
curl http://localhost:8002/qtrace/{qtrace_id}/trace > qtrace_realworld.jsonl
```

**Server:** speedtest.serverius.net (5.178.66.18, Amsterdam NL), port 5002  
**Observed:** 21.1 Mbps, 154 retransmissions (CUBIC-like behavior from remote server)  
**Queue interface:** veth2 (download direction, egress toward ns1)
