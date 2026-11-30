import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from transformers import BertTokenizerFast

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from data import Sentence, encode_corpus, five_folds
from 绘制混淆矩阵 import generate_figure, write_predictions


class BertConfusionTests(unittest.TestCase):
    def test_wordpieces_semantic_aliases_and_empty_truth_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            vocab = run / "vocab.txt"
            vocab.write_text("[PAD]\n[UNK]\n[CLS]\n[SEP]\n[MASK]\na\n##b\n钢\n梁\n板\n墙\n", encoding="utf-8")
            tokenizer = BertTokenizerFast(vocab_file=str(vocab), do_lower_case=False)
            labels = ["O", "B-obj", "I-obj", "B-ARprop", "I-ARprop", "B-SRprop", "I-SRprop", "B-prop"]
            samples = [Sentence(("ab", "钢"), ("B-ARprop", "O")), Sentence(("梁",), ("B-SRprop",)),
                       Sentence(("板",), ("B-obj",)), Sentence(("钢",), ("O",)), Sentence(("墙",), ("O",))]
            dataset = encode_corpus(samples, labels, tokenizer, 125)
            manifest = five_folds(samples, 2020)
            (run / "folds.json").write_text(json.dumps(manifest), encoding="utf-8")
            # Controlled token errors exercise off-diagonal cells and a BIO-only disagreement.
            swaps = {"B-ARprop": "B-obj", "I-ARprop": "I-obj", "B-SRprop": "I-SRprop", "B-obj": "B-prop"}
            results = []
            for fold in manifest["folds"]:
                tags = dataset[fold["validation_ids"][0] - 1][2]
                truth = tags[tags >= 0].numpy()
                guesses = np.array([labels.index(swaps.get(labels[t], labels[t])) for t in truth])
                best = {"fold": fold["fold"], "best_epoch": 2, "validation_tokens": len(truth)}
                results.append((best, truth, guesses))
            info = write_predictions(run, dataset, labels, manifest["folds"], results)
            summary = {"labels": labels, "samples": len(samples), "corpus_sha256": manifest["corpus_sha256"],
                       "folds": [r[0] for r in results], "out_of_fold": {"tokens": 7}, "figure8": info}
            (run / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
            with (run / info["predictions"]).open(encoding="utf-8", newline="") as stream:
                source = [row for row in csv.DictReader(stream) if row["sample_id"] == "1"]
            self.assertEqual([r["wordpiece"] for r in source], ["a", "##b", "钢"])
            self.assertEqual([r["source_token"] for r in source], ["ab", "ab", "钢"])
            self.assertEqual([r["source_index"] for r in source], ["1", "1", "2"])
            self.assertEqual([r["true_bio"] for r in source], ["B-ARprop", "I-ARprop", "O"])

            generate_figure(run)
            with (run / info["counts"]).open(encoding="utf-8", newline="") as stream:
                counts = {r.pop("true_label"): r for r in csv.DictReader(stream)}
            self.assertEqual(sum(int(v) for r in counts.values() for v in r.values()), 7)
            self.assertEqual(counts["ACobj"]["obj"], "2")
            self.assertEqual(counts["ACsobj"]["ACsobj"], "1")
            self.assertEqual(counts["obj"]["prop"], "1")
            self.assertEqual(counts["O"]["O"], "3")
            with (run / info["row_proportions"]).open(encoding="utf-8", newline="") as stream:
                proportions = {r.pop("true_label"): r for r in csv.DictReader(stream)}
            self.assertEqual(set(proportions["prop"].values()), {""})
            self.assertEqual(float(proportions["ACobj"]["obj"]), 1.0)
            for fmt in ("png", "svg", "pdf"):
                self.assertGreater((run / info[fmt]).stat().st_size, 0)

            predictions = run / info["predictions"]
            with predictions.open("a", encoding="utf-8") as stream:
                stream.write("\n")
            with self.assertRaisesRegex(ValueError, "校验值"):
                generate_figure(run)
            predictions.unlink()
            with self.assertRaisesRegex(FileNotFoundError, "逐 token"):
                generate_figure(run)
