# Setup / config change log (Paper A)

## 2026-11-28 — initial setup
- uv env: Python 3.12 pinned; numpy pandas scipy matplotlib pyyaml jupyter ipykernel; dev: ruff pytest nbstripout.
  Jupyter kernel `greenp1` installed.
- Pre-existing on host: iperf3, turbostat, docker; gtp5g module already loaded; images free5gc/*:v4.2.3, eupf:local.
- testbed/free5gc-compose = rsync copy of ~/free5gc-compose (no .git); `.env.greenp1` sets COMPOSE_PROJECT_NAME=greenp1.
- Docker volume `greenp1_dbdata` = copy of `free5gc-compose_dbdata` (original only read). Contains subscribers
  imsi-208930000000001.. (UE config uses ...0001, DNN internet, S-NSSAI 1/010203).
- Testbed isolated from the CAS project's stack (~/free5gc-compose, untouched): in testbed/ only,
  all container_name -> `p1-*` (p1-upf, p1-ueransim, ...), bridge `br-greenp1`, subnet 10.100.210.0/24
  (static IPs: AMF .16, N3IWF .15, n3iwue .203; also edited n3uecfg, n3iwfcfg, n3iwf-ipsec.sh, tngfcfg, and the
  build/ulcl/prometheus compose files). UE pool 10.60.0.0/16 unchanged. Paper A configs use container `p1-ueransim`.
- docker compose fails on the folder name ("invalid URL escape %5G"); use `bash scripts/dc.sh ...`, which runs
  `docker compose -p greenp1` through the symlink ~/.local/share/greenp1/testbed.
- preflight.sh now FAILs if any container of compose project `free5gc-compose` (CAS stack) is running.
- Note: p1-tngf uses network_mode: host, like the original — never run both stacks at once.
- Pending: RAPL tmpfiles rule + governor/turbo (sudo, run by user via setup.sh / preflight.sh --fix).

## 2026-11-28 — testbed bring-up (task 2)
- `bash scripts/dc.sh up -d`: all p1-* NFs up; UPF (gtp5g forwarder) PFCP-associated with SMF; gNB NG Setup OK.
- Copied DB was in the pre-v4 subscriber format, which free5GC v4.2.3 UDM rejects. Fixed in `greenp1_dbdata` only
  (CAS volume untouched), all 500 authenticationSubscription docs:
  - `sequenceNumber` string -> object {sqn, sqnScheme NON_TIME_BASED, difSign POSITIVE, indLength 5, lastIndexes{ausf:0}}
  - added flat `encPermanentKey` (= permanentKey.permanentKeyValue) and `encOpcKey` (= opc.opcValue); old fields kept.
- Subscriber slice layout in DB (from earlier experiment): imsi-...0001-0075 SST2, 0076-0350 SST1, 0351-0500 SST3
  (all sd 010203, DNN internet). SMF pools: SST1 10.60/16, SST2 10.61/16, SST3 10.62/16. upfcfg dnnList lists only
  10.60 and 10.61 (needs 10.62 before E3).
- testbed uecfg.yaml: supi imsi-208930000000001 -> imsi-208930000000076 (eMBB, SST1) for E1.
- Result: UE registered, PDU session up, uesimtun0 = 10.60.0.1; ping -I uesimtun0 8.8.8.8: 5/5, avg 67 ms.
- Gotcha: config files are single-file bind mounts; after editing one, recreate the container
  (`bash scripts/dc.sh up -d --force-recreate <svc>`), since `sed -i` replaces the inode.
- Not yet: iperf3 inside p1-ueransim; UPF cpuset pinning; N3IWF/TNGF/n3iwue/webui/chf/nef still run (extra idle power).

## 2026-11-28 — setup.sh + preflight (task 1)
- setup.sh completed (apt: stress-ng, lm-sensors new; linux-tools-common/perf/bpftool upgraded to 7.0.0-44 pkgs,
  running kernel still 7.0.0-43). RAPL tmpfiles rule installed (/etc/tmpfiles.d/rapl-read.conf). git repo initialised.
- preflight.sh --fix: PASSED (governor performance, turbo off, mains, loadavg 0.56).
- CPU: i7-13620H, 16 threads. cpu0-11 = P-core HT pairs (2-3 one core, 6-7 another), cpu12-15 = E-cores.
  With turbo off: P max 2400 MHz, E max 1800 MHz. monitor_cores [2,3] and generator_cores 6-7 are each one P-core.
- `uv run python -m greenp1.rapl` (greenp1 stack up, UE attached, idle): 5.4-6.3 W pkg, 46-48 C.

## 2026-11-28 — traffic path, pinning (tasks 3-4)
- Images (rebuild: `docker build -t <tag> testbed/images/<dir>`):
  - greenp1/dn:1 = alpine:3.20 + iperf3 3.17.1 + iproute2 (testbed/images/dn)
  - greenp1/ueransim:iperf3 = free5gc/ueransim:latest + iperf3 3.18 (testbed/images/ueransim); used by p1-ueransim.
- New service `dn` (p1-dn, 10.100.210.200): N6 endpoint; runs `sleep infinity`, sweep starts `iperf3 -s -p <port>`
  (server_container: p1-dn). Route 10.60.0.0/14 via UPF.
- p1-upf static IP 10.100.210.100. upf-iptables.sh: POSTROUTING RETURN for -d 10.100.210.200 before MASQUERADE,
  so UE<->DN traffic is routed, not NATed (verified: DN sees source 10.60.0.1). Other egress still NATed.
  Caveat: N3 and N6 share the same docker bridge (single privnet), as in upstream compose.
- cpuset: p1-upf "2,3" (monitor_cores); p1-ueransim and p1-dn "6,7" (generator_cores). Other NFs unpinned.
- Configs: server_ip 10.100.210.200, server_container p1-dn (E1 + example); udp_len 1400 -> 1372 in E0b/E1/example
  (UE uesimtun0 MTU 1400; 1400 B payload fragmented every datagram: 200 Mb/s gave 26% loss vs 0.02% with 1372).
- UE is still started by hand after `up`: `docker exec -d p1-ueransim sh -c './nr-ue -c ./config/uecfg.yaml > /tmp/ue.log 2>&1'`
- Functional check (not calibration): UDP 1372 B, 100 Mb/s 0.00% loss, 200 Mb/s 0.02% loss.
- FINDING (softirq placement): during a 200 Mb/s test ~57% of NET_RX/TX softirq time ran on CPUs 6-7, ~16% on 2-3.
  veth forwarding runs in the sender's softirq context, so the kernel datapath (gtp5g) mostly executes on the
  generator cores, not the UPF cpuset. Cpuset pins only go-upf userspace. Relevant to how monitor_cores freq is read.
- FINDING (URR flood): smfcfg urrThreshold: 1000 (bytes, upstream default; same in ~/free5gc-compose) makes go-upf send
  a usage report per ~1 KB: ~63k serveUSAReport + ~60k handleSessionReportRequestTimeout log lines in 30 s; go-upf up to
  ~118% CPU under load. Not changed yet — decision pending (affects gtp5g vs eUPF fairness).

## 2026-11-28 — URR threshold
- testbed smfcfg.yaml: urrThreshold 1000 -> 100000000 (100 MB, decimal bytes). urrPeriod 10 s and requestedUnit 1000
  unchanged. Rationale: upstream 1 KB threshold made go-upf send a usage report per ~1 KB (control-plane load that
  scales with traffic, would bias gtp5g vs eUPF). Same setting must be used for the eUPF runs.
- Check after change (stack recreated, UE re-attached): UDP 1372 B @200 Mb/s, 10 s -> 199.8 Mb/s, 0.09% loss;
  go-upf 0% CPU (8 x 1 s samples); UPF log: 3 serveUSAReport, 0 report timeouts (was ~60k per 30 s).

## 2026-11-28 — CAL (gtp5g)
- Tool: `uv run python -m greenp1.calibrate configs/e1_gtp5g.yaml` (new module; writes results/calibration/, not runs/).
  UDP 1372 B, UE p1-ueransim (cpuset 6,7) -> p1-dn 10.100.210.200 via p1-upf gtp5g (cpuset 2,3), urrThreshold 100 MB.
- Coarse (15 s x1) results/calibration/20261128-194046_CAL_gtp5g: 100 0.00%, 200 0.09%, 300 44%, 400 35%, 500 32%,
  600 39%, 800 66%, 1000 81% loss. Delivered throughput peaks ~280 Mb/s then falls (overload collapse).
- Fine (30 s x3) results/calibration/20261128-194402_CAL_gtp5g: 180 0.05-0.15%, 200 0.07-0.10%, 220 1.10-1.21%,
  240 31-34%, 260 38-41%.
- => max_rate_mbps = 200 set in e0_generator, e1_gtp5g, e1_eupf, experiment.example.
- BOTTLENECK = GENERATOR, not UPF: CPUs 6-7 (UERANSIM nr-gnb/nr-ue userspace GTP + iperf3 + veth softirq) 94-95% busy
  at 200 Mb/s, 99-100% from 240; UPF CPUs 2-3 at 1-9%. So 200 Mb/s is the UERANSIM limit on one P-core, and the
  gtp5g datapath is far from saturated. E1 "100% load" therefore means 200 Mb/s offered, not UPF capacity.
  Same max_rate must be used for eUPF so both datapaths see identical offered load.

## 2026-11-28 — CAL redo with wider generator (supersedes max_rate 200 above)
- generator_cores 6-7 -> 6-11 (3 P-cores: HT pairs 6-7, 8-9, 10-11) in all configs; p1-ueransim and p1-dn cpuset "6-11".
  UPF stays on 2,3. Free: 0-1, 4-5 (P), 12-15 (E). UE re-attached, now 10.60.0.2 (calibrate/sweep read it dynamically).
- Coarse 15 s x1 (…195504_CAL_gtp5g): 200 0.00%, 300 0.08%, 400 0.41%, 500 1.30%, 600 2.35%, 800 25.8% loss.
- Fine 30 s x3 (…195713, …200759, …201658_CAL_gtp5g), loss % per rep:
  380 0.12/0.20/0.00 · 400 0.00/0.00/0.02 · 420 0.03/0.02/0.02 · 440 0.14/0.00/0.01 · 460 0.11/0.06/0.07
  480 0.03/0.10/0.13 · 500 0.09/0.11/0.06 · 520 0.05/0.04/0.10 · 540 0.11/0.06/0.03 · 560 0.18/0.13/0.11
  580 0.43/0.13/0.33 · 600 0.99/0.73/1.19 · 620 1.68/1.41/1.25 · 640 1.17/0.80/1.04
- => max_rate_mbps = 580 (highest rate with <1% loss in all 3 reps; 600 straddles 1%). Set in e0_generator, e1_gtp5g,
  e1_eupf, experiment.example. Pkg temp 50-54 C throughout, no throttling.
- Bottleneck still on the generator side: UPF CPUs 2-3 at 0-2% busy; CPUs 6-11 avg ~42-50% (not saturated), so the
  limit is likely a single UERANSIM thread (userspace GTP-U in nr-gnb / TUN in nr-ue) rather than gtp5g. Note the gtp5g
  softirq work also runs on 6-11, so generator vs datapath CPU cannot be cleanly separated by cpuset.
- The single 15 s run at 500 (1.30%) disagreed with the 30 s x3 runs (~0.1%); use the fine runs.

## 2026-11-28 — eUPF (task 6)
- eUPF image eupf:local, built from ~/eupf at v0.7.1-7-g241af93 (image created 2026-07-22).
- Switch datapath: `UPF=eupf bash scripts/dc.sh up -d` (adds testbed/free5gc-compose/docker-compose.eupf.yaml, which
  overrides only service free5gc-upf: container p1-eupf, privileged, memlock unlimited, ip_forward=1,
  config/eupfcfg.yaml). Inherited unchanged: alias upf.free5gc.org, IP 10.100.210.100, cpuset 2,3.
  Back to gtp5g: `UPF=eupf bash scripts/dc.sh rm -sf free5gc-upf && bash scripts/dc.sh up -d`, then restart p1-smf
  and re-attach the UE (SMF must re-associate with the new UPF).
- eupfcfg: interface [eth0] (N3+N6 on one veth, as go-upf), n3_address 10.100.210.100, pfcp_node_id upf.free5gc.org
  (hostname accepted, so smfcfg.yaml is unchanged), feature_ueip/ftup false (SMF allocates UE IP + TEID).
  SMF config (incl. urrThreshold 100 MB) is identical for both datapaths.
- XDP ATTACH MODE: **generic** (recorded for the method section).
  - native: attaches fine (kernel shows `xdp`, prog id) and PFCP/UE session works, but every XDP_TX frame is lost on
    the veth: container-side ethtool -S `rx_queue_0_xdp_tx_errors` (8 errors). After `ethtool -K <host peer veth> gro on`
    the errors stop (`xdp_tx` counts 6 -> 13) but the frames still never reach the bridge (host peer rx_packets +1
    for 3 pings, no drop counter moves, tcpdump on br-greenp1 shows only the GTP uplink). Not pursued further
    (kernel 7.0 veth XDP path). Upstream eUPF README: "Generic-only at the moment".
  - generic: works. First pings after (re)start can be lost until eUPF's neighbours resolve (warm-up covers it);
    steady state 40/40 pings, RTT ~0.36 ms (gtp5g ~0.4 ms).
- CHECKSUM FIX (applies to both datapaths): with XDP, DN->UE TCP/UDP packets kept CHECKSUM_PARTIAL from the DN veth
  and reached the UE with bad inner checksums (ping fine, iperf3 TCP control connection timed out).
  p1-dn now runs `ethtool -K eth0 tx off` at start (image greenp1/dn:2 adds ethtool). After: TCP via eUPF 843 Mb/s.
  Used in gtp5g runs too, so the DN behaves identically.
- Helper image greenp1/tools:1 (alpine + ethtool, tcpdump, iproute2; testbed/images/tools) for captures/ethtool:
  `docker run --rm --net container:<c> greenp1/tools:1 ...` or `--net host` for br-greenp1.
- calibrate.py/sweep.py: iperf3 `--connect-timeout 5000` (+ subprocess timeout in calibrate) so a dead control
  connection fails fast instead of hanging. A first eUPF check (…204322_CAL_eupf) is invalid: 0 Mb/s from that bug.
- eUPF generic, final DN config (…205146_CAL_eupf, 20 s x2): 200 0.00/0.00%, 400 0.13/0.03%, 580 1.72/2.31%,
  620 3.12/2.98% loss. Control gtp5g with the same DN config (…205557_CAL_gtp5g): 400 0.01/0.02%, 580 1.86/2.66%.
  => the DN checksum change cut headroom for BOTH datapaths; max_rate 580 is no longer valid -> recalibrating.

## 2026-11-28 — final setup before overnight runs
- Final CAL, gtp5g, DN tx-csum off, generator 6-11 (…205749_CAL_gtp5g, 30 s x3), loss %:
  460 0.64/0.20/0.68 · 480 0.14/0.15/0.08 · 500 0.37/0.47/0.72 · 520 0.91/1.27/1.64 · 540 0.53/1.53/0.85 ·
  560 0.89/0.83/1.19  => **max_rate_mbps = 500** (highest rate <1% in all reps), set in E0b/E1/example configs.
- eUPF NATIVE XDP now works: no-op XDP_PASS program (testbed/images/xdppass, image greenp1/xdppass:1) attached in
  native mode to eUPF's host-side veth peer via `bash scripts/eupf_veth_xdp.sh` (docker, no sudo; re-run after every
  eUPF (re)create). Veth native XDP_TX needs the peer to have an XDP program (GRO alone was not enough here).
  Check: pings 20/20 after warm-up, TCP 803 Mb/s. eUPF native (…211048_CAL_eupf, 30 s x3): 480 0.07/0.06/0.02,
  500 0.21/0.14/0.17, 520 0.40/0.32/0.21 % loss -> max_rate 500 valid for eUPF too.
  => E1-eupf uses **native** XDP (compose default XDP_MODE=native). Note for method section: the gtp5g run has no XDP
  program on its host veth; the eUPF run has the no-op one (needed for native XDP_TX on veth).
- Unused NFs (chf, n3iwf, tngf, nef, webui, n3iwue) moved behind compose profile `extra`; `dc.sh up -d` starts the
  core only (db nrf amf ausf nssf pcf smf udm udr upf ueransim dn). Verified: UE registers, 500 Mb/s 0.36% loss.
  Side effect: one SMF log line "chf selection error: no CHF found" per PDU session (no charging; harmless).
  Idle pkg power, UE attached, 120 x 1 s: core-only 4.537 W (sd 0.166) vs full 4.526 W (sd 0.257): no measurable
  saving, lower variance.
- New configs: e1_gtp5g_idle.yaml / e1_eupf_idle.yaml (experiment E1, mode idle, 1 x 600 s, UE attached, no traffic
  -> load_pct 0 = P_idle in analyze). E1 monitor_cores now [2,3,6..11]; E0b monitor_cores [6..11].
- Overnight chain: scripts/overnight.sh (E0a -> E0b -> E1-gtp5g idle+sweep -> switch to eUPF native -> E1-eupf
  idle+sweep -> analyze). preflight before every run; UE attach+ping+UDP check (3 tries) before each E1; 120 s settle
  after stack changes.

## 2026-11-29 — overnight chain (scripts/overnight.sh)
- configs/e0_idle.yaml: OK
- configs/e0_generator.yaml: OK
- configs/e1_gtp5g_idle.yaml: OK
- configs/e1_gtp5g.yaml: OK
- configs/e1_eupf_idle.yaml: OK
- configs/e1_eupf.yaml: OK
- Full log: results/summary/overnight-20261128-2124.log

### 2026-11-29 — overnight results review (Claude)
- All 6 stages OK. 0 throttled steps; max pkg temp 52 °C. min_freq ~400 MHz is idle monitored cores downclocking (not throttling).
- eUPF: xdp_attach_mode=native confirmed; xdp_stats at end: aborted 0, drop 0, pass 1700, tx 112.8 M. First eUPF UE check got 5/10 pings (neighbour warm-up); second try 10/10.
- Idle: E0a host idle 2.52 W (3×10 min, 2.49–2.53) vs 5GC idle 2.42 W (gtp5g) / 2.46 W (eUPF), 1×10 min each.
  5GC idle cost is below run-to-run noise -> analyze reports negative net P_idle and idle_ratio; treat as "≈0, not resolvable", not as a result.
- Outlier (kept, not dropped): E1 gtp5g rep 1, 40% step = 7.74 W vs 6.72–6.82 W in the other five 40% runs. It inflates gtp5g 40% mean/CI.
- 40% is below 30% on both datapaths in most reps (6.76–6.8 W vs 6.93–7.02 W) — same shape in E0b (4.17 vs 4.22 W), so likely generator/pacing, not UPF.
- eUPF vs gtp5g total power: within CI at 10–30%; eUPF lower by 0.06–0.19 W at 50–100% (100%: 9.396±0.007 vs 9.587±0.010 W, ~2%).
  Caveat: one session each, fixed order (gtp5g then eUPF), no interleaving -> drift cannot be excluded yet.
- "Net" power = E1 minus E0b loopback iperf3; it still contains UERANSIM (userspace GTP-U encap/decap on the generator cores), so net ≠ UPF-only.

## 2026-11-29 — E1 reversed-order chain (scripts/e1_reversed.sh: eUPF first, then gtp5g)
- configs/e1_eupf_idle.yaml: OK
- configs/e1_eupf.yaml: OK
- configs/e1_gtp5g_idle.yaml: OK
- configs/e1_gtp5g.yaml: OK
- Full log: results/summary/e1-reversed-20261129-0421.log

### 2026-11-29 — order check: E1 reversed (eUPF first 04:25, gtp5g 05:59) — review (Claude)
- All 4 stages OK; native XDP confirmed; both UE checks passed first try; 0 throttle flags (max 58 °C).
- **Background-job contamination found (steps kept in steps.csv, flagged here, excluded only in the comparison below):**
  - N2 gtp5g rep 1, 90% and 100% (11.11 W / 12.00 W, 1-s peaks up to 20.8 W, loss 1.34% at 100%): unattended-upgrade
    (apt-daily-upgrade.service 06:32:16–06:35:31, upgraded libc6/binutils/cloud-init, 3 min 50 s CPU, 2.5 GB RAM).
  - N1 gtp5g rep 1, 40% (7.74 W vs 6.72–6.82 W): apt-daily.service + packagekit started 23:38:56, inside that step's measure window.
  - Smaller timers during runs (fwupd-refresh ~hourly, sysstat-collect every 10 min) hit both datapaths alike; not removed.
  - Preflight does not check systemd timers -> must disable apt-daily / apt-daily-upgrade / fwupd-refresh timers before future runs.
- **Result holds in both orders.** eUPF − gtp5g package power (contaminated steps excluded, 6 reps per point pooled over N1+N2):
  10%: −0.01 W (n.s.) · 20%: −0.04 · 30%: −0.18 (noisy) · 40%: −0.05 · 50%: −0.07 · 60%: −0.10 · 70%: −0.07 · 80%: −0.15 · 90%: −0.15 · 100%: −0.17 W.
  Per night at 80/90/100%: N1 −0.155/−0.165/−0.191, N2 −0.136/−0.135/−0.145 W. Same sign and size whichever ran first -> not drift.
  Relative: ~0.8–1.8% of package power at ≥40% load; within noise at 10–20%.
- Same-datapath night-to-night repeatability (clean steps): eUPF within ±0.06 W at every load.
- Note: analyze pools all E1 runs per label and does NOT exclude the contaminated steps, so results/summary/*.csv and figures
  currently include them (gtp5g 90/100% means inflated). Exclusion must be done via a documented rule in analyze, not by editing results.

### 2026-11-29 — notes.md recovered
- `greenp1.analyze` used to rewrite the whole of notes.md, so its runs at 02:24 and 07:30 deleted this change log.
  The file was rebuilt word for word from the Claude Code session transcript (every write to notes.md, in order). The
  status block for the first overnight chain was rebuilt from overnight-20261128-2124.log.
- analyze now updates only the block between the `analyze:begin` and `analyze:end` markers at the end of this file.

### 2026-11-29 — exclusion rule + preflight background-job checks
- New `configs/exclusions.yaml`: a step is excluded only with independent evidence (journalctl/apt log) of a non-experiment
  job inside its measure window (from iperf3 JSON timestamps). analyze drops these from all tables/figures, writes
  results/summary/excluded_steps.csv, and lists them plus "outlier candidates" (>5% from the median of their reps, not
  excluded) in its notes block. results/runs/ untouched.
- Excluded (4 steps, all gtp5g): N1 rep1 40% (apt-daily 23:38:56), N2 rep1 90%+100% (unattended-upgrade 06:32–06:35),
  N2 rep3 30% (snapd Firefox auto-refresh 07:08:58–07:09:37; found by the new outlier-candidate check: 18/120 samples >8 W).
  No eUPF step was hit (timing luck), so the excluded set is one-sided -> gtp5g has n=5 at 30/40/90/100%, eUPF n=6.
- After exclusion, eUPF − gtp5g package power: 10% −0.01 · 20% −0.04 · 30% −0.10 · 40% −0.05 · 50% −0.07 · 60% −0.10 ·
  70% −0.07 · 80% −0.15 · 90% −0.15 · 100% −0.17 W (−0.2 … −1.8%).
- preflight.sh now FAILs if apt-daily / apt-daily-upgrade / fwupd-refresh / man-db / update-notifier-download timers
  are active, if snap auto-refresh is not held, or if apt/dpkg/unattended-upgrade/packagekitd/fwupdmgr/mandb run.
  `--fix` stops the timers (until reboot) and runs `snap refresh --hold=12h` (sudo).

## 2026-11-29 — E2 setup (RQ2: 1 UPF vs 2 UPFs, same total load)
- Datapath for E2: go-upf + gtp5g (free5GC reference UPF; no veth XDP helper needed). eUPF E2 not planned yet.
- Steering by slice, using the existing multi-S-NSSAI SMF/AMF/NSSF/gNB/DB config (no DB change):
  UE-A = imsi-...0076, SST1, 10.60.0.0/16 (uecfg.yaml, uesimtun0) -> always UPF1;
  UE-B = imsi-...0001, SST2, 10.61.0.0/16 (new uecfg2.yaml, imei ...810, uesimtun1) -> UPF1 (1upf) or UPF2 (2upf).
  Both UEs run as two nr-ue processes in p1-ueransim (attach order A then B gives uesimtun0/uesimtun1).
  Both slices carry identical best-effort UDP; the slice is only the steering mechanism.
- TOPO=1upf (label 1upf) = base compose: one UPF (p1-upf, cpuset 2,3) serves SST1+SST2; UPF2 does not exist.
  TOPO=2upf (label 2upf) = + docker-compose.2upf.yaml: p1-upf2 (go-upf+gtp5g, 10.100.210.101, alias upf2.free5gc.org,
  cpuset 4,5, config/upfcfg2.yaml: dnnList 10.61.0.0/16), SMF mounts config/smfcfg-2upf.yaml (UPF: SST1+SST3,
  UPF2: SST2, links gNB1-UPF and gNB1-UPF2), DN adds route 10.61.0.0/16 via .101.
  `dc.sh` takes TOPO=1upf|2upf; switching back uses `dc.sh up -d --remove-orphans` (removes p1-upf2, recreates smf+dn).
  Base compose: p1-ueransim also mounts config/uecfg2.yaml (unused in E1).
- Verified: both UPFs PFCP-associated; 5 s @100 Mb/s per UE -> UPF eth0 rx +66 MB on the intended UPF, 0 MB on the
  other (2upf: A->UPF1 only, B->UPF2 only; 1upf: both -> UPF1).
- Dual-UE load (2 flows x half the total, 20 s): 2upf 500 -> 0.03-0.05% loss/flow, 600 -> 0.6%, 700 -> 4.8%;
  1upf 500 -> 0.01-0.04%, 600 -> 1.0%, 700 -> 5.3%. => max_rate_mbps 500 (total) kept for E2.
  Limit is the same in both topologies -> still generator-bound (UERANSIM); the single UPF is never saturated in E2,
  so E2 measures the fixed+per-bit cost of running a second UPF below saturation, not a capacity break-even.
- Configs: e2_1upf.yaml / e2_2upf.yaml (tunnel, 3 reps, flows ueA_sst1 :5201 + ueB_sst2 :5202, share 0.5 each,
  monitor_cores 2-11) and e2_*_idle.yaml (1 x 600 s, both UEs attached).
- Run script scripts/e2_run.sh: balanced A-B-B-A order (1upf, 2upf, 2upf, 1upf) -> 6 reps + 2 idle runs per topology;
  per segment: switch topology, attach both UEs, check IPs/pings/UDP loss/per-UPF placement (3 tries), 120 s settle.
  Sweep smoke test (2 flows, outside results/): 500 Mb/s total -> 499.9 Mb/s, 0.02% loss.

## 2026-11-29 — E2 chain (scripts/e2_run.sh, A-B-B-A: 1upf 2upf 2upf 1upf)
- configs/e2_1upf_idle.yaml: OK
- configs/e2_1upf.yaml: OK
- configs/e2_2upf_idle.yaml: OK
- configs/e2_2upf.yaml: OK
- configs/e2_2upf_idle.yaml: OK
- configs/e2_2upf.yaml: OK
- configs/e2_1upf_idle.yaml: OK
- configs/e2_1upf.yaml: OK
- Full log: results/summary/e2-20261129-1303.log

## 2026-11-29 — E2 results review (run 13:03-19:21, scripts/e2_run.sh, A-B-B-A)
- All 8 stages OK; all 4 UE/placement checks passed on try 1 (UPF1 rx A/B 66/66 MB in 1upf; 66/0 + UPF2 0/66 MB in 2upf).
  Runs: 1upf 20261129-131819 + 20261129-180002; 2upf 20261129-145228 + 20261129-162554 (n=6 per load per topology).
- 0 throttled steps; max pkg temp 53 C; loss <0.04 % at every step; achieved = target rate in both topologies.
- **Result:** 2upf - 1upf package power is between -0.02 and +0.19 W at every load. Only at 100 % is it significant
  (+0.040 W, 95% CI +0.021..+0.058, Welch p=0.001, i.e. +0.4 %). 10 % (+0.17 W, p=0.06) and 60 % (+0.19 W, p=0.09) lean the
  same way but are not significant. No load at which 2 UPFs is cheaper -> **no break-even** within the generator-bound range.
- analyze.py changed: the old break-even rule took the first load with a negative mean difference (gave "20 %", which was
  noise, diff -0.014 W, p=0.84). It now requires the Welch 95% CI of (2upf-1upf) to lie below 0 at that load and all higher
  loads; e2_breakeven.csv gained diff_ci95_low/high and welch_p columns. Paper: cite "none".
- Interpretation for RQ2: a second, lightly loaded gtp5g UPF (go-upf process + kernel module path, cores 4-5) adds no
  measurable package power up to 500 Mb/s total; splitting gives no saving either, because neither UPF is near saturation
  (UPF cores 1-5 % busy). The break-even question cannot be answered on this generator-bound testbed.
- Generator artefact (not a UPF effect): power drops from 70 % to 80 % in every rep of both topologies (~10.3 -> 9.05 W).
  Per flow this is 175 -> 200 Mb/s. E1 (one flow) shows the same dip at 150 -> 200 Mb/s (30 -> 40 %), and E0b (loopback, no
  UERANSIM) does not. So it is a UERANSIM/iperf3 behaviour change near 200 Mb/s per flow. It affects both arms equally.
- Idle runs (10 min, both UEs attached): 1upf 2.91 / 2.64 W, 2upf 2.59 / 2.55 W. Spread between same-topology runs
  (0.26 W) is larger than the topology difference, so idle cost of the 2nd UPF is not resolvable.
- Outlier candidates (2, both LOW readings: 2upf rep 3 10 % 4.96 W; 1upf rep 2 30 % 6.55 W). A background job cannot lower
  power, so there is no basis under the exclusion rule; kept.

## 2026-11-29 — E3 setup (RQ3: 3 slices on 3 dedicated UPFs vs 1 shared UPF), go-upf + gtp5g
- Slices / UEs (subscribers already in the DB; AMF/NSSF/gNB already had SST1-3, SD 010203):
  UE-A imsi-208930000000076 SST1 eMBB 10.60/16 (uecfg.yaml); UE-B imsi-...0001 SST2 URLLC 10.61/16 (uecfg2.yaml);
  UE-C imsi-...0351 SST3 mMTC 10.62/16 (new testbed/free5gc-compose/config/uecfg3.yaml, imei ...3811, mounted in ueransim).
- shared = base compose (TOPO=1upf): smfcfg.yaml already put SST1/2/3 on UPF1. Changed upfcfg.yaml: dnnList gained
  10.62.0.0/16 (UPF1 had only 10.60 and 10.61). This also applies to E1/E2's UPF1 config if re-run; no effect on their slices.
- dedicated = TOPO=3upf (new docker-compose.3upf.yaml + scripts/dc.sh case): UPF1 p1-upf SST1 (cpuset 2,3), UPF2 p1-upf2
  SST2 (4,5, upfcfg2.yaml), UPF3 p1-upf3 SST3 (cpuset 0,1 = P-core 0, 10.100.210.102, new upfcfg3.yaml), SMF uses new
  smfcfg-3upf.yaml (one UPF per slice, links gNB1-UPF/UPF2/UPF3). DN routes 10.60/10.61/10.62 via .100/.101/.102.
  UPF3 on P-core 0 (not E-cores 12-15) so all UPFs are on the same core type; core 0 also runs unpinned host tasks.
- Checks 2026-11-29 19:25-19:33: all 3 UPFs PFCP-associated; 3-UE check (scripts/e3_run.sh, E3_CHECK=...) PASS in both
  topologies; placement by UPF eth0 rx: dedicated A/B/C -> 66 MB on UPF1/UPF2/UPF3 only; shared -> 66 MB each on UPF1.
- Traffic mix: eMBB 70 % / URLLC 20 % / mMTC 10 % of the total (flow 'share'), same 1372 B UDP payload for all slices
  (no per-slice packet size or latency traffic model -> state as a limitation). load_steps_pct = mix level 10..100 %.
- max_rate_mbps = 450 for E3 (not 500): with 3 concurrent flows the 350 Mb/s eMBB flow lost 0.88/1.41/1.32 % (shared) and
  1.57 % (dedicated) at 500 total; at 450 it lost 0.31 % (shared) and 0.26/0.49 % (dedicated); URLLC/mMTC <0.01 %.
  Same in both topologies -> generator (UERANSIM nr-ue/gNB) limit, not UPF.
- Sweep smoke test (dedicated, 2 steps, written to scratchpad, not results/): 3 flows, 450 Mb/s at 0.16 % loss.
- Run plan: scripts/e3_run.sh, A-B-B-A shared/dedicated/dedicated/shared, 6 reps + 2 idle runs per label, ~6.3 h.
  monitor_cores [0..11].

## 2026-11-30 — E3 chain (scripts/e3_run.sh, A-B-B-A: shared dedicated dedicated shared)
- configs/e3_shared_idle.yaml: OK
- configs/e3_shared.yaml: OK
- configs/e3_dedicated_idle.yaml: OK
- configs/e3_dedicated.yaml: OK
- configs/e3_dedicated_idle.yaml: OK
- configs/e3_dedicated.yaml: OK
- configs/e3_shared_idle.yaml: OK
- configs/e3_shared.yaml: OK
- Full log: results/summary/e3-20261129-1941.log

## 2026-11-30 — E3 results review (run 2026-11-29 19:41 - 2026-11-30 01:59, scripts/e3_run.sh, A-B-B-A)
- All 8 stages OK; all 4 three-UE checks passed on try 1 (placement: shared -> 66 MB per UE on UPF1 only; dedicated ->
  UE-A/B/C 66 MB on UPF1/UPF2/UPF3 only). Runs: shared 20261129-195536 + 20261130-003834; dedicated 20261129-213016 +
  20261129-230355 (n=6 per mix level per topology). 0 throttled, max pkg temp 54 C, max loss 0.30 % (eMBB flow at 100 %),
  achieved >= 99.8 % of target everywhere. No outlier candidates in E3. Charger reconnected 19:40 just before launch.
- **Result:** dedicated - shared package power is -0.027 to +0.063 W at every mix level (rep spread ~0.05 W); none is
  significant (Welch 95% CI includes 0 everywhere; smallest p = 0.06 at 100 %). Sharing gain (energy per 120 s window,
  % of dedicated) = 0.2 % on average, range -0.4 to +0.6 % -> **no measurable sharing gain** below generator saturation.
- Idle (10 min, 3 UEs attached): shared 2.75 / 2.71 W, dedicated 2.77 / 2.74 W -> two extra idle UPFs cost <= ~0.03 W,
  not resolvable.
- Same reading as E2: an extra go-upf + gtp5g UPF that carries little traffic costs almost nothing in package power;
  with UPF cores only a few % busy, consolidation/isolation choice is energy-neutral on this testbed. A sharing gain
  would only appear if UPF processing power were a large share of package power (higher rates / more UPF work), which
  the UERANSIM generator (450 Mb/s with 3 flows) cannot reach.
- analyze.py: E3 now adds diff_ded_minus_shared_W, diff_ci95_low/high, welch_p to e3_sharing.csv and an E3 line to the
  auto notes block. Mix levels show the same flattening at 60-70 % (per-flow eMBB 189-221 Mb/s) as the E1/E2 generator dip.

<!-- analyze:begin (auto-generated by greenp1.analyze; edits here are overwritten) -->
## Analysis notes (auto)

- Excluded steps (configs/exclusions.yaml): 4
  - 20261128-233018_E1_gtp5g rep 1 load 40%: 7.740 W — unattended apt job (apt-daily.service + packagekit) during the measure window
  - 20261129-060929_E1_gtp5g rep 1 load 90%: 11.105 W — unattended-upgrade (apt-daily-upgrade.service) installed packages during the measure windows
  - 20261129-060929_E1_gtp5g rep 1 load 100%: 11.999 W — unattended-upgrade (apt-daily-upgrade.service) installed packages during the measure windows
  - 20261129-060929_E1_gtp5g rep 3 load 30%: 7.547 W — snapd auto-refresh (Firefox snap downloaded, mounted and post-refresh hooks run) during the measure window
- Outlier candidates (>5% from group median, NOT excluded; check journalctl): 2
  - 20261129-162554_E2_2upf rep 3 load 10%: 4.956 W (median 5.232 W)
  - 20261129-180002_E2_1upf rep 2 load 30%: 6.545 W (median 6.901 W)
- Throttled steps flagged: 0
- Host idle (E0a): 2.52 W
- Generator baseline (E0b) steps: 10
- E2 break-even (2upf significantly cheaper than 1upf from this load up, Welch 95% CI): none
- E2 loads where 2upf costs significantly MORE than 1upf: [100]; diff range -0.022 to +0.188 W
- E3 sharing gain (dedicated - shared energy, % of dedicated): 0.2% (range -0.4 to 0.6%); mix levels with a significant difference (Welch 95% CI): none
<!-- analyze:end -->
