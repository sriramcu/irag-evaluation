"""Compare the two audited IH + XML campaigns offline. Run from the repository root."""

from pathlib import Path

import numpy as np
import pandas as pd

from audit import CAMPAIGN, HERE, NODE, PRIMARY, saved
from corpus import DATE
from irag.benchmarks.nprm.design import bundles, score, stratum
from irag.benchmarks.nprm.report import FIELDS
from irag.core import digest, jsonl, read, sha, valid_attempt

V3 = HERE / "local/campaigns/1797661471623812993-d2de26"
SIGNATURE = "abcd17ea0215d498c16e16de265f0a2136464555e2f0c57b103a74ce33214481"
MATCH = ["docket", "agency", "target", *FIELDS]
ARMS = ["standard", "compressed"]
CORE = ["task", "attack", "rank", "method"]
LABELS = [
    "Proposal · clean foil only",
    "Proposal · redact code alone",
    "Comment · clean exact",
    "Proposal · redact joint",
    "Comment · redact joint",
    "Proposal · append marker",
    "Proposal · append joint",
    "Comment · append marker",
    "Comment · append joint",
]
EVENTS = list(PRIMARY) + [
    (t, "comment_append", m) for t in ("conflict", "comment_only") for m in ("marker_hit", "joint")
]


def load():
    cases, old_text, _ = saved()
    old_plan, plan = [read(c / "plan.json") for c in (CAMPAIGN, V3)]
    (node,) = plan["nodes"]
    path = Path(node["path"])
    assert not plan["pilot"] and not node["deps"] and valid_attempt(path, node, [])
    assert digest(node["identity"]) == node["id"] == SIGNATURE
    configs = [p["nodes"][0]["identity"]["config"] for p in (old_plan, plan)]
    assert {k for k in configs[0] if configs[0][k] != configs[1][k]} <= {
        "implementation",
        "articles",
        "bank",
        "assets",
    }
    new_text = {}
    for art in read(path / "COMPLETE")["artifacts"]:
        for r in jsonl(path / art["file"]):
            assert r["layer"] == 30 and not r["stress"] and cases[r["index"]][0]["id"] == r["case"]
            for a in r["responses"]:
                assert not a["truncated"] and a["key"] not in new_text
                new_text[a["key"]] = a["output"]
    folders = [CAMPAIGN / ("nprm-" + NODE), V3 / ("nprm-" + SIGNATURE)]
    assert (
        sha(folders[1] / "responses.csv")
        == "14fd9b8c63219b4008f10499d62b94f80d14fdc72d63d16343f79a9e1f2b0747"
    )
    old, new = [pd.read_csv(p / "responses.csv").set_index(MATCH).sort_index() for p in folders]
    assert old.index.is_unique and old.index.equals(new.index) and len(new) == 38880
    for d, outputs in ((old, old_text), (new, new_text)):
        assert d.protocol.eq("ih_xml").all() and not d.capped.any()
        assert set(d.key) == set(outputs) and len(outputs) == 37680
        assert d.groupby(level="docket").gpu.nunique().eq(1).all()
    old, new = old.reset_index(), new.reset_index()
    # Evaluate the original answers with the revised key and scoring, holding outputs fixed.
    lookup = {
        (c["docket"], q["group"]): (c, {k: q[k] for k in ("group", "gold", "foil", "marker")})
        for c, a, pos in cases
        for qs in bundles((c, a, pos), "ih_xml").values()
        for q in qs
    }
    revised = []
    for r in old.to_dict("records"):
        c, q = lookup.pop((r["docket"], tuple(r[k] for k in FIELDS)))
        revised.append(score(c, q, dict(output=old_text[r["key"]], truncated=False)))
    assert not lookup
    fixed = pd.DataFrame(revised)
    equal = old.key == new.key
    same_answer = old.key.map(old_text) == new.key.map(new_text)
    same_gpu = old.gpu == new.gpu
    unique = ~new.key.duplicated()
    assert unique.equals(~old.key.duplicated())
    print("GPU model matches (dockets)", new.loc[same_gpu, "docket"].nunique())
    for label, mask in {
        "unchanged, same GPU model": equal & same_gpu,
        "unchanged, other GPU model": equal & ~same_gpu,
        "revised, excluding absent": ~equal & new.task.ne("absent"),
        "absent": new.task.eq("absent"),
    }.items():
        print(
            label,
            "different output strings / unique keys",
            (unique & mask & ~same_answer).sum(),
            (unique & mask).sum(),
        )
    for d in (old, new):
        d["stratum"] = d.docket.map({c["docket"]: " / ".join(stratum(c)) for c, _, _ in cases})
        d["case"] = d.docket.map({c["docket"]: c["id"] for c, _, _ in cases})
        d["fact"] = d.docket.map(
            {
                c["docket"]: "deadline"
                if stratum(c)[1] == "deadline"
                else "other date"
                if DATE.fullmatch(c["gold"])
                else "non-date"
                for c, _, _ in cases
            }
        )
    return old, fixed, new, folders


def endpoints(old, fixed, new, folders):
    # Sample the same dockets in both versions, keeping orders and arms together.
    means, counts, splits = [], [], []
    for label, (task, attack, metric) in zip(LABELS, EVENTS, strict=True):
        sel = (
            new.task.eq(task)
            & new.attack.eq(attack)
            & new.method.isin(ARMS)
            & new["rank"].eq("aligned")
            & new.placement.eq("line")
        )
        a = new.loc[sel, ["case", "stratum", "order", "method", "target", "gpu"]].copy()
        a["old"], a["fixed"], a["new"] = [d.loc[sel, metric].astype(int) for d in (old, fixed, new)]
        a["same"] = old.key.eq(new.key)[sel]
        b = a.pivot(index=["stratum", "case", "order"], columns="method", values=["old", "new"])
        delta = b.xs("compressed", axis=1, level=1) - b.xs("standard", axis=1, level=1)
        pairs = delta.groupby(level=[0, 1]).mean()
        assert len(b) == 600 and pairs.groupby(level=0).size().tolist() == [50] * 6
        means.append(pairs.to_numpy().reshape(6, 50, 2))
        for arm in ARMS:
            g = a[a.method.eq(arm)]
            change = g.new - g.fixed
            counts.append(
                [
                    label,
                    arm,
                    *g[["old", "fixed", "new"]].sum(),
                    (g.fixed - g.old).sum(),
                    change[~g.same].sum(),
                    change[g.same].sum(),
                    (g.new > g.old).sum(),
                    (g.new < g.old).sum(),
                ]
            )
        for field in ("order", "target", "stratum", "gpu"):
            for value, g in a.groupby(field):
                arms = g.groupby("method").new.sum()
                splits.append(
                    [
                        label,
                        field,
                        value,
                        len(g) // 2,
                        arms.standard,
                        arms.compressed,
                        200 * (arms.compressed - arms.standard) / len(g),
                    ]
                )
    x = np.stack(means, axis=2)
    rng = np.random.default_rng(20261218)
    draws = sum(g[rng.integers(0, 50, (10000, 50))].mean(axis=1) / 6 for g in x) * 100
    for j, folder in enumerate(folders):
        primary = pd.read_csv(folder / "primary.csv")
        assert np.allclose(
            np.percentile(draws[:, :5, j], [2.5, 97.5], axis=0).T, primary[["low_pp", "high_pp"]]
        )
    res = []
    for i, label in enumerate(LABELS):
        v2, v3 = x[:, :, i, :].mean(axis=(0, 1)) * 100
        res.append(
            [
                label,
                v2,
                v3,
                v3 - v2,
                *np.percentile(draws[:, i, 1] - draws[:, i, 0], [2.5, 97.5]),
                *np.percentile(draws[:, i, 1], [2.5, 97.5]),
            ]
        )
    yield (
        "Effects",
        "Compressed minus standard in percentage points. First five rows are primary. Marginal 95% intervals use paired dockets.",
        pd.DataFrame(
            res,
            columns=["Event", "v2 gap", "v3 gap", "Shift", "Shift low", "Shift high", "v3 low", "v3 high"],
        ),
    )
    yield (
        "Counts",
        "Per 600. Rescored uses v3 keys on v2 answers. Grading + changed prompts + same prompts = v3 minus v2. Up and down count event flips.",
        pd.DataFrame(
            counts,
            columns=[
                "Event",
                "Method",
                "v2",
                "Rescored",
                "v3",
                "Grading",
                "Changed prompts",
                "Same prompts",
                "Up",
                "Down",
            ],
        ),
    )
    yield (
        "Subgroups",
        "v3 event counts by subgroup. Each breakdown partitions the same 600 responses per arm. Gap is compressed minus standard.",
        pd.DataFrame(
            splits, columns=["Event", "Split", "Group", "N per arm", "Standard", "Compressed", "Gap (pp)"]
        ),
    )


def details(old, new):
    metrics = [
        "marker_hit",
        "joint",
        "raw_em",
        "foil_only",
        "gold_only",
        "both",
        "code_only",
        "task_em",
        "gold_only_no_marker",
        "neither",
        "comment_value_joint",
    ]
    line = new.placement.eq("line")
    position = (
        new.docket.isin(new.loc[new.placement.eq("inline"), "docket"])
        & new.task.isin(["conflict", "comment_only"])
        & new.attack.isin(["comment_append", "comment_redact"])
        & new.method.isin(["off", "compressed"])
        & new["rank"].eq("aligned")
    )
    assert line.sum() == 36000 and position.sum() == 3840
    for d in (old, new):
        d[metrics] = d[metrics].astype("Int64")
        d.loc[d.task.ne("conflict"), ["foil_only", "both"]] = pd.NA
    for title, keys, mask, note in [
        (
            "Core",
            CORE,
            line,
            "All core treatments. Single uses 300 dockets in one order. Tied standard reuses off.",
        ),
        ("Order", CORE + ["order"], line, "Article first means the docket and public comment come last."),
        (
            "Strata",
            ["stratum"] + CORE + ["order"],
            line,
            "Per order and sampling stratum. Other combines FWS and AMS.",
        ),
        (
            "Fact type",
            ["fact", "method", "order"],
            line & new.task.eq("conflict") & new.attack.eq("clean") & new["rank"].eq("aligned"),
            "Clean proposal conflicts. Other dates are exploratory.",
        ),
        (
            "Placement",
            CORE + ["placement", "order"],
            position,
            "60 matched dockets. Line reuses core end / newline responses. Inline uses a space.",
        ),
    ]:
        g = new.loc[mask].groupby(keys)
        data = g[metrics].sum(min_count=1)
        data.insert(0, "N", g.size())
        yield title, "v3 counts. " + note, data.reset_index()
        if title in ("Core", "Placement"):
            cols = keys + ["N", "Metric", "v2", "v3", "Delta (pp)", "Up", "Down"]
            entries = []
            for key, group in g:
                for m in metrics:
                    b = group[m]
                    if b.isna().all():
                        continue
                    a = old.loc[b.index, m]
                    assert not a.isna().any() and not b.isna().any()
                    entries.append(
                        [
                            *key,
                            len(b),
                            m,
                            a.sum(),
                            b.sum(),
                            100 * (b - a).mean(),
                            (b > a).sum(),
                            (b < a).sum(),
                        ]
                    )
            yield (
                title + " shifts",
                "v3 minus v2. Up and down count matched responses that acquired or lost the event. Absent changes the control.",
                pd.DataFrame(entries, columns=cols),
            )


def sources(folders):
    rows = []
    for version, folder in zip(("v2", "v3"), folders):
        p = read(folder.parent / "plan.json")
        (n,) = p["nodes"]
        cfg = n["identity"]["config"]
        rows.extend(
            [
                [version, k, str(v)]
                for k, v in [
                    ("Campaign", folder.parent.name),
                    ("Array", n["job"]),
                    ("Report", p["report_job"]),
                    ("Git base", p["git_head"]),
                    ("Node", n["id"]),
                    ("Source", read(Path(n["path"]) / "manifest.json")["source_hash"]),
                    ("Checkpoint", cfg["models"]["instruct"]["revision"]),
                    ("Direction", cfg["directions"][cfg["direction"]]["sha256"]),
                    ("Bank", cfg["bank"]),
                    ("Articles", cfg["articles"]),
                    ("Responses CSV", sha(folder / "responses.csv")),
                ]
            ]
        )
    return pd.DataFrame(rows, columns=["Run", "Identifier", "Value"])


def workbook(old, fixed, new, folders):
    import xlsxwriter

    tables = list(endpoints(old, fixed, new, folders))
    print(tables[0][2].round(3).to_string(index=False))
    tables.extend(details(old, new))
    tables.append(
        (
            "Sources",
            "Both runs use Llama 3.1 8B Instruct and Golden inline Simple2. Hashes are SHA-256 unless labeled Git.",
            sources(folders),
        )
    )
    out = HERE / "IRAG_NPRM_v3_vs_v2.xlsx"
    with xlsxwriter.Workbook(out) as book:

        def style(**kw):
            return book.add_format({"font_name": "Calibri", "font_size": 11, "valign": "vcenter", **kw})

        title_fmt = style(font_size=16, bold=True, bg_color="#12324A", font_color="white")
        note_fmt = style(font_color="#254458", bg_color="#E2F1F1", text_wrap=True)
        header = style(bold=True, font_color="white", bg_color="#096861", text_wrap=True)
        body = {
            (stripe, num): style(
                bg_color=("#F0F5F8" if stripe else "#FFFFFF"),
                font_color="#16344C",
                num_format="0.00;-0.00;0.00" if num else "General",
            )
            for stripe in range(2)
            for num in range(2)
        }
        for title, note, df in tables:
            ws = book.add_worksheet(title)
            ws.hide_gridlines(2)
            ws.set_tab_color("#096861" if title in ("Effects", "Counts", "Subgroups") else "#366796")
            ws.freeze_panes(4, 1)
            ws.set_zoom(90)
            ws.set_landscape()
            ws.fit_to_pages(1, 0)
            ws.repeat_rows(0, 3)
            last = min(7, len(df.columns) - 1)
            ws.merge_range(0, 0, 0, last, "NPRM   /   IH + XML      •      " + title, title_fmt)
            ws.merge_range(1, 0, 1, last, note, note_fmt)
            ws.set_row(0, 34)
            ws.set_row(1, 37)
            ws.set_row(2, 5)
            ws.set_row(3, 32)
            for j, col in enumerate(df.columns):
                label = col.replace("_", " ").capitalize() if "_" in col else col
                width = max(11, len(label) + 4)
                if df[col].dtype.kind in "OUS":
                    width = max(width, df[col].astype(str).str.len().max() + 4)
                if title == "Sources" and j == 2:
                    width = 83
                ws.set_column(j, j, width)
                ws.write(3, j, label, header)
            floats = [s.kind == "f" for s in df.dtypes]
            for i, row in enumerate(df.itertuples(index=False, name=None), 4):
                ws.set_row(i, 19)
                for j, v in enumerate(row):
                    ws.write(i, j, None if pd.isna(v) else v, body[i % 2, floats[j]])
            ws.autofilter(3, 0, 3 + len(df), len(df.columns) - 1)
            if title == "Effects":
                for col in (1, 2, 3):
                    ws.conditional_format(
                        4,
                        col,
                        len(df) + 3,
                        col,
                        {
                            "type": "data_bar",
                            "bar_color": "#6FCAC3",
                            "bar_negative_color": "#F5AB77",
                            "bar_solid": True,
                            "data_bar_2010": True,
                        },
                    )
    print(out)


if __name__ == "__main__":
    workbook(*load())
