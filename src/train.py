"""Fine-tune the Chinese BERT token classifier with five-fold cross-validation."""
import argparse
import csv
import json
from pathlib import Path
import random
from statistics import mean, stdev
import tempfile

import numpy as np
from sklearn.metrics import accuracy_score, precision_recall_fscore_support
import torch
from torch.nn import functional as F
from torch.optim.lr_scheduler import ReduceLROnPlateau, StepLR
from torch.utils.data import DataLoader, Subset
from transformers import BertTokenizerFast

from data import encode_corpus, five_folds, fold_indices, read_corpus
from model import BertZhTokenClassifier_
from utils import NNFullHistory
from 绘制混淆矩阵 import generate_figure, write_predictions


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "xiaofang"
SCORES = ("loss", "accuracy", "precision_weighted", "recall_weighted", "f1_weighted")


def get_args(argv=None):
    parser = argparse.ArgumentParser(description="中文 BERT 语义标注五折交叉验证")
    parser.add_argument("--corpus", type=Path, default=DATA / "bert_bio.txt")
    parser.add_argument("--tags", type=Path, default=DATA / "tags.txt")
    parser.add_argument("-m", "--model", default=str(ROOT / "bert-base-chinese"),
                        help="预训练模型及分词器的目录或 Hugging Face 模型名")
    parser.add_argument("--output", type=Path, default=ROOT / "src/logs/bert_cv",
                        help="每次运行在此目录下新建一个独立子目录")
    parser.add_argument("--split-only", action="store_true", help="仅生成五折样本编号")
    parser.add_argument("--seed", type=int, default=2020)
    parser.add_argument("-e", "--epochs", type=int, default=30, help="每折训练轮数，默认为 %(default)s")
    parser.add_argument("-b", "--batch-size", "--batch_size", type=int, default=16,
                        help="每个批次的样本数，默认为 %(default)s")
    parser.add_argument("-l", "--lr", type=float, default=3e-5)
    parser.add_argument("-s", "--step", type=int,
                        help="默认按验证损失降率。显式传入 0 使用恒定学习率，正整数指定 StepLR 间隔")
    parser.add_argument("--sql", type=int, default=125, help="含特殊 token 的序列长度上限")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    args = parser.parse_args(argv)
    if args.epochs < 1 or args.batch_size < 1 or args.lr <= 0 or args.sql < 3:
        parser.error("请检查训练轮数、批大小、学习率和序列长度")
    if args.step is not None and args.step < 0:
        parser.error("--step 须为非负整数")
    return args


def scheduler_config(step):
    if step is None:
        return ReduceLROnPlateau, {"mode": "min", "factor": 0.1, "patience": 10}
    if step == 0:
        return None, {}
    return StepLR, {"step_size": step, "gamma": 0.1}


def write_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def classification_scores(labels, predictions):
    precision, recall, f1, _ = precision_recall_fscore_support(
        labels, predictions, average="weighted", zero_division=0)
    return {"accuracy": float(accuracy_score(labels, predictions)),
            "precision_weighted": float(precision), "recall_weighted": float(recall),
            "f1_weighted": float(f1)}


def run_epoch(model, loader, device, optimizer=None):
    model.train(optimizer is not None)
    history = NNFullHistory()
    with torch.set_grad_enabled(optimizer is not None):
        for ids, mask, tags in loader:
            width = int(mask.sum(1).max())
            ids, mask, tags = (t[:, :width].to(device) for t in (ids, mask, tags))
            if optimizer is not None:
                optimizer.zero_grad(set_to_none=True)
            logits = model(ids, mask)
            loss = F.cross_entropy(logits.flatten(0, 1), tags.reshape(-1), ignore_index=-1)
            if optimizer is not None:
                loss.backward()
                optimizer.step()
            history.append(loss, logits.argmax(-1), tags.reshape(-1), ignore_label=-1)
    labels, predictions = history.all_labels(), history.all_preds()
    metrics = classification_scores(labels, predictions)
    metrics["loss"] = float(history.avg_loss())
    return metrics, labels, predictions


def train_fold(dataset, labels, fold, run_dir, args):
    number = fold["fold"]
    fold_dir = run_dir / f"fold-{number}"
    fold_dir.mkdir()
    train_indices, valid_indices = fold_indices(len(dataset), fold)

    # Reset initialization, the optimizer and the sampler for each independent fit.
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    train_loader = DataLoader(Subset(dataset, train_indices), batch_size=args.batch_size,
                              shuffle=True, generator=torch.Generator().manual_seed(args.seed))
    validation_loader = DataLoader(Subset(dataset, valid_indices), batch_size=args.batch_size, shuffle=False)
    model = BertZhTokenClassifier_(len(labels), p_drop=0.1, bert_name=args.model).to(args.device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)
    scheduler_class, options = scheduler_config(args.step)
    scheduler = scheduler_class(optimizer, **options) if scheduler_class is not None else None

    fields = ["epoch", "lr"] + [f"{part}_{key}" for part in ("train", "val") for key in SCORES]
    fields.append("next_lr")
    best = None
    with (fold_dir / "history.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for epoch in range(1, args.epochs + 1):
            lr = optimizer.param_groups[0]["lr"]
            training, _, _ = run_epoch(model, train_loader, args.device, optimizer)
            validation, targets, predicted = run_epoch(model, validation_loader, args.device)
            if isinstance(scheduler, ReduceLROnPlateau):
                scheduler.step(validation["loss"])
            elif scheduler is not None:
                scheduler.step()
            writer.writerow({"epoch": epoch, "lr": lr, "next_lr": optimizer.param_groups[0]["lr"],
                             **{f"train_{k}": v for k, v in training.items()},
                             **{f"val_{k}": v for k, v in validation.items()}})
            stream.flush()
            if best is None or validation["f1_weighted"] > best["f1_weighted"]:
                temporary = fold_dir / "best.pth.tmp"
                torch.save(model.state_dict(), temporary)
                temporary.replace(fold_dir / "best.pth")
                best = {"fold": number, "best_epoch": epoch, "train_samples": len(train_indices),
                        "validation_samples": len(valid_indices), "validation_tokens": len(targets),
                        **validation}
                best_targets, best_predictions = targets, predicted
            print(f"fold {number}/5  epoch {epoch}/{args.epochs}  "
                  f"val F1 {validation['f1_weighted']:.4f}", flush=True)
    write_json(fold_dir / "metrics.json", best)
    return best, best_targets, best_predictions


def main(argv=None):
    args = get_args(argv)
    labels = args.tags.read_text(encoding="utf-8-sig").splitlines()
    samples = read_corpus(args.corpus, labels)
    manifest = five_folds(samples, args.seed)
    args.output.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="bert-5fold-", dir=args.output))
    write_json(run_dir / "folds.json", manifest)
    print(f"五折记录 {run_dir}", flush=True)
    if args.split_only:
        return run_dir
    if args.device == "cuda" and not torch.cuda.is_available():
        raise ValueError("当前 PyTorch 环境无法使用 CUDA，可指定 --device cpu")

    tokenizer = BertTokenizerFast.from_pretrained(args.model, do_lower_case=False)
    dataset = encode_corpus(samples, labels, tokenizer, args.sql)
    results = [train_fold(dataset, labels, fold, run_dir, args) for fold in manifest["folds"]]
    rows, targets, predictions = zip(*results)
    figure_source = write_predictions(run_dir, dataset, labels, manifest["folds"], results)
    pooled = classification_scores(np.concatenate(targets), np.concatenate(predictions))
    scheduler_class, options = scheduler_config(args.step)
    schedule = {"name": scheduler_class.__name__ if scheduler_class else "constant", **options}
    if scheduler_class is ReduceLROnPlateau:
        schedule["monitor"] = "val_loss"
    settings = {k: getattr(args, k) for k in
                ("model", "seed", "epochs", "batch_size", "lr", "step", "sql", "device")}
    summary = {"corpus_sha256": manifest["corpus_sha256"], "samples": len(samples),
               "settings": {**settings, "lr_scheduler": schedule},
               "labels": labels, "folds": rows,
               "mean": {k: mean(row[k] for row in rows) for k in SCORES},
               "sample_std": {k: stdev(row[k] for row in rows) for k in SCORES},
               "out_of_fold": {"tokens": sum(map(len, targets)), **pooled}, "figure8": figure_source}
    write_json(run_dir / "summary.json", summary)
    generate_figure(run_dir)
    print(f"五折汇总 {run_dir / 'summary.json'}")
    return run_dir


if __name__ == "__main__":
    main()
else:
    # The original file-based inference scripts import their logging helpers from train.
    from legacy.bert_inference_helpers import *
