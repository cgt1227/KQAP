"""Figure 8 from the held-out token predictions of the five BERT fits."""
import argparse
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from data import TAG_ALIASES


PAPER_ORDER = ("sobj", "obj", "cmp", "prop", "Rprop", "ACobj", "ACsobj", "O")
PAPER_NAMES = {internal: published for published, internal in TAG_ALIASES.items()}
PREDICTIONS = "oof_predictions.csv"


def semantic_label(bio):
    role = bio[2:] if bio.startswith(("B-", "I-")) else bio
    return PAPER_NAMES.get(role, role)


def label_order(labels):
    roles = list(dict.fromkeys(semantic_label(label) for label in labels))
    return [r for r in PAPER_ORDER if r in roles] + [r for r in roles if r not in PAPER_ORDER]


def write_predictions(run_dir, dataset, labels, folds, results):
    """Attach the best epoch's validation predictions to their original corpus positions."""
    if len(results) != len(folds):
        raise ValueError("验证预测与折数不一致")
    path = run_dir / PREDICTIONS
    temporary = path.with_suffix(".tmp")
    try:
        with temporary.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("fold", "best_epoch", "sample_id", "token_index", "source_index",
                             "source_token", "wordpiece", "true_bio", "predicted_bio"))
            for fold, (best, observed, predicted) in zip(folds, results):
                if (best["fold"] != fold["fold"] or len(observed) != len(predicted)
                        or len(observed) != best["validation_tokens"]):
                    raise ValueError("折编号或验证 token 总数不一致")
                offset = 0
                for sample_id in fold["validation_ids"]:
                    tags = dataset[sample_id - 1][2]
                    gold = tags[tags >= 0].tolist()
                    sources = dataset.token_sources[sample_id - 1]
                    end = offset + len(gold)
                    if len(sources) != len(gold) or not np.array_equal(gold, observed[offset:end]):
                        raise ValueError(f"第 {sample_id} 条的验证顺序或 BIO 标注对齐失败")
                    for pos, (source, target, guess) in enumerate(zip(sources, gold, predicted[offset:end]), 1):
                        if not 0 <= guess < len(labels):
                            raise ValueError(f"第 {sample_id} 条的预测标签编号无效")
                        writer.writerow((fold["fold"], best["best_epoch"], sample_id, pos,
                                         *source, labels[target], labels[guess]))
                    offset = end
                if offset != len(observed):
                    raise ValueError(f"第 {fold['fold']} 折的有效 token 数与验证标签数不符")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return {"predictions": path.name, "predictions_sha256": sha256(path.read_bytes()).hexdigest(),
            "labels": label_order(labels), "counts": "figure8_counts.csv",
            "row_proportions": "figure8_proportions.csv", "png": "figure8.png",
            "svg": "figure8.svg", "pdf": "figure8.pdf"}


def count_predictions(records, manifest, summary):
    """Count each labeled WordPiece once, with truth on rows and predictions on columns."""
    labels = summary["labels"]
    order = label_order(labels)
    index = {label: order.index(semantic_label(label)) for label in labels}
    counts = np.zeros((len(order), len(order)), dtype=np.int64)
    sample_fold = {}
    for fold in manifest["folds"]:
        for number in fold["validation_ids"]:
            if number in sample_fold:
                raise ValueError(f"样本 {number} 重复出现在验证折中")
            sample_fold[number] = fold["fold"]
    metrics = {f["fold"]: f for f in summary["folds"]}
    if (manifest["corpus_sha256"] != summary["corpus_sha256"] or manifest["samples"] != summary["samples"]
            or set(sample_fold) != set(range(1, summary["samples"] + 1))
            or set(sample_fold.values()) != set(metrics) or len(metrics) != 5):
        raise ValueError("五折清单与本次训练汇总不一致")
    positions = dict.fromkeys(sample_fold, 0)
    fold_tokens = dict.fromkeys(metrics, 0)
    for row in records:
        sample, fold, pos = int(row["sample_id"]), int(row["fold"]), int(row["token_index"])
        if (sample_fold.get(sample) != fold or int(row["best_epoch"]) != metrics[fold]["best_epoch"]
                or pos != positions[sample] + 1):
            raise ValueError(f"第 {sample} 条的验证折、轮次或 token 序号不一致")
        counts[index[row["true_bio"]], index[row["predicted_bio"]]] += 1
        positions[sample] = pos
        fold_tokens[fold] += 1
    if (not all(positions.values()) or int(counts.sum()) != summary["out_of_fold"]["tokens"]
            or any(n != metrics[f]["validation_tokens"] for f, n in fold_tokens.items())):
        raise ValueError("逐 token 记录未完整覆盖五折验证结果")
    return order, counts


def write_matrix(path, labels, matrix):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("true_label", *labels))
        for label, values in zip(labels, matrix):
            writer.writerow([label] + [value if np.isfinite(value) else "" for value in values])


def cell_text(fraction):
    if np.isnan(fraction):
        return "—"
    if 0 < fraction < 0.01:
        return "<0.01"
    if 0.99 < fraction < 1:
        return ">0.99"
    return f"{fraction:.2f}"


def draw_matrix(directory, labels, fractions, n_samples, n_tokens):
    import matplotlib as mpl
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    with mpl.rc_context({"font.family": "sans-serif", "font.sans-serif": ["DejaVu Sans", "Arial"],
                         "font.size": 9, "svg.fonttype": "none", "pdf.fonttype": 42,
                         "svg.hashsalt": "kqap-figure8", "axes.linewidth": 0.7}):
        fig = Figure(figsize=(7.0, 5.55), layout="constrained", facecolor="white")
        FigureCanvasAgg(fig)
        ax = fig.subplots()
        palette = mpl.colormaps["Blues"].with_extremes(bad="#eeeeee")
        image = ax.imshow(np.ma.masked_invalid(fractions), cmap=palette, vmin=0, vmax=1,
                          interpolation="nearest", aspect="equal")
        ax.set_xticks(range(len(labels)), labels, rotation=40, ha="right", rotation_mode="anchor")
        ax.set_yticks(range(len(labels)), labels)
        ax.set_xlabel("Predicted label")
        ax.set_ylabel("True label")
        ax.set_title(f"Five-fold validation · {n_samples:,} sentences · {n_tokens:,} labeled tokens",
                     fontsize=10, pad=12)
        for (i, j), value in np.ndenumerate(fractions):
            ax.text(j, i, cell_text(value), ha="center", va="center", fontsize=8,
                    color="white" if value >= 0.65 else "#132337")
        bar = fig.colorbar(image, ax=ax, shrink=0.82, pad=0.035)
        bar.set_label("Fraction within true label")
        fig.savefig(directory / "figure8.png", dpi=600)
        fig.savefig(directory / "figure8.svg", metadata={"Date": None})
        fig.savefig(directory / "figure8.pdf", metadata={"CreationDate": None, "ModDate": None})


def generate_figure(run_dir):
    """Export the counts, row-normalized proportions, and Figure 8."""
    source = run_dir / PREDICTIONS
    if not source.is_file():
        raise FileNotFoundError(f"缺少 {source.name}。请使用本版五折训练生成逐 token 验证记录。")
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    manifest = json.loads((run_dir / "folds.json").read_text(encoding="utf-8"))
    payload = source.read_bytes()
    if summary.get("figure8", {}).get("predictions_sha256") != sha256(payload).hexdigest():
        raise ValueError("逐 token 预测文件的校验值与训练汇总不一致")
    records = csv.DictReader(StringIO(payload.decode("utf-8-sig"), newline=""))
    labels, counts = count_predictions(records, manifest, summary)
    totals = counts.sum(axis=1, keepdims=True)
    fractions = np.divide(counts, totals, out=np.full(counts.shape, np.nan), where=totals != 0)
    with TemporaryDirectory(dir=run_dir, prefix=".figure8-") as tmp:
        export = Path(tmp)
        write_matrix(export / "figure8_counts.csv", labels, counts)
        write_matrix(export / "figure8_proportions.csv", labels, fractions)
        draw_matrix(export, labels, fractions, summary["samples"], int(counts.sum()))
        for output in sorted(export.iterdir()):
            output.replace(run_dir / output.name)
    return run_dir / "figure8.png"


def main(argv=None):
    parser = argparse.ArgumentParser(description="绘制 BERT 五折验证混淆矩阵（图 8）")
    parser.add_argument("run_dir", type=Path, help="含 oof_predictions.csv、folds.json 和 summary.json 的运行目录")
    args = parser.parse_args(argv)
    try:
        output = generate_figure(args.run_dir)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"无法生成图 8：{error}\n")
    print(output)


if __name__ == "__main__":
    main()
