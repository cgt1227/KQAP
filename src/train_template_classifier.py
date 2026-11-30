"""AB-BiLSTM 模板分类的训练、评估与预测。"""
import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import asdict, dataclass
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import re
import tempfile
from typing import Optional
from unicodedata import normalize

import torch
from torch import nn
from torch.nn.utils.rnn import pack_padded_sequence, pad_packed_sequence, pad_sequence
from torch.optim.lr_scheduler import ReduceLROnPlateau
from torch.utils.data import DataLoader, TensorDataset

from data import ASSETS, LABEL_IDS, ROOT, Span, feature_sequence, label_bio_to_iit, question_spans, read_corpus

CHECKPOINT = ASSETS / "template_models.pt"
DATA = ROOT / "data" / "xiaofang"
MODE = {label: mode for mode, labels in LABEL_IDS.items() for label in labels}
MINORITY = (2, 3, 4, 6, 7, 8)
METHOD = re.compile(r"(?:检验|检测|检查|测量)(?:方法|方式|数量)")


class BiLSTM_Attention(nn.Module):
    def __init__(self, vocab_size, embed_dim=32, hidden_dim=48, num_classes=4,
                 num_layers=1, mask_padding=True, dropout=0.0):
        super().__init__()
        self.mask_padding = mask_padding
        self.embedding = nn.Embedding(vocab_size, embed_dim, padding_idx=0)
        self.lstm = nn.LSTM(embed_dim, hidden_dim, num_layers=num_layers,
                            batch_first=True, bidirectional=True)
        self.attention = nn.Linear(hidden_dim * 2, 1)
        self.dropout = nn.Dropout(dropout)
        self.fc = nn.Linear(hidden_dim * 2, num_classes)

    def forward(self, ids):
        mask = ids.ne(0)
        vectors = self.embedding(ids)
        if self.mask_padding:
            vectors = pack_padded_sequence(vectors, mask.sum(1).cpu(), batch_first=True, enforce_sorted=False)
        encoded, _ = self.lstm(vectors)
        if self.mask_padding:
            encoded, _ = pad_packed_sequence(encoded, batch_first=True, total_length=ids.shape[1])
        logits = self.attention(encoded).squeeze(-1)
        if self.mask_padding:
            logits = logits.masked_fill(~mask, -torch.inf)
        pooled = (encoded * logits.softmax(dim=1).unsqueeze(-1)).sum(dim=1)
        return self.fc(self.dropout(pooled))


@lru_cache(maxsize=1)
def load_models():
    payload = torch.load(CHECKPOINT, map_location="cpu", weights_only=True)
    if payload["version"] != 1:
        raise ValueError("不支持的模板模型文件版本")
    models = {}
    for mode, labels in LABEL_IDS.items():
        item = payload[mode]
        if tuple(item["labels"]) != labels:
            raise ValueError(f"{mode} 的模板编号与模型文件不一致")
        weights = item["weights"]
        layers = sum(name.startswith("lstm.weight_hh_l") and not name.endswith("_reverse") for name in weights)
        model = BiLSTM_Attention(len(item["vocab"]), embed_dim=weights["embedding.weight"].shape[1],
                                 hidden_dim=weights["lstm.weight_hh_l0"].shape[1],
                                 num_layers=layers, num_classes=len(labels))
        model.load_state_dict(weights, strict=True)
        models[mode] = (model.eval(), item["vocab"], labels)
    return models


@torch.inference_mode()
def classify(classifier, spans):
    model, vocab, labels = classifier
    roles = feature_sequence(spans)
    ids = torch.tensor([[vocab.get(tag, vocab["<UNK>"]) for tag in roles]])
    probabilities = model(ids)[0].softmax(dim=0)
    index = int(probabilities.argmax())
    return labels[index], float(probabilities[index])


def predict(mode, spans):
    return classify(load_models()[mode], spans)


@dataclass(frozen=True)
class Original:
    clause_id: int
    label: Optional[int]
    spans: tuple
    key: str
    source_key: str


@dataclass(frozen=True)
class Rewrite:
    parent_id: int
    donor_id: int
    position: int
    label: int
    spans: tuple


def normalized_question(text):
    # Equivalent method questions can end in different answer words in the archive.
    text = normalize("NFKC", text).casefold()
    text = "".join(text.split())
    method = METHOD.search(text)
    return text[:method.end()] if method else text


def question_key(spans):
    return normalized_question("".join(s.text for s in spans))


def load_originals(directory=DATA):

    tags = (directory / "tags.txt").read_text(encoding="utf-8-sig").splitlines()
    corpus = read_corpus(directory / "bert_bio.txt", tags)
    with (directory / "template_labels.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != len(corpus):
        raise ValueError("模板标签索引与原始 BIO 语料行数不一致")
    originals = []
    for number, (sample, row) in enumerate(zip(corpus, rows), 1):
        if int(row["clause_id"]) != number or row["clause_text"] != "".join(sample.tokens):
            raise ValueError(f"第 {number} 条的编号或原始条文与 BIO 语料不一致")
        spans = tuple(Span("".join(sample.tokens[i:j]), tag)
                      for i, j, tag in label_bio_to_iit(sample.tags))
        label = int(row["template_id"]) if row["template_id"] else None
        if label is not None:
            if label not in MODE:
                raise ValueError(f"第 {number} 条的模板编号无效")
            spans = tuple(question_spans(MODE[label], spans))
        source_key = normalized_question(row["clause_text"])
        originals.append(Original(number, label, spans, question_key(spans) or source_key, source_key))
    return originals


def test_groups(groups, rng):
    """Choose whole question groups closest to 20% of this class, keeping a training group."""
    groups = list(groups)
    if len(groups) < 2:
        return set()
    rng.shuffle(groups)
    total = sum(len(g) for g in groups)
    target = max(1, round(total * 0.2))
    limit = target + max(map(len, groups))
    choices = {0: ()}
    for group in groups:
        for count, chosen in list(choices.items()):
            size = count + len(group)
            if size < total and size <= limit and size not in choices:
                choices[size] = chosen + tuple(s.clause_id for s in group)
    closest = min((size for size in choices if size), key=lambda size: (abs(size - target), size))
    return set(choices[closest])


def split_originals(originals, seed=42):
    # Link source and answer-stripped texts transitively to group alternative BIO annotations.
    aliases = {}

    def root(key):
        while key in aliases:
            key = aliases[key]
        return key

    for sample in originals:
        source, classified = root(sample.source_key), root(sample.key)
        if source != classified:
            aliases[classified] = source
    groups = defaultdict(list)
    excluded = {}
    for sample in originals:
        if sample.label is None:
            excluded[sample.clause_id] = "missing_template_id"
        else:
            groups[root(sample.key)].append(sample)
    by_label = defaultdict(list)
    for group in groups.values():
        if len({sample.label for sample in group}) > 1:
            excluded.update((s.clause_id, "conflicting_template_ids") for s in group)
        else:
            by_label[group[0].label].append(group)
    rng = Random(seed)
    held_out = set()
    for label in sorted(by_label):
        held_out.update(test_groups(by_label[label], rng))
    train, test = [], []
    for sample in originals:
        if sample.clause_id not in excluded:
            (test if sample.clause_id in held_out else train).append(sample)
    if not train or not test:
        raise ValueError("独立划分需要至少一个类别有两个不同的原始问题组")
    return train, test, excluded


def augment(train, reserved_keys, seed=42, per_class=200):
    """Replace a node or property with a term observed in the same training task and BIO role."""
    rng = Random(seed)
    terms = defaultdict(dict)
    for source in train:
        for span in source.spans:
            if span.tag in ("sobj", "obj", "prop"):
                terms[MODE[source.label], span.tag].setdefault(span.text, source.clause_id)
    occupied = set(reserved_keys)
    rewrites = []
    for label in MINORITY:
        candidates = []
        for parent in train:
            if parent.label != label:
                continue
            for i, span in enumerate(parent.spans):
                for word, donor in terms.get((MODE[label], span.tag), {}).items():
                    if word != span.text:
                        candidates.append((parent, i, word, donor))
        rng.shuffle(candidates)
        used = 0
        for parent, i, word, donor in candidates:
            if used >= per_class:
                break
            spans = list(parent.spans)
            spans[i] = Span(word, spans[i].tag)
            key = question_key(spans)
            if key in occupied:
                continue
            rewrites.append(Rewrite(parent.clause_id, donor, i + 1, label, tuple(spans)))
            occupied.add(key)
            used += 1
    return rewrites


@dataclass(frozen=True)
class TrainingConfig:
    epochs: int = 250
    batch_size: int = 2
    hidden_units: int = 256
    dropout: float = 0.2
    learning_rate: float = 1e-3
    # Dimensions and stacking follow the archived classifier and Skip-Gram scripts.
    embedding_dim: int = 256
    lstm_layers: int = 3
    context_window: int = 5


CONFIG = TrainingConfig()
SEED = 42
AUGMENT_PER_CLASS = 200


def prepare(directory):
    originals = load_originals(directory)
    training, test, excluded = split_originals(originals, SEED)
    reserved = {s.key for s in originals} | {s.source_key for s in originals}
    rewrites = augment(training, reserved, SEED, AUGMENT_PER_CLASS)
    return originals, training, test, excluded, rewrites


def build_classifier(vocab_size):
    return BiLSTM_Attention(vocab_size, embed_dim=CONFIG.embedding_dim, hidden_dim=CONFIG.hidden_units,
                            num_layers=CONFIG.lstm_layers, dropout=CONFIG.dropout)


def fit_one(mode, rows, device):
    from gensim.models import Word2Vec

    labels = LABEL_IDS[mode]
    examples = [r for r in rows if r.label in labels]
    if not examples:
        raise ValueError(f"{mode} 缺少训练样本")
    torch.manual_seed(SEED)
    sequences = [feature_sequence(r.spans) for r in examples]
    vectors = Word2Vec(sentences=sequences, vector_size=CONFIG.embedding_dim, window=CONFIG.context_window,
                       sg=1, min_count=1, workers=1, seed=SEED).wv
    vocab = {word: i for i, word in enumerate(["<PAD>", "<UNK>", *vectors.index_to_key])}
    ids = pad_sequence([torch.tensor([vocab[token] for token in sentence]) for sentence in sequences],
                       batch_first=True, padding_value=vocab["<PAD>"])
    targets = torch.tensor([labels.index(r.label) for r in examples])
    loader = DataLoader(TensorDataset(ids, targets), batch_size=CONFIG.batch_size, shuffle=True,
                        generator=torch.Generator().manual_seed(SEED))
    model = build_classifier(len(vocab))
    with torch.no_grad():
        model.embedding.weight[1].zero_()
        model.embedding.weight[2:].copy_(torch.from_numpy(vectors.vectors))
    model.to(device).train()
    optimizer = torch.optim.Adam(model.parameters(), lr=CONFIG.learning_rate)
    scheduler = ReduceLROnPlateau(optimizer, mode="min")
    loss_fn = nn.CrossEntropyLoss()
    for _ in range(CONFIG.epochs):
        total_loss = 0.0
        for features, truth in loader:
            optimizer.zero_grad(set_to_none=True)
            loss = loss_fn(model(features.to(device)), truth.to(device))
            loss.backward()
            optimizer.step()
            total_loss += loss.item() * len(truth)
        # Keep held-out original clauses outside the learning-rate decision.
        scheduler.step(total_loss / len(examples))
    return model.cpu().eval(), vocab, labels


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(rows)


def annotation(spans):
    return "".join(f"[{s.text}/{s.tag}]" for s in spans)


def evaluate(models, test, run):
    rows = []
    pairs = Counter()
    for sample in test:
        mode = MODE[sample.label]
        predicted, probability = classify(models[mode], sample.spans)
        rows.append((sample.clause_id, mode, sample.label, predicted, probability, annotation(sample.spans)))
        pairs[sample.label, predicted] += 1
    write_csv(run / "test_predictions.csv",
              ("clause_id", "mode", "true_template", "predicted_template", "probability", "question_spans"), rows)

    def scores(labels):
        n = sum(count for (truth, _), count in pairs.items() if truth in labels)
        correct = sum(pairs[label, label] for label in labels)
        return {"tested": n, "correct": correct, "accuracy": correct / n if n else None}

    return {"overall": scores(MODE), "by_mode": {m: scores(labels) for m, labels in LABEL_IDS.items()},
            "by_template": {i: scores((i,)) for i in MODE}}


def main(argv=None):
    parser = argparse.ArgumentParser(description="查看论文模板分类配置与原始条款划分")
    parser.add_argument("--train", action="store_true", help="执行论文训练流程并导出本次测试记录")
    parser.add_argument("--data", type=Path, default=DATA, help="带语义标注与模板编号的原始条款目录")
    parser.add_argument("--reports", type=Path, help="另存条款去向、增强来源和配置的父目录")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    args = parser.parse_args(argv)
    originals, training, test, excluded, rewrites = prepare(args.data)
    report = {"training_config": {**asdict(CONFIG), "embedding": "Word2Vec Skip-Gram", "optimizer": "Adam",
                                  "loss": "CrossEntropyLoss", "scheduler": "ReduceLROnPlateau",
                                  "scheduler_monitor": "mean_training_loss"},
              "split_seed": SEED, "target_test_fraction": 0.2, "source_rows": len(originals),
              "original_train": len(training), "original_test": len(test), "rewritten_train": len(rewrites),
              "excluded": dict(Counter(excluded.values())),
              "sources_sha256": {f: sha256((args.data / f).read_bytes()).hexdigest() for f in
                                 ("bert_bio.txt", "template_labels.csv", "tags.txt")}}
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if not args.train and args.reports is None:
        return
    reports = args.reports or ROOT / "src/logs/template_eval"
    reports.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="template-", dir=reports))
    train_ids = {s.clause_id for s in training}
    write_csv(run / "split.csv", ("clause_id", "template_id", "partition", "reason", "question_key", "source_key"),
              ((s.clause_id, s.label, "excluded" if s.clause_id in excluded else
                ("train" if s.clause_id in train_ids else "test"), excluded.get(s.clause_id, ""), s.key, s.source_key)
               for s in originals))
    write_csv(run / "augmentations.csv", ("parent_id", "donor_id", "changed_position", "template_id", "question_spans"),
              ((r.parent_id, r.donor_id, r.position, r.label, annotation(r.spans)) for r in rewrites))
    if args.train:
        if args.device == "cuda" and not torch.cuda.is_available():
            parser.error("当前 PyTorch 环境无法使用 CUDA")
        models = {mode: fit_one(mode, training + rewrites, args.device) for mode in LABEL_IDS}
        report.update(evaluate(models, test, run))
    (run / "summary.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(run / "summary.json")
    return run


if __name__ == "__main__":
    main()
