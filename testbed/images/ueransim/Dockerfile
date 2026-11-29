# Paper A: free5GC UERANSIM image + iperf3 (UE-side traffic generator).
FROM free5gc/ueransim:latest
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends iperf3 \
    && rm -rf /var/lib/apt/lists/*
