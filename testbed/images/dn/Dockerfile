# Paper A: minimal data-network (N6) endpoint running iperf3 servers.
# :2 adds ethtool (DN disables tx checksum offload at start, see docker-compose.yaml).
FROM alpine:3.20
RUN apk add --no-cache iperf3 iproute2 ethtool
