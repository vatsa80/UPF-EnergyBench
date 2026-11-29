# results/ — output contract

Each sweep run writes a new folder:

    results/runs/<YYYYmmdd-HHMMSS>_<experiment>_<label>/
        config.yaml        exact config used (copied)
        env.json           kernel, CPU model, governor, turbo state, tool versions
        samples.csv        1 row per RAPL sample: t, rep, load_pct, phase(warmup|measure), energy_j, power_w, pkg_temp_c, freq_mhz_<core>...
        steps.csv          1 row per (rep, load_pct): mean_power_w, energy_j, delivered_mbit, target_mbps, achieved_mbps, loss_pct, max_temp_c, throttled
        iperf/             raw iperf3 JSON per step

`uv run python -m greenp1.analyze` reads every run and writes:

    results/summary/
        table2_datapath.csv        Table 2 (E1): P_idle, P_max, idle ratio, slope, R2 lin/quad, EPB@20/80%, max tput
        e1_curves.csv              mean +/- 95% CI power and EPB per load step, per datapath
        e2_breakeven.csv           1 vs 2 UPF power per load step + break-even load (or "none")
        e3_sharing.csv             dedicated vs shared energy per traffic mix + sharing gain %
        table3_tests.csv           T1 / T2 / T4 results
        excluded_steps.csv         steps left out of all tables/figures (listed in configs/exclusions.yaml, with reason)
        notes.md                   hand-written config/change log; analyze rewrites ONLY its marker block at the end
                                   (throttled steps, excluded steps, outlier candidates)
    results/figures/
        fig2_power_vs_load.png     fig3_epb_vs_load.png     fig4_breakeven.png     fig5_sharing.png

When a set of runs is complete, tell the paper chat "results ready" — it reads `results/summary/`
and `results/figures/` and fills Section IV of the paper.
