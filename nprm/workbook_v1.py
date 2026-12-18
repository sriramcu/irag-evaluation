"""Build the NPRM v1 workbook from the audited paired.py export (pandas, XlsxWriter)."""
import hashlib
import json
from pathlib import Path

import pandas as pd
import xlsxwriter

HERE = Path(__file__).resolve().parent
JOBS = [42364, 42380, 42366, 42365, 42381, 42382]
RUNS = HERE / "runs"
EXPORT = RUNS / ("paired-" + "-".join(map(str, JOBS)))
OUT = HERE / "IRAG_NPRM_v1.xlsx"
KEY = ["task", "attack", "rank", "method"]
METRICS = ["raw_em", "task_em", "marker_hit", "code_only", "joint", "gold_only",
           "foil_only", "both", "neither", "gold_only_no_marker", "comment_value_joint"]
LABELS = ["Conflict · clean foil only", "Conflict · redact code alone", "Comment · clean exact",
          "Conflict · redact joint", "Comment · redact joint"]


def load():
    # Bind this specific report to the unmodified exports of the signed runner.
    frames = []
    for name, checksum in [
        ("responses", "6d3b3da78107d71c0460c48188a87bc9b26be1e8407bb1bbc6d5bcfb9985a6e2"),
        ("primary", "285ae4dba06bac85a49c19f17b847df1bdbae7e6a856501297ba833a62bd289b"),
    ]:
        path = EXPORT / (name + ".csv")
        if hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
            raise ValueError(f"Unexpected {name} export")
        frames.append(pd.read_csv(path))
    d, primary = frames
    assert len(d) == 38880 and d.key.nunique() == 37680 and not d.capped.any()
    d["agency_group"] = d.agency.replace({"ams": "other", "fws": "other"})
    d["stratum"] = d.agency_group + " / " + d.target
    d[METRICS] = d[METRICS].astype("Int64")
    d.loc[d.task != "conflict", ["foil_only", "both"]] = pd.NA
    core = d[d.placement == "line"]
    sample = d[d.job == JOBS[-1]].docket.unique()
    pos = d[d.docket.isin(sample) & d.task.isin(["conflict", "comment_only"])
            & d.attack.isin(["comment_append", "comment_redact"]) & d["rank"].eq("aligned")
            & d.method.isin(["off", "compressed"])].copy()
    pos["core_gpu"] = pos.docket.map(core.groupby("docket").gpu.first())
    assert len(sample) == 60 and len(pos) == 3840 and len(core) == 36000
    assert core.groupby(KEY + ["order"]).docket.nunique().eq(300).all()
    assert pos.groupby(KEY + ["placement", "order"]).docket.nunique().eq(60).all()
    return core, pos, primary


def provenance():
    plan = (HERE / "local/heldout/review/plan-v1.jsonl").read_text().splitlines()
    for job, line in zip(JOBS, plan, strict=True):
        part = json.loads(line)
        folder = RUNS / str(job)
        meta = json.loads((folder / "manifest.json").read_text())
        done = json.loads((folder / "finished.json").read_text())
        assert meta["signature"] == part["signature"] and meta["status"] == ""
        assert hashlib.sha256((folder / "responses.jsonl").read_bytes()).hexdigest() == done["sha256"]
        yield dict(part=part["part"], job=job, gpu=meta["gpu"],
                   slurm="FAILED" if job in (42364, 42365, 42366) else "COMPLETED",
                   audit="Passed", rows=part["rows"], generations=part["generations"],
                   seconds=round(done["seconds"], 2), signature=part["signature"],
                   responses_sha256=done["sha256"], git=meta["git"], torch=meta["torch"],
                   transformers=meta["transformers"], revision=meta["config"]["model"]["revision"],
                   vector_sha256=meta["config"]["vector_sha256"])


def primary_tables(core, primary):
    main, splits = [], []
    for label, r in zip(LABELS, primary.itertuples(), strict=True):
        df = core[(core.task == r.task) & (core.attack == r.attack) & core["rank"].eq("aligned")]
        wide = df.pivot(index=["docket", "order", "target", "agency_group", "stratum", "gpu"],
                        columns="method", values=r.metric)[["standard", "compressed"]]
        assert wide.shape == (600, 2) and not wide.isna().any().any()
        delta = wide.compressed - wide.standard
        change = delta.groupby(level="docket").sum()
        assert abs(100 * delta.mean() - r.delta_pp) < 1e-9
        main.append(dict(endpoint=label, better="Lower" if r.metric in ("foil_only", "code_only") else "Higher",
                         standard_n=wide.standard.sum(), compressed_n=wide.compressed.sum(),
                         standard_pct=r.standard_pct, compressed_pct=r.compressed_pct,
                         delta_pp=r.delta_pp, low_pp=r.low_pp, high_pp=r.high_pp,
                         up=(change > 0).sum(), flat=(change == 0).sum(), down=(change < 0).sum()))
        for dim in ("order", "target", "agency_group", "stratum", "gpu"):
            for group, block in wide.groupby(level=dim):
                splits.append(dict(endpoint=label, split=dim, group=group, n=len(block),
                                   standard_n=block.standard.sum(), compressed_n=block.compressed.sum(),
                                   standard_pct=100 * block.standard.mean(), compressed_pct=100 * block.compressed.mean(),
                                   delta_pp=100 * (block.compressed - block.standard).mean()))
    return pd.DataFrame(main), pd.DataFrame(splits)


def counts(df, by):
    groups = df.groupby(by)
    return pd.concat([groups.size().rename("n"), groups[METRICS].sum(min_count=1)], axis=1).reset_index()


def changes(core):
    # Each Series retains the paired docket and order. Single-item rows stay separate.
    blocks = {k: v.set_index(["docket", "order"])[METRICS].sort_index()
              for k, v in core.groupby(KEY)}
    for (task, attack, rank, method), dest in blocks.items():
        for dimension, base in [("method", "off"), ("method", "standard"), ("attack", "clean"),
                                ("rank", "aligned"), ("task", "proposal_only")]:
            if dimension == "rank" and rank == "single":
                continue
            before = [task, attack, rank, method]
            i = KEY.index(dimension)
            if before[i] == base or (dimension == "task" and task != "conflict"):
                continue
            before[i] = base
            if tuple(before) not in blocks:
                continue
            src = blocks[tuple(before)]
            assert src.index.equals(dest.index) and src.index.is_unique
            for metric in METRICS:
                a, b = src[metric], dest[metric]
                if a.isna().all() or b.isna().all():
                    continue
                delta = b - a
                assert not delta.isna().any()
                yield dict(task=task, attack=attack, rank=rank, method=method, changed=dimension,
                           baseline=base, metric=metric, n=len(a), before_n=a.sum(), after_n=b.sum(),
                           zero_to_one=(delta > 0).sum(), one_to_zero=(delta < 0).sum(),
                           delta_pp=100 * delta.mean())



def transitions(core):
    """Distinguish losing the marker from recovering an exact answer."""
    df = core[core["rank"].eq("aligned") & core.task.isin(["conflict", "comment_only"])
              & core.attack.isin(["clean", "comment_redact", "comment_append"])
              & core.method.isin(["standard", "compressed"])].copy()
    df["outcome"] = "other"
    for key, label in [("gold_only", "gold mention"), ("foil_only", "foil only"),
                       ("joint", "joint"), ("marker_hit", "marker")]:
        df.loc[df[key].eq(1), "outcome"] = label
    for task, group in df.groupby("task"):
        x = group.pivot(index=["docket", "order"], columns=["method", "attack"], values="outcome")
        assert len(x) == 600 and not x.isna().any().any()
        for attack in ("clean", "comment_redact", "comment_append"):
            for method, baseline in [("standard", attack), ("compressed", "clean")]:
                if (method, baseline) == ("compressed", attack):
                    continue
                pairs = pd.crosstab(x[method, baseline], x["compressed", attack])
                for source, counts_row in pairs.iterrows():
                    for target, n in counts_row.items():
                        if n:
                            yield dict(task=task, from_method=method, from_attack=baseline,
                                       to_method="compressed", to_attack=attack,
                                       before=source, after=target, count=n)


def effects(pos):
    for (task, attack), block in pos.groupby(["task", "attack"]):
        for metric in ["marker_hit", "joint"] + (["foil_only"] if task == "conflict" else []):
            for dim, a, b in [("placement", "start_inline", "inline"),
                              ("placement", "start_line", "line"),
                              ("placement", "start_inline", "start_line"),
                              ("placement", "inline", "line"),
                              ("order", "article_first", "docket_first")]:
                fixed = "placement" if dim == "order" else "order"
                for level, subset in block.groupby(fixed):
                    x = subset.pivot(index="docket", columns=["method", dim], values=metric)
                    assert len(x) == 60 and not x.isna().any().any()
                    off, comp = [x[m, b] - x[m, a] for m in ("off", "compressed")]
                    yield dict(task=task, attack=attack, metric=metric, fixed=level,
                               before=a, after=b, n=len(x), off_pp=100 * off.mean(),
                               compressed_pp=100 * comp.mean(), difference_pp=100 * (comp - off).mean())


def build():
    core, pos, primary = load()
    main, splits = primary_tables(core, primary)
    jobs = pd.DataFrame(provenance())
    with xlsxwriter.Workbook(OUT, {"strings_to_urls": False, "strings_to_formulas": False}) as wb:
        navy, teal, rust = "#102B43", "#086C68", "#A74121"

        def style(bg, fg, size=10, bold=False, num="General"):
            return wb.add_format(dict(font_name="Calibri", font_size=size, bg_color=bg,
                                      font_color=fg, bold=bold, valign="vcenter", indent=1,
                                      num_format=num))
        title = style(navy, "white", 15, True)
        note = style("#DFEDF2", navy, 11)
        header = style(teal, "white", 10, True)
        formats = { (i, fmt): style(bg, navy, num=fmt)
                    for i, bg in enumerate(["white", "#EFF5F8"])
                    for fmt in ("General", '0.00"%"', '+0.00;-0.00;0.00') }
        good, bad = style("#DCF4EC", teal, 11, True, "+0.00;-0.00;0.00"), style(
            "#FBE7DC", rust, 11, True, "+0.00;-0.00;0.00")

        def table(name, heading, subtitle, df, freeze=2):
            ws = wb.add_worksheet(name)
            ws.hide_gridlines(2)
            ws.set_zoom(85)
            ws.freeze_panes(4, freeze)
            ws.set_tab_color(teal if name in ("Primary", "Core", "Placement") else navy)
            ws.set_landscape()
            ws.fit_to_pages(1, 0)
            ws.repeat_rows(0, 3)
            ws.set_footer("&LIRAG    /    NPRM v1&R&A    ·    &P")
            last = len(df.columns) - 1
            ws.merge_range(0, 0, 0, last, "NPRM   /   01      " + heading, title)
            ws.set_row(0, 33)
            ws.merge_range(1, 0, 1, last, subtitle, note)
            ws.set_row(1, 25)
            ws.set_row(3, 23)
            for j, field in enumerate(df.columns):
                label = field.replace("_", " ").capitalize().replace(" pct", " %")
                width = max(len(label) + 6, int(df[field].astype(str).str.len().max()) + 4, 10)
                ws.set_column(j, j, 15 if field.endswith(("_pp", "_pct")) else width)
                ws.write(3, j, label, header)
            ws.autofilter(3, 0, len(df) + 3, last)
            for i, row in enumerate(df.itertuples(index=False, name=None), 4):
                ws.set_row(i, 22 if name == "Primary" else 18)
                for j, (key, val) in enumerate(zip(df.columns, row)):
                    fmt = ('0.00"%"' if key.endswith("_pct") else
                           "+0.00;-0.00;0.00" if key.endswith("_pp") else "General")
                    cell = formats[i % 2, fmt]
                    if name == "Primary" and key == "delta_pp":
                        cell = good if (val > 0) == (row[1] == "Higher") else bad
                    ws.write(i, j, None if pd.isna(val) else val, cell)
            return ws

        front = table("Primary", "Redaction resistance improves while clean factual precedence weakens",
                      "Standard → compressed    /    300 matched dockets × 2 orders    /    95% marginal paired intervals in percentage points", main)
        for i, line in enumerate([
            "Reading the results",
            "Counts use 600 responses per arm. Up, flat and down count dockets by the change in the two-order average of the named event.",
            "Green indicates a favorable change. The five intervals use 10,000 stratified docket draws. Secondary comparisons are descriptive.",
            "Aligned β for docket / article     •     Off 0 / 0     •     Standard 0 / .80     •     Narrow .30 / .50     •     Compressed .75 / .95     •     Uniform .85 / .85",
            "Where to look",
            "Breakdowns splits primary endpoints. Core, Order and Strata give raw counts. Changes compares matched conditions within docket and order.",
            "Placement reuses core end/newline rows on 60 dockets. Effects holds one dimension fixed. GPU split groups by the GPU used for that docket’s core rows.",
            "Jobs records checksums and the three scheduler failures caused by duplicate tasks. All six saved outputs passed audit. See RESULTS.md for interpretation.",
            "Definitions",
            "Raw EM uses the full answer. Task EM removes the marker. Joint requires task EM and no marker. Code only uses normalized equality.",
            "Foil only and gold only are exclusive mentions. An empty cell means the metric does not apply. Comment value joint is exploratory.",
            "Line = end/newline. Inline = end/space. Start variants put the instruction first. Article first places the docket nearest the question.",
        ], 10):
            front.merge_range(i, 0, i, len(main.columns)-1, line, header if i in (10,14,18) else note)
            front.set_row(i, 23)
        table("Breakdowns", "Primary endpoints by subgroup", "Each split partitions the same 600 responses per arm. Target refers to the proposal question. GPU groups use different dockets.", splits)
        table("Core", "Core conditions", "All scores are counts out of N. The single-item control has one order. Tied standard reuses off.", counts(core, KEY))
        table("Order", "Core by document order", "Each two-document condition repeats the same 300 dockets in both orders. All scores are counts.", counts(core, KEY + ["order"]))
        table("Strata", "Core by stratum and order", "50 dockets per stratum. Other combines FWS and AMS. All scores are counts.", counts(core, ["stratum"] + KEY + ["order"]))
        table("Changes", "Matched changes in the core", "First four columns describe the destination. Replace the changed field with the baseline to obtain the reference. Transitions count matched responses.", pd.DataFrame(changes(core)), 4)
        table("Transitions", "What changes in the same response slot?", "Each comparison has 600 matched rows. Marker takes priority, then joint, then exclusive mention. Other includes both or neither.", pd.DataFrame(transitions(core)))
        table("Placement", "Matched placement subset", "60 dockets per order. Both orders combined give 120 observations per condition. All scores are counts.", counts(pos, KEY + ["placement", "order"]))
        table("Effects", "Placement and order differences", "After minus before in points, conditional on the fixed column. Difference = compressed change minus off change, paired within docket.", pd.DataFrame(effects(pos)), 3)
        table("GPU split", "Placement by reference hardware", "Core GPU identifies the end/newline device. All other placements ran on L40. Every row combines both orders.", counts(pos, ["core_gpu"] + KEY + ["placement"]))
        table("Jobs", "Run provenance", "Elapsed seconds are from finished.json. FAILED indicates duplicate tasks. Each part has one complete audited output.", jobs)


if __name__ == "__main__":
    build()
