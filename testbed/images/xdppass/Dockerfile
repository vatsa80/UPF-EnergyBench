# Paper A: builds xdp_pass.o and ships iproute2 to attach it (run with --net host --privileged).
FROM alpine:3.20 AS build
RUN apk add --no-cache clang llvm linux-headers
COPY xdp_pass.c /src/
RUN clang -O2 -g -target bpf -c /src/xdp_pass.c -o /xdp_pass.o
FROM alpine:3.20
RUN apk add --no-cache iproute2 ethtool
COPY --from=build /xdp_pass.o /xdp_pass.o
