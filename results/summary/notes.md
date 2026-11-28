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
