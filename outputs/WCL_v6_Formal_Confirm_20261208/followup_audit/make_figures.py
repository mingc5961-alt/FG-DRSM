"""Render IEEE-width figures from the formal CSV tables only."""

from pathlib import Path
import numpy as np
import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import NullLocator
import pandas as pd

D = Path(__file__).resolve().parents[1]
OUT = D / "figures_ieee"
PS, BLIND, STRAT, NAT, OLD = (
    "KF-PS-Centered",
    "KF-Base-Blind",
    "KF-Base-Strat",
    "KF_plan_width_natural",
    "Old-PS",
)
arms = [PS, BLIND, STRAT, NAT, OLD]
names = ["KF-PS-Centered", "KF-Base-Blind", "KF-Base-Strat", "Natural KF", "Old-PS"]
colors = ["#006093", "#D55E00", "#00836B", "#845394", "#51565D"]
symbols = ["o", "s", "^", "D", "v"]
lines = ["-", "--", "-.", ":", (0, (4, 2, 1, 2))]
scenes = ["R16", "M8"]
mpl.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 8,
        "axes.labelsize": 8.5,
        "axes.titlesize": 9,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 8,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.linewidth": 0.65,
        "xtick.major.width": 0.65,
        "ytick.major.width": 0.65,
        "xtick.major.size": 3,
        "ytick.major.size": 3,
        "hatch.linewidth": 0.55,
    }
)


def read(folder, name):
    return pd.read_csv(D / folder / (name + ".csv"))


def grid(ax):
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#d7dadd", lw=0.45)


def save(fig, name):
    fig.savefig(OUT / (name + ".pdf"), metadata={"CreationDate": None})
    fig.savefig(OUT / (name + ".png"), dpi=300)
    plt.close(fig)


def hull(z):
    # Same nondominance tolerance and upper-envelope rule as analyze.frontier.
    h = []
    best = -np.inf
    for x, y in sorted(zip(z.risk_pct, z.net_mbps), key=lambda p: (p[0], -p[1])):
        if y <= best + 1e-12:
            continue
        best = y
        while len(h) >= 2:
            a, b = h[-2:]
            if (b[1] - a[1]) * (x - b[0]) > (y - b[1]) * (b[0] - a[0]) + 1e-12:
                break
            h.pop()
        h.append((x, y))
    return np.array(h).T


def pareto():
    z = read("module1_closed_loop", "grid_points").query("group=='all'")
    delta = read("module1_closed_loop", "equal_risk").query("group=='all'")
    fig, axes = plt.subplots(1, 2, figsize=(7.16, 3.40), sharey=True)
    fig.subplots_adjust(left=0.085, right=0.98, bottom=0.19, top=0.78, wspace=0.13)
    handles = []
    for k, (ax, g) in enumerate(zip(axes, scenes)):
        for i, arm in enumerate(arms):
            part = z[(z.scene == g) & (z.arm == arm)]
            x, y = hull(part)
            archived = delta[(delta.scene == g) & (delta.method == arm)].sort_values("target_pct")
            np.testing.assert_allclose(
                np.interp(archived.target_pct, x, y), archived.estimate, rtol=0, atol=1e-7
            )
            # Interpolate in physical risk before applying a nonlinear axis transform.
            xx = np.unique(np.r_[np.linspace(x.min(), min(10, x.max()), 800), x])
            (h,) = ax.plot(
                xx,
                np.interp(xx, x, y),
                color=colors[i],
                ls=lines[i],
                lw=1.25,
                marker=None,
                label=names[i],
            )
            ax.plot(x, y, ls="none", color=colors[i], marker=symbols[i], ms=3)
            if k == 0:
                handles.append(
                    Line2D(
                        [],
                        [],
                        color=colors[i],
                        ls=lines[i],
                        marker=symbols[i],
                        ms=3,
                        lw=1.2,
                        label=names[i],
                    )
                )
        for t in [1, 1.5]:
            ax.axvline(t, color="#858585", ls="--", lw=0.65, zorder=0)
        point = z[(z.scene == g) & (z.policy == "old-KF-PS-Centered-0.05-1-mixed")].iloc[0]
        ax.scatter(
            point.risk_pct,
            point.net_mbps,
            marker="*",
            s=75,
            facecolor="#F4C454",
            edgecolor="#252525",
            lw=0.65,
            zorder=5,
        )
        ax.set_xscale("symlog", linthresh=1, linscale=0.85)
        ax.set_xlim(0, 10)
        ax.set_xticks([0, 0.5, 1, 1.5, 3, 5, 10], ["0", "0.5", "1", "1.5", "3", "5", "10"])
        ax.xaxis.set_minor_locator(NullLocator())
        ax.set_title(f"({'ab'[k]})  {g}", loc="left", fontweight="bold")
        ax.set_xlabel("Empirical Beam-Exceedance Risk (%)")
        grid(ax)
        ds = delta[delta.scene == g].set_index(["method", "target_pct"])
        msg = "Gain at 1% / 1.5% (Mbps)\n" + "\n".join(
            f"vs. {label}:  "
            + " / ".join(f"{ds.loc[(arm,t),'main_minus_estimate']:+.1f}" for t in [1, 1.5])
            for arm, label in [(BLIND, "Blind"), (NAT, "Natural KF")]
        )
        ax.text(
            0.97,
            0.045,
            msg,
            ha="right",
            va="bottom",
            transform=ax.transAxes,
            fontsize=8,
            linespacing=1.25,
            bbox=dict(facecolor="white", edgecolor="#b4b4b4", linewidth=0.5, pad=2.5),
        )
    axes[0].set_ylabel("Net Goodput (Mbps)")
    handles.append(
        Line2D(
            [],
            [],
            marker="*",
            ms=8,
            mec="#252525",
            mfc="#F4C454",
            ls="none",
            label="Centered, nominal 5%",
        )
    )
    fig.legend(handles=handles, loc="upper center", ncol=3, frameon=False, columnspacing=1.2)
    save(fig, "fig1_849_pareto")


def sparse():
    z = (
        read("module1_closed_loop", "sparse")
        .query("group=='all'")
        .set_index(["scene", "arm", "calibration"])
    )
    policies = [(PS, "mixed"), (PS, "strict_dense"), (BLIND, "mixed"), (NAT, "mixed")]
    labels = ["Centered\nmixed", "Centered\nstrict dense", "Blind\nmixed", "Natural\nKF"]
    fig, ax = plt.subplots(1, 2, figsize=(7.16, 3.42))
    fig.subplots_adjust(left=0.077, right=0.984, bottom=0.18, top=0.80, wspace=0.28)
    x = np.arange(4)
    for i, g in enumerate(scenes):
        data = z.loc[[(g, a, c) for a, c in policies]]
        at = x + (i - 0.5) * 0.4
        opts = dict(
            width=0.38,
            color=[colors[0], "#F1B568"][i],
            edgecolor="#2f3540",
            lw=0.55,
            hatch=["", "//"][i],
            label=g,
        )
        risk_bars = ax[0].bar(at, data.risk_pct, **opts)
        ax[0].bar_label(risk_bars, fmt="%.2f", padding=2, fontsize=8,
                        bbox=dict(facecolor="white", edgecolor="none", pad=0.1))
        ax[1].bar(at, data.net_mbps, **opts)
        for j, (_, r) in enumerate(data.iterrows()):
            # Natural width has no conformal rank / calibrated-geometry attribution.
            lab = (
                "n/a"
                if policies[j][0] == NAT
                else f"{100*r.rank_collapse/r.receipts:.1f} / {r.geometric_20ms_pct:.2f}"
            )
            ax[1].annotate(
                lab,
                (at[j], r.net_mbps),
                xytext=(0, 3),
                textcoords="offset points",
                rotation=90,
                ha="center",
                va="bottom",
                fontsize=8,
            )
    for a in ax:
        a.set_xticks(x, labels)
        grid(a)
    ax[0].axhline(5, color="#B62030", ls="--", lw=1, label="5% threshold")
    ax[0].set(ylabel="Empirical exceedance (%)", ylim=(0, 21))
    ax[1].set(ylabel="Net goodput (Mbps)", ylim=(0, 435))
    ax[0].set_title("(a)  Beam-exceedance risk", loc="left", fontweight="bold")
    ax[1].set_title("(b)  Goodput and zero issuance", loc="left", fontweight="bold")
    h, l = ax[0].get_legend_handles_labels()
    fig.legend(
        h,
        l,
        loc="upper left",
        bbox_to_anchor=(0.06, 0.997),
        ncol=3,
        frameon=False,
        handlelength=1.25,
        columnspacing=1.0,
    )
    fig.text(0.55, 0.944, "Bar labels: rank / 20-ms rejection (%)", fontsize=8)
    save(fig, "fig2_433_sparse_safety")


def turn():
    z = read("module2_fixed_prefix", "center_metrics").query("group=='all' and horizon==3")
    fig, aa = plt.subplots(2, 2, figsize=(7.16, 4.05), sharex=True, sharey="row")
    fig.subplots_adjust(left=0.085, right=0.98, bottom=0.14, top=0.84, wspace=0.13, hspace=0.20)
    x = np.arange(3)
    bins = ["straight", "moderate", "strong"]
    labels = ["Straight\n<20.3°", "Moderate\n20.3–59.3°", "Strong\n>59.3°"]
    for col, g in enumerate(scenes):
        for i, (arm, label) in enumerate(
            [
                ("CV-KF", "CV-KF"),
                ("IMM no memory", "IMM (No-Memory)"),
                ("IMM dual", "IMM (Dual-Memory)"),
            ]
        ):
            p = z[(z.scene == g) & (z.method == arm)].set_index("bend").loc[bins]
            for row, metric in enumerate(["rmse_m", "hit_pct"]):
                aa[row, col].plot(
                    x,
                    p[metric],
                    marker=symbols[i],
                    ls=lines[i],
                    color=[colors[4], colors[1], colors[0]][i],
                    ms=4,
                    lw=1.3,
                    label=label,
                )
        a = aa[1, col]
        vals = z[(z.scene == g) & (z.bend == "strong")].set_index("method").hit_pct
        gain = vals["IMM dual"] - vals["IMM no memory"]
        a.annotate(
            "",
            xy=(2.07, vals["IMM dual"]),
            xytext=(2.07, vals["IMM no memory"]),
            arrowprops=dict(arrowstyle="<->", color=colors[0], linewidth=0.8),
        )
        a.text(
            2.10,
            (vals["IMM dual"] + vals["IMM no memory"]) / 2,
            f"+{gain:.1f}\npp",
            va="center",
            fontsize=8,
            color=colors[0],
        )
        a.set_xlim(-0.12, 2.54)
        a.set_xticks(x, labels)
        a.set_ylim(30, 100)
        aa[0, col].set_title(f"({'ab'[col]})  {g}", loc="left", fontweight="bold")
        for ax in aa[:, col]:
            grid(ax)
    aa[0, 0].set_ylabel("3 s position RMSE (m)")
    aa[1, 0].set_ylabel("3 dB beam-hit rate (%)")
    fig.legend(*aa[0, 0].get_legend_handles_labels(), loc="upper center", ncol=3, frameon=False)
    save(fig, "fig3_turn_stratified")


def flights():
    z = (
        read("module3_real_flight", "equal_risk")
        .query("mode=='past_days_only'")
        .set_index(["subgroup", "target_pct", "method"])
    )
    day = read("module3_real_flight", "idf_day_pairs")
    nom = (
        read("module3_real_flight", "nominal")
        .query("metric=='delta_effective_s'")
        .set_index("subgroup")
    )
    fig, (ax, bx) = plt.subplots(
        1, 2, figsize=(7.16, 3.72), gridspec_kw={"width_ratios": [1.12, 1]}
    )
    fig.subplots_adjust(left=0.075, right=0.982, bottom=0.27, top=0.79, wspace=0.28)
    groups = ["original59", "new_task", "manual", "all"]
    x = np.arange(4)
    for i, a in enumerate(arms):
        r = z.loc[[(g, 5 if g == "manual" else 1.5, a) for g in groups]]
        y = r.estimate.to_numpy()
        at = x + (i - 2) * 0.165
        ax.bar(
            at,
            y,
            width=0.159,
            color=colors[i],
            label=names[i],
            hatch=["", "//", "..", "xx", "--"][i],
            edgecolor="#333333",
            linewidth=0.35,
        )
        ax.errorbar(
            at,
            y,
            yerr=np.array([y - r.lo95, r.hi95 - y]),
            fmt="none",
            ecolor="#212121",
            capsize=1.5,
            elinewidth=0.7,
            capthick=0.7,
        )
    ax.set_xticks(x, ["Original\n59", "New task\n111", "Manual\n11", "All\n181"])
    ax.set(ylabel="Effective geometric lifetime (s)", ylim=(0, 1.52))
    ax.set_title("(a)  AMOVFLY · past days only", loc="left", fontweight="bold")
    grid(ax)
    ax.text(0.02, 0.97, "17 days · 1.5% risk (manual: 5%)", transform=ax.transAxes, va="top")
    for i, (group, label) in enumerate([("cohort", "8 logs"), ("eligible_logs", "18 logs")]):
        p = day[day.subgroup == group].sort_values("day")
        r = nom.loc[group]
        at = np.arange(8) + (i - 0.5) * 0.24
        col = [colors[0], colors[1]][i]
        bx.axhspan(r.lo95, r.hi95, color=col, alpha=0.13, lw=0)
        bx.axhline(r.estimate, color=col, ls=lines[i], lw=0.85)
        bx.scatter(
            at,
            p.delta_effective_s,
            s=24,
            marker=symbols[i],
            c=col,
            edgecolor="white",
            lw=0.45,
            zorder=3,
            label=f"{label}: +{r.estimate:.3f} s",
        )
    bx.set_xticks(np.arange(8), [str(int(v[-2:])) for v in p.day])
    bx.set_xlabel("Acquisition day (April 2025)")
    bx.set(ylabel="Second-lap lifetime gain (s)", ylim=(0, 0.64), xlim=(-0.5, 7.5))
    grid(bx)
    bx.set_title("(b)  IDF_DS · Full minus No-local", loc="left", fontweight="bold")
    bx.text(0.03, 0.97, "8/8 days positive in both sets", va="top", transform=bx.transAxes)
    bx.legend(loc="lower left", frameon=False, handlelength=1, labelspacing=0.2)
    fig.legend(
        *ax.get_legend_handles_labels(),
        loc="upper center",
        ncol=5,
        columnspacing=0.85,
        handlelength=1.0,
        frameon=False,
    )
    fig.text(
        0.075,
        0.045,
        "Error bars and bands show day-bootstrap 95% CIs. Lines show equal-day means.",
        fontsize=8,
    )
    save(fig, "fig4_real_flight")


if __name__ == "__main__":
    for draw in (pareto, sparse, turn, flights):
        draw()
