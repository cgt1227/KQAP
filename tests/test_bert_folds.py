from contextlib import redirect_stdout
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
from unicodedata import normalize
import unittest
from unittest.mock import patch

import torch
from transformers import BertConfig, BertModel, BertTokenizerFast

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from data import five_folds, fold_indices, read_corpus
from train import SCORES, get_args, main, train_fold


class BertFoldTests(unittest.TestCase):
    def test_default_epochs_and_batch_size_match_the_paper(self):
        args = get_args([])
        self.assertEqual(args.epochs, 30)
        self.assertEqual(args.batch_size, 16)

    def test_only_validation_loss_controls_the_next_epochs_learning_rate_in_each_fold(self):
        # Epoch 7 improves. Epochs 8–17 exhaust patience and epoch 18 triggers a reduction.
        losses = [1.0] * 6 + [0.75] * 13
        args = get_args(["--epochs", str(len(losses))])
        results = []
        for epoch, val_loss in enumerate(losses, 1):
            for loss in (1 / epoch, val_loss):
                scores = dict.fromkeys(SCORES, 0.5)
                scores["loss"] = loss
                results.append((scores, [0], [0]))
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()), \
             patch("train.BertZhTokenClassifier_", side_effect=lambda *a, **kw: torch.nn.Linear(1, 2)), \
             patch("train.run_epoch", side_effect=results * 2):
            for number in (1, 2):
                fold = {"fold": number, "validation_ids": [number]}
                train_fold([0, 1], ["O", "B-obj"], fold, Path(tmp), args)
                with (Path(tmp) / f"fold-{number}/history.csv").open(encoding="utf-8") as stream:
                    rows = list(csv.DictReader(stream))
                self.assertEqual([float(r["val_loss"]) for r in rows], losses)
                self.assertTrue(all(float(r["lr"]) == args.lr for r in rows[:18]))
                self.assertTrue(all(float(r["next_lr"]) == args.lr for r in rows[:17]))
                self.assertAlmostEqual(float(rows[17]["next_lr"]), args.lr * 0.1, places=12)
                self.assertAlmostEqual(float(rows[18]["lr"]), args.lr * 0.1, places=12)

    def test_each_published_sample_is_held_out_once_and_duplicates_stay_together(self):
        directory = ROOT / "data/xiaofang"
        labels = (directory / "tags.txt").read_text(encoding="utf-8-sig").splitlines()
        corpus = read_corpus(directory / "bert_bio.txt", labels)
        manifest = five_folds(corpus, 2020)
        published = (directory / "bert_folds_seed2020.json").read_text(encoding="utf-8")
        self.assertEqual(manifest, json.loads(published))
        self.assertNotEqual(manifest["folds"], five_folds(corpus, 2021)["folds"])
        texts = [normalize("NFKC", "".join(row.tokens)).casefold() for row in corpus]
        validated = []
        for fold in manifest["folds"]:
            training, validation = fold_indices(len(corpus), fold)
            self.assertTrue({texts[i] for i in training}.isdisjoint(texts[i] for i in validation))
            self.assertEqual(set(training + validation), set(range(len(corpus))))
            validated.extend(validation)
        self.assertEqual(len(corpus), 764)
        self.assertEqual(sorted(validated), list(range(len(corpus))))

    def test_training_entry_writes_independent_checkpoints_and_out_of_fold_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vocab = root / "vocab.txt"
            vocab.write_text("[PAD]\n[UNK]\n[CLS]\n[SEP]\n[MASK]\n钢\n梁\n板\n柱\n墙\n管\n",
                             encoding="utf-8")
            tokenizer = BertTokenizerFast(vocab_file=str(vocab), do_lower_case=False)
            tokenizer.save_pretrained(root)
            BertModel(BertConfig(vocab_size=len(tokenizer), hidden_size=8, num_hidden_layers=1,
                                 num_attention_heads=2, intermediate_size=16)).save_pretrained(root)
            tags, corpus = root / "tags.txt", root / "corpus.txt"
            tags.write_text("O\nB-obj\n", encoding="utf-8")
            corpus.write_text("\n".join("钢/O " + c + "/B-obj" for c in "梁板柱墙管梁"),
                              encoding="utf-8")
            threads = torch.get_num_threads()
            self.addCleanup(torch.set_num_threads, threads)
            torch.set_num_threads(1)
            run = main(["--corpus", str(corpus), "--tags", str(tags), "--model", str(root),
                        "--output", str(root), "--epochs", "1", "--batch-size", "2"])
            summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["settings"]["batch_size"], 2)
            self.assertEqual(summary["settings"]["lr_scheduler"], {
                "name": "ReduceLROnPlateau", "monitor": "val_loss", "mode": "min",
                "factor": 0.1, "patience": 10})
            self.assertEqual(summary["out_of_fold"]["tokens"], 12)
            with (run / summary["figure8"]["predictions"]).open(encoding="utf-8", newline="") as stream:
                trace = list(csv.DictReader(stream))
            self.assertEqual(len(trace), 12)
            self.assertEqual({int(r["sample_id"]) for r in trace}, set(range(1, 7)))
            self.assertEqual({int(r["fold"]) for r in trace}, set(range(1, 6)))
            self.assertTrue((run / summary["figure8"]["png"]).is_file())
            self.assertEqual(sum(row["validation_samples"] for row in summary["folds"]), 6)
            self.assertEqual(len(summary["folds"]), 5)
            for fold in summary["folds"]:
                saved = run / f"fold-{fold['fold']}"
                self.assertEqual(fold["best_epoch"], 1)
                weights = torch.load(saved / "best.pth", weights_only=True, map_location="cpu")
                self.assertEqual(tuple(weights["classifier.weight"].shape), (2, 8))
                self.assertTrue((saved / "history.csv").is_file())
                self.assertEqual(json.loads((saved / "metrics.json").read_text(encoding="utf-8")), fold)
