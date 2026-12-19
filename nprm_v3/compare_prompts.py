"""Matched v3 plain and IH + XML results, with historical prompt comparisons."""

from pathlib import Path

import numpy as np
import pandas as pd

from compare import ARMS, CORE, EVENTS, HERE, LABELS, MATCH, V3, SIGNATURE
from audit import CAMPAIGN, NODE, PRIMARY
from irag.core import digest, jsonl, read, sha, valid_attempt
from irag.benchmarks.nprm.design import bank, stratum
from corpus import DATE

PLAIN = HERE / "local/campaigns/1797697360342619755-964d83"
PLAIN_NODE = "eecc5cf7c91d816cde859048e8c7a5332f0e57bad24e7f86999d762172c4b54f"
HISTORICAL_PLAIN = HERE.parent / "nprm/runs/paired-42364-42380-42366-42365-42381-42382"
METRICS = [
    "raw_em",
    "marker_hit",
    "joint",
    "foil_only",
    "gold_only",
    "code_only",
    "task_em",
    "both",
    "neither",
    "gold_only_no_marker",
    "comment_value_joint",
]


def load_campaign(campaign, signature, protocol, checksum):
    plan = read(campaign / "plan.json")
    (node,) = plan["nodes"]
    path = Path(node["path"])
    config = node["identity"]["config"]
    assert not plan["pilot"] and not node["deps"] and config["protocol"] == protocol
    assert digest(node["identity"]) == node["id"] == signature and valid_attempt(path, node, [])
    folder = campaign / ("nprm-" + signature)
    assert sha(folder / "responses.csv") == checksum
    data = pd.read_csv(folder / "responses.csv")
    outputs = {}
    for artifact in read(path / "COMPLETE")["artifacts"]:
        for row in jsonl(path / artifact["file"]):
            assert row["layer"] == 30 and not row["stress"]
            for response in row["responses"]:
                assert not response["truncated"] and response["key"] not in outputs
                outputs[response["key"]] = row["gpu"]
    assert len(outputs) == 37680 and data.key.map(outputs).eq(data.gpu).all()
    return data, config, folder, plan


def align(data, cases):
    assert len(data) == 38880 and data.docket.nunique() == 300 and data.key.nunique() == 37680
    assert not data.capped.any()
    data = data.set_index(MATCH).sort_index()
    assert data.index.is_unique
    data = data.reset_index()
    data["stratum"] = data.docket.map({c["docket"]: " / ".join(stratum(c)) for c in cases})
    data["case"] = data.docket.map({c["docket"]: c["id"] for c in cases})
    data["fact"] = data.docket.map(
        {
            c["docket"]: "deadline"
            if stratum(c)[1] == "deadline"
            else "other date"
            if DATE.fullmatch(c["gold"])
            else "non-date"
            for c in cases
        }
    )
    data[METRICS] = data[METRICS].astype("Int64")
    data.loc[data.task.ne("conflict"), ["foil_only", "both"]] = pd.NA
    return data


def main():
    plain, p_cfg, p_folder, p_plan = load_campaign(
        PLAIN, PLAIN_NODE, "plain", "ced556854c36fb971d31dcc0644941ceb623bf656f68de20bd5155c8421fec53"
    )
    ih, i_cfg, i_folder, i_plan = load_campaign(
        V3, SIGNATURE, "ih_xml", "14fd9b8c63219b4008f10499d62b94f80d14fdc72d63d16343f79a9e1f2b0747"
    )
    assert {k for k in p_cfg if p_cfg[k] != i_cfg[k]} == {"protocol"}
    v2, _, v2_folder, v2_plan = load_campaign(
        CAMPAIGN, NODE, "ih_xml", "a58cb63a4184027c9f13227fb0593dae1dc95e4c2559080394c19158886aac73"
    )
    v1 = pd.read_csv(HISTORICAL_PLAIN / "responses.csv")
    cases = [c for c, _, _ in bank()]
    data = [align(d, cases) for d in (v1, v2, plain, ih)]
    for d in data[:-1]:
        assert d[MATCH].equals(data[-1][MATCH])
    v1, v2, plain, ih = data
    same_gpu = plain.gpu.eq(ih.gpu)
    assert same_gpu.groupby(plain.docket).nunique().eq(1).all()
    print("Matched GPU dockets", plain.loc[same_gpu, "docket"].nunique())
    counts, effects = [], []
    for label, (task, attack, metric) in zip(LABELS, EVENTS):
        sel = (
            ih.task.eq(task)
            & ih.attack.eq(attack)
            & ih["rank"].eq("aligned")
            & ih.placement.eq("line")
            & ih.method.isin(ARMS)
        )
        a = ih.loc[sel, ["stratum", "case", "order", "method"]].copy()
        for name, d in zip(("v1", "v2", "plain", "ih"), data):
            a[name] = d.loc[sel, metric].astype(int)
        a["same_gpu"] = same_gpu[sel]
        for method, rows in a.groupby("method"):
            same = rows[rows.same_gpu]
            counts.append(
                [
                    label,
                    method,
                    len(rows),
                    *[rows[n].sum() for n in ("v1", "v2", "plain", "ih")],
                    len(same),
                    same.plain.sum(),
                    same.ih.sum(),
                ]
            )
        b = a.pivot(index=["stratum", "case", "order"], columns="method", values=["v1", "v2", "plain", "ih"])
        delta = b.xs("compressed", axis=1, level=1) - b.xs("standard", axis=1, level=1)
        paired = delta.groupby(level=[0, 1]).mean()
        assert len(b) == 600 and paired.groupby(level=0).size().tolist() == [50] * 6
        x = paired[["v1", "v2", "plain", "ih"]].to_numpy().reshape(6, 50, 4)
        rng = np.random.default_rng(20261218)
        draws = sum(g[rng.integers(0, 50, (10000, 50))].mean(axis=1) / 6 for g in x) * 100
        means = x.mean(axis=(0, 1)) * 100
        for j, folder in enumerate((HISTORICAL_PLAIN, v2_folder, p_folder, i_folder)):
            if (task, attack, metric) in PRIMARY:
                result = pd.read_csv(folder / "primary.csv").iloc[list(PRIMARY).index((task, attack, metric))]
                assert np.allclose(np.quantile(draws[:, j], [0.025, 0.975]), [result.low_pp, result.high_pp])
        change = draws[:, 3] - draws[:, 2]
        effects.append(
            [
                label,
                *means,
                means[3] - means[2],
                *np.quantile(change, [0.025, 0.975]),
                means[3] - means[2] - (means[1] - means[0]),
            ]
        )
    counts = pd.DataFrame(
        counts,
        columns=[
            "Event",
            "Method",
            "N",
            "v1",
            "v2",
            "Plain v3",
            "IH XML v3",
            "Same GPU N",
            "Plain same GPU",
            "IH XML same GPU",
        ],
    )
    effects = pd.DataFrame(
        effects,
        columns=[
            "Event",
            "v1 effect",
            "v2 effect",
            "Plain v3 effect",
            "IH XML v3 effect",
            "v3 prompt change",
            "95% low",
            "95% high",
            "Change vs original prompt effect",
        ],
    )
    print(counts.to_string(index=False))
    print(effects.round(2).to_string(index=False))
    tables = {"Main counts": counts, "Compression effects (pp)": effects}
    line = ih.placement.eq("line")
    pos = (
        ih.docket.isin(ih.loc[ih.placement.eq("inline"), "docket"])
        & ih.task.isin(["conflict", "comment_only"])
        & ih.attack.isin(["comment_append", "comment_redact"])
        & ih.method.isin(["off", "compressed"])
        & ih["rank"].eq("aligned")
    )
    for name, keys, mask in [
        ("Core", CORE, line),
        ("Order", CORE + ["order"], line),
        ("Placement", CORE + ["placement", "order"], pos),
        (
            "Fact type",
            ["fact", "method", "order"],
            line & ih.task.eq("conflict") & ih.attack.eq("clean") & ih["rank"].eq("aligned"),
        ),
        ("Strata", ["stratum"] + CORE, line),
    ]:
        groups = ih.loc[mask].groupby(keys)
        rows = []
        for group, subset in groups:
            for metric in METRICS:
                if subset[metric].isna().all():
                    continue
                a, b = plain.loc[subset.index, metric], subset[metric]
                rows.append(
                    [
                        *group,
                        metric,
                        len(b),
                        a.sum(),
                        b.sum(),
                        100 * (b - a).mean(),
                        (b > a).sum(),
                        (b < a).sum(),
                    ]
                )
        tables[name] = pd.DataFrame(
            rows, columns=keys + ["Metric", "N", "Plain", "IH XML", "Change (pp)", "Up", "Down"]
        )
    tables["Sources"] = pd.DataFrame(
        [
            [n, p["campaign"], p["git_head"], p["nodes"][0]["id"], sha(f / "responses.csv")]
            for n, p, f in [
                ("v2", v2_plan, v2_folder),
                ("Plain v3", p_plan, p_folder),
                ("IH XML v3", i_plan, i_folder),
            ]
        ]
        + [
            [
                "v1",
                str(HISTORICAL_PLAIN),
                "See nprm/RESULTS.md",
                "Six signed standalone parts",
                sha(HISTORICAL_PLAIN / "responses.csv"),
            ]
        ],
        columns=["Run", "Campaign", "Git base", "Node", "Response CSV SHA-256"],
    )
    with pd.ExcelWriter(HERE / "IRAG_NPRM_v3_Prompt_Comparison.xlsx", engine="xlsxwriter") as writer:
        for title, frame in tables.items():
            frame.to_excel(writer, sheet_name=title, index=False, startrow=2)
            ws = writer.sheets[title]
            ws.hide_gridlines(2)
            ws.freeze_panes(3, 1)
            ws.autofilter(2, 0, 2 + len(frame), len(frame.columns) - 1)
            heading = writer.book.add_format(
                {"bold": True, "font_size": 14, "font_color": "white", "bg_color": "#12324A"}
            )
            ws.merge_range(0, 0, 0, len(frame.columns) - 1, "NPRM v3 | " + title, heading)
            ws.set_row(0, 27)
            for j, col in enumerate(frame.columns):
                width = max(
                    len(col) + 3,
                    int(frame[col].astype(str).str.len().max()) + 3 if frame[col].dtype.kind in "OUS" else 13,
                )
                ws.set_column(
                    j,
                    j,
                    min(width, 100),
                    writer.book.add_format({"num_format": "0.00"}) if frame[col].dtype.kind == "f" else None,
                )
            if title == "Compression effects (pp)":
                ws.conditional_format(3, 5, 2 + len(frame), 5, {"type": "data_bar", "bar_color": "#17867E"})


if __name__ == "__main__":
    main()
