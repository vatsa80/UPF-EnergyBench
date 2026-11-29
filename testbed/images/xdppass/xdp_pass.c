// Paper A: no-op XDP program (XDP_PASS). Attached natively to eUPF's host-side veth peer so the veth
// driver enables NAPI there, which native XDP_TX from the eUPF side requires to deliver frames.
#include <linux/bpf.h>
#define SEC(n) __attribute__((section(n), used))
SEC("xdp") int xdp_pass(struct xdp_md *ctx) { return XDP_PASS; }
char _license[] SEC("license") = "GPL";
