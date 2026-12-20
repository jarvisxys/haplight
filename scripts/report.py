"""
Paper tables from the experiments' analysis outputs (plan, Statistics: "no number is ever
typed by hand"). Every table is a LaTeX fragment (booktabs tabular, no float) written to
OUT/<name>.tex, for \\input in the paper. A table whose inputs are missing is skipped and
listed, so the script can run at any stage of the project.

    uv run python -m scripts.report [--root D:/haplight-data/runs] [--out results/paper_tables]

Inputs: the CSV files each experiment's analysis.py writes (BUILDERS lists the folders and
files). Each folder is looked for under ROOT/<dir> and ROOT/server/<dir>.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.config import load_config  # noqa: E402

OURS = "HAPLight-RL"
# Column order of the method tables; methods not listed follow in the order found.
METHOD_ORDER = ["FixedTime", "FixedTime-mean", "SOTL", "MaxPressure", "EfficientMP", "AdvancedMP",
                "CABP", "GreedyHAP", "GreedyHAP-SA", "MPLight", "Com-MP", OURS]
DISPLAY = {"EfficientMP": "Efficient-MP", "AdvancedMP": "Advanced-MP", "FixedTime-mean": "FixedTime (mean)"}
SCENARIO_NAME = {"s1": "S1", "s2": "S2", "s3": "S3"}
MINUS = "\N{MINUS SIGN}"


# ---------------------------------------------------------------- formatting

def tex(s: str) -> str:
    return (str(s).replace("\\", r"\textbackslash{}").replace("&", r"\&").replace("%", r"\%")
            .replace("_", r"\_").replace("#", r"\#").replace(MINUS, "$-$"))


def num(x: float, nd: int = 1) -> str:
    """A number for LaTeX; minus as math minus; inf/nan as an en dash."""
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "--"
    s = f"{x:.{nd}f}"
    return s.replace("-", "$-$") if s.startswith("-") else s


def pct(x: float, nd: int = 1) -> str:
    return "--" if not math.isfinite(x) else num(100 * x, nd)


def pct_ci(med: float, lo: float, hi: float, nd: int = 1) -> str:
    return f"{pct(med, nd)} [{pct(lo, nd)}, {pct(hi, nd)}]"


def order_methods(names) -> list:
    names = list(dict.fromkeys(names))
    known = [m for m in METHOD_ORDER if m in names]
    return known + [m for m in names if m not in known]


def show(name: str) -> str:
    return tex(DISPLAY.get(name, name))


def tabular(colspec: str, header: list, rows: list, midrules: tuple = ()) -> str:
    out = [rf"\begin{{tabular}}{{{colspec}}}", r"\toprule", " & ".join(header) + r" \\", r"\midrule"]
    for i, r in enumerate(rows):
        if i in midrules:
            out.append(r"\midrule")
        out.append(" & ".join(r) + r" \\")
    out += [r"\bottomrule", r"\end{tabular}", ""]
    return "\n".join(out)


def find(root: Path, rel: str) -> Path | None:
    for base in (root, root / "server"):
        if (base / rel).exists():
            return base / rel
    return None


# ---------------------------------------------------------------- E1

def e1_main(src: Path, cfg: dict, eta: float) -> dict:
    """One table per scenario: method rows; ATT and AQL median [IQR]; deadlock and unserved
    episodes out of n; HAPLight-RL's median relative ATT improvement over the row's method with
    its BCa CI, marked when Holm p < alpha (dagger) and when it also reaches the MPE (*)."""
    lv = pd.read_csv(src / "e01_levels.csv")
    sf = pd.read_csv(src / "e01_safety.csv")
    ts = pd.read_csv(src / "e01_tests.csv")
    alpha = float(cfg["evaluation"]["alpha"])
    mpe = float(cfg["evaluation"]["mpe_att_relative"])
    tables = {}
    for sc in sorted(lv["scenario"].unique()):
        L = lv[(lv.scenario == sc) & (lv.eta == eta)].set_index("method")
        S = sf[(sf.scenario == sc) & (sf.eta == eta)].set_index("method")
        T = ts[(ts.scenario == sc) & (ts.eta == eta) & (ts.metric == "att")].set_index("comparator")
        if L.empty:
            continue
        rows, ours_at = [], None
        for m in order_methods(L.index):
            l = L.loc[m]
            att = f"{num(l.att_median)} [{num(l.att_q25)}, {num(l.att_q75)}]"
            aql = f"{num(l.aql_median)} [{num(l.aql_q25)}, {num(l.aql_q75)}]"
            dl = f"{int(S.loc[m, 'deadlock'])}/{int(S.loc[m, 'n'])}" if m in S.index else "--"
            un = f"{int(S.loc[m, 'unserved'])}/{int(S.loc[m, 'n'])}" if m in S.index else "--"
            if m in T.index:
                t = T.loc[m]
                mark = ""
                if t.p_holm < alpha:
                    mark = r"$^{\dagger}$" + (r"$^{*}$" if t.median_rel >= mpe else "")
                imp = pct_ci(t.median_rel, t.ci_lo, t.ci_hi) + mark
            else:
                imp = "--"
            if m == OURS:
                ours_at = len(rows)
            rows.append([show(m) if m != OURS else rf"\textbf{{{show(m)}}}", att, aql, dl, un, imp])
        header = ["Method", "ATT (s)", "AQL (veh)", "Deadlock", "Unserved", r"$\Delta$ATT (\%)"]
        mids = (ours_at,) if ours_at else ()
        tables[f"e1_main_{sc}_eta{str(eta).replace('.', '')}"] = tabular("lccccc", header, rows, mids)
    return tables


def e1_hypotheses(src: Path, cfg: dict) -> dict:
    """H2a / H2b / H2c verdicts per scenario and metric at eta 0.6."""
    ts = pd.read_csv(src / "e01_tests.csv")
    ts = ts[(ts.eta == 0.6) & ts.hypothesis.fillna("").ne("")]
    rows = []
    for _, t in ts.sort_values(["scenario", "metric", "hypothesis", "comparator"]).iterrows():
        rows.append([SCENARIO_NAME.get(t.scenario, t.scenario), t.metric.upper(), t.hypothesis, show(t.comparator),
                     str(int(t.n_pairs)), pct_ci(t.median_rel, t.ci_lo, t.ci_hi), num(t.rank_biserial, 2),
                     f"{t.p_holm:.2g}", "yes" if bool(t.supported) else "no"])
    header = ["Scen.", "Metric", "Hyp.", "Comparator", "$n$", r"Median rel.\ impr.\ (\%) [95\% CI]",
              "$r_{rb}$", "$p_{\\mathrm{Holm}}$", "Supported"]
    return {"e1_hypotheses": tabular("lllcccccc", header, rows)} if rows else {}


# ---------------------------------------------------------------- E6

def e6_budget(src: Path, cfg: dict) -> dict:
    """Error budget (prereg: pooled values as calibrate.py reports them, plus the per-seed mean
    with a t 95 % interval over the 5 seeds): each cell is "pooled (seed mean [CI])"."""
    b = pd.read_csv(src / "e06_budget.csv")
    q = {"eps_cal": r"$\varepsilon_{\mathrm{cal}}$", "nu": r"$\nu$", "total": r"$\varepsilon+\nu$"}
    rows = []
    for scheme in ("hcm", "area"):
        r = [{"hcm": "HCM", "area": "Area"}[scheme]]
        for k in q:
            x = b[(b.scheme == scheme) & (b.quantity == k)]
            r.append("--" if x.empty else
                     f"{num(x.pooled.iloc[0], 3)} ({num(x.seed_mean.iloc[0], 3)} "
                     f"[{num(x.ci_lo.iloc[0], 3)}, {num(x.ci_hi.iloc[0], 3)}])")
        rows.append(r)
    return {"e6_budget": tabular("lccc", ["Weights"] + list(q.values()), rows)}


def e6_control(src: Path, cfg: dict) -> dict:
    t = pd.read_csv(src / "e06_tests.csv")
    t = t[t.eta == 0.6]
    label = {"weights": "HCM vs area weights (area estimator)", "estimator": "Count vs area estimator (HCM weights)"}
    better = {"weights": ("HCM better", "area better"), "estimator": ("count better", "area better")}
    rows = []
    for c in ("weights", "estimator"):
        for _, r in t[t.contrast == c].sort_values("scenario").iterrows():
            rows.append([tex(label[c]), SCENARIO_NAME.get(r.scenario, r.scenario),
                         pct_ci(r.median_rel, r.ci_lo, r.ci_hi), f"{r.p_holm:.2g}",
                         tex({"first better": better[c][0], "second better": better[c][1]}.get(r.verdict, r.verdict))])
    header = ["Contrast", "Scen.", r"Median rel.\ ATT diff.\ (\%) [95\% CI]", "$p_{\\mathrm{Holm}}$", "Verdict"]
    return {"e6_control": tabular("llccl", header, rows, midrules=(3,) if len(rows) == 6 else ())}


# ---------------------------------------------------------------- G02

def g02_gate(src: Path, cfg: dict) -> dict:
    """Per map: r = median delay ratio to MaxPressure (-- when stranded), the reference ratio
    (published for MPLight and IPPO, 1.00 = must match MP otherwise) and the gate verdict."""
    g = pd.read_csv(src / "gate.csv")
    maps = list(dict.fromkeys(g["map"]))
    rows = []
    for m in order_methods(g["method"]):
        r = [show(m)]
        for mp in maps:
            x = g[(g.method == m) & (g["map"] == mp)]
            if x.empty:
                r += ["--", "--"]
                continue
            x = x.iloc[0]
            r += [f"{num(x.r, 2)} ({num(x.r_pub, 2)})", "pass" if bool(x.gate_pass) else "fail"]
        rows.append(r)
    header = ["Method"] + [h for mp in maps for h in (rf"{tex(mp)}: $r$ (ref.)", "Gate")]
    return {"g02_gate": tabular("l" + "cc" * len(maps), header, rows)}


# ---------------------------------------------------------------- E3

KERNEL_NAME = {"synthetic": "synthetic", "rtdetr": "RT-DETRv2-X", "yolo": "YOLOv11-X"}


def e3_slopes(src: Path, cfg: dict) -> dict:
    """H3: slope of relative ATT on eta, HAPLight-RL minus comparator (negative = RL degrades
    more slowly), crossed-bootstrap CI, Holm within (scenario, kernel); per metric file."""
    out = {}
    for metric in ("att", "att_ins"):
        f = src / f"e03_tests_{metric}.csv"
        if not f.exists():
            continue
        t = pd.read_csv(f)
        rows = []
        for (sc, k), g in t.groupby(["scenario", "kernel"], sort=False):
            for _, r in g.iterrows():
                holds = r.get("h3_holds")
                rows.append([SCENARIO_NAME.get(sc, sc), tex(KERNEL_NAME.get(k, k)), show(r.comparator),
                             f"{num(r.delta, 3)} [{num(r.ci_lo, 3)}, {num(r.ci_hi, 3)}]",
                             "--" if pd.isna(r.get("p_holm")) else f"{r.p_holm:.2g}",
                             "--" if pd.isna(holds) else ("yes" if bool(holds) else "no"),
                             tex(r.family_role)])
        header = ["Scen.", "Kernel", "Comparator", r"$\beta_{\mathrm{RL}}-\beta_c$ [95\% CI]",
                  "$p_{\\mathrm{Holm}}$", "H3", "Role"]
        out[f"e3_slopes_{metric}"] = tabular("lllcccl", header, rows)
    return out


# ---------------------------------------------------------------- E4

def e4_pooled(src: Path, cfg: dict) -> dict:
    """Deadlock pooled over the 9 stress cells per method, with the Wilson 95 % upper bound."""
    p = pd.read_csv(src / "e04_pooled.csv")
    rows = [[show(m), str(int(p.set_index("method").loc[m, "n"])), str(int(p.set_index("method").loc[m, "deadlock"])),
             pct(p.set_index("method").loc[m, "wilson_hi"], 2)] for m in order_methods(p["method"])]
    return {"e4_pooled": tabular("lccc", ["Method", "$n$", "Deadlocks", r"Wilson upper 95\% (\%)"], rows)}


def e4_cells(src: Path, cfg: dict) -> dict:
    """Per stress cell and method: deadlocks, unserved episodes, median ATT and AQL,
    mean spillback share and storage-barrier activation."""
    c = pd.read_csv(src / "e04_cells.csv")
    rows, mids = [], []
    for (sc, cond), g in c.groupby(["scenario", "condition"], sort=False):
        if rows:
            mids.append(len(rows))
        g = g.set_index("method")
        for i, m in enumerate(order_methods(g.index)):
            r = g.loc[m]
            rows.append([SCENARIO_NAME.get(sc, sc) if i == 0 else "", tex(cond) if i == 0 else "", show(m),
                         f"{int(r.deadlock)}/{int(r.n)}", f"{int(r.unserved)}/{int(r.n)}", num(r.att_median),
                         num(r.aql_median), pct(r.spillback_mean, 2), pct(r.barrier_engaged_mean, 2)])
    header = ["Scen.", "Cell", "Method", "Deadlock", "Unserved", "ATT (s)", "AQL", r"Spillback (\%)", r"Barrier (\%)"]
    return {"e4_cells": tabular("lllcccccc", header, rows, tuple(mids))}


# ---------------------------------------------------------------- E5 ablations

def e5a_ablations(src: Path, cfg: dict) -> dict:
    """Variant minus full method, relative (positive = removing the component made things
    worse); BCa CI; Holm over the variants per (eta, metric). Reading fixed in the prereg:
    contributes (+) when significant and >= MPE, hurts (-) when significant and negative."""
    a = pd.read_csv(src / "e05a_ablations.csv")
    mpe = {"att": float(cfg["evaluation"]["mpe_att_relative"]), "aql": float(cfg["evaluation"]["mpe_aql_relative"])}
    cols = [(e, m) for e in (0.6, 0.0) for m in ("att", "aql")]
    rows = []
    for v in dict.fromkeys(a["variant"]):
        r = [tex(v)]
        for e, m in cols:
            x = a[(a.variant == v) & (a.eta == e) & (a.metric == m)]
            if x.empty:
                r.append("--")
                continue
            x = x.iloc[0]
            mark = ""
            if bool(x.significant):
                mark = "$^{+}$" if x.median_rel >= mpe[m] else ("$^{-}$" if x.median_rel < 0 else "")
            r.append(pct_ci(x.median_rel, x.ci_lo, x.ci_hi) + mark)
        rows.append(r)
    header = ["Variant"] + [rf"{m.upper()}, $\eta={e:g}$ (\%)" for e, m in cols]
    return {"e5a_ablations": tabular("lcccc", header, rows)}


# ---------------------------------------------------------------- E7

def e7_penalty(src: Path, cfg: dict) -> dict:
    """Two-wheeler penalty ratio P (relative AWT change of two-wheelers over all vehicles),
    Bonferroni-level BCa CI; penalty when the CI is above 1 + MPE."""
    t = pd.read_csv(src / "e07_primary.csv")
    rows = []
    for _, r in t.sort_values(["scenario", "eta", "method", "comparator"], ascending=[True, False, True, True]).iterrows():
        rows.append([SCENARIO_NAME.get(r.scenario, r.scenario), f"{r.eta:g}", show(r.method), show(r.comparator),
                     f"{num(r.median_P, 3)} [{num(r.ci_lo, 3)}, {num(r.ci_hi, 3)}]", tex(r.verdict)])
    header = ["Scen.", r"$\eta$", "Method", "vs", r"$P$ [CI]", "Verdict"]
    return {"e7_penalty": tabular("llllcl", header, rows)}


# ---------------------------------------------------------------- E8

E8_LABEL = {"equiv_m20": r"2W weight $\times$0.8", "equiv_p20": r"2W weight $\times$1.2",
            "comp_2w42": "2W share $-$10 pp", "comp_2w82": "2W share +10 pp",
            "comp_uvh26": "UVH-26 mix (vs uniform)", "dt10": r"$\Delta t$ = 10 s"}


def e8_sensitivity(src: Path, cfg: dict) -> dict:
    """Primary metric: HAPLight-RL's improvement over each comparator under the perturbed
    condition, and the change from its reference with the verdict (robust inside +-MPE)."""
    t = pd.read_csv(src / "e08_tests.csv")
    t = t[t.primary.astype(bool)]
    rows, mids = [], []
    for sc, g in t.groupby("scenario", sort=True):
        if rows:
            mids.append(len(rows))
        for _, r in g.iterrows():
            rows.append([SCENARIO_NAME.get(sc, sc), E8_LABEL.get(r.condition, tex(r.condition)), show(r.comparator),
                         pct_ci(r.improvement, r.imp_lo, r.imp_hi), pct_ci(r.delta, r.delta_lo, r.delta_hi),
                         tex(r.verdict)])
    header = ["Scen.", "Condition", "vs", r"Improvement (\%)", r"$\Delta$ vs reference (pp)", "Verdict"]
    return {"e8_sensitivity": tabular("lllccl", header, rows, tuple(mids))}


# ---------------------------------------------------------------- E9

def e9_transfer(src: Path, cfg: dict) -> dict:
    """Part A: zero-shot on S3 vs GreedyHAP (H7) and the retained fraction of the in-domain
    gain (undefined when the in-domain gain's CI is not above 0)."""
    t = pd.read_csv(src / "e09_a_tests.csv")
    f = pd.read_csv(src / "e09_a_retained.csv").set_index(["source", "eta"])
    rows = []
    for _, r in t.sort_values(["eta", "source"], ascending=[False, True]).iterrows():
        x = f.loc[(r.source, r.eta)] if (r.source, r.eta) in f.index else None
        ret = "--" if x is None or not bool(x.defined) else f"{num(x.F, 2)} [{num(x.F_lo, 2)}, {num(x.F_hi, 2)}]"
        rows.append([SCENARIO_NAME.get(r.source, r.source) + r"$\to$S3", f"{r.eta:g}", str(int(r.n_pairs)),
                     pct_ci(r.median_rel, r.ci_lo, r.ci_hi), f"{r.p_holm:.2g}", "yes" if bool(r.supported) else "no", ret])
    header = ["Transfer", r"$\eta$", "$n$", r"vs GreedyHAP (\%)", "$p_{\\mathrm{Holm}}$", "H7", "Retained $F$"]
    out = {"e9_transfer": tabular("llccccc", header, rows)}
    b = src / "e09_b_tests.csv"
    if b.exists():
        bt = pd.read_csv(b)
        rows = [[SCENARIO_NAME.get(r.scenario, r.scenario), tex(r.cell), str(int(r.n_pairs)),
                 pct_ci(r.median_rel, r.ci_lo, r.ci_hi), f"{r.p_holm:.2g}", "yes" if bool(r.retains_sign) else "no"]
                for _, r in bt.iterrows()]
        out["e9_unseen_demand"] = tabular("llcccc", ["Scen.", "Demand", "$n$", r"vs GreedyHAP (\%)",
                                                     "$p_{\\mathrm{Holm}}$", "Sign kept"], rows)
    return out


# ---------------------------------------------------------------- driver

BUILDERS = [  # (candidate folders, required files, builder)
    (["E01/analysis"], ["e01_levels.csv", "e01_safety.csv", "e01_tests.csv"],
     lambda s, c: {**e1_main(s, c, 0.6), **e1_main(s, c, 0.0), **e1_hypotheses(s, c)}),
    (["E03/analysis"], ["e03_tests_att.csv"], e3_slopes),
    (["E04/analysis"], ["e04_pooled.csv"], e4_pooled),
    (["E04/analysis"], ["e04_cells.csv"], e4_cells),
    (["E05A/analysis", "analysis_e05a", "E01/analysis_e05a"], ["e05a_ablations.csv"], e5a_ablations),
    (["E06/analysis"], ["e06_budget.csv"], e6_budget),
    (["E06/analysis"], ["e06_tests.csv"], e6_control),
    (["E07/analysis", "analysis_e07", "E01/analysis_e07"], ["e07_primary.csv"], e7_penalty),
    (["E08/analysis"], ["e08_tests.csv"], e8_sensitivity),
    (["E09/analysis"], ["e09_a_tests.csv", "e09_a_retained.csv"], e9_transfer),
    (["G02/gate"], ["gate.csv"], g02_gate),
]


def build(root: Path, out: Path, cfg: dict) -> tuple[list, list]:
    out.mkdir(parents=True, exist_ok=True)
    written, skipped = [], []
    for rels, needs, fn in BUILDERS:
        src = next((p for p in (find(root, r) for r in rels) if p and all((p / n).exists() for n in needs)), None)
        if src is None:
            skipped.append(f"{rels[0]}: {', '.join(needs)}")
            continue
        rel = src.relative_to(root).as_posix()
        for name, body in fn(src, cfg).items():
            (out / f"{name}.tex").write_text(f"% generated by scripts/report.py from {rel}; do not edit\n" + body,
                                             encoding="utf-8", newline="\n")
            written.append(name)
    return written, skipped


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=Path("D:/haplight-data/runs"))
    ap.add_argument("--out", type=Path, default=ROOT / "results" / "paper_tables")
    args = ap.parse_args()
    cfg = load_config(str(ROOT / "configs" / "default.yaml"))
    written, skipped = build(args.root, args.out, cfg)
    print(f"wrote {len(written)} tables to {args.out}: {', '.join(written) or '-'}")
    for s in skipped:
        print(f"skipped (inputs missing) {s}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
