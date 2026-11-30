import csv
import json
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from data import Span
from train_template_classifier import MODE, Original, augment, load_originals, main, question_key, split_originals


class TemplateHoldoutTests(unittest.TestCase):
    def test_groups_link_source_and_model_inputs_and_exclude_label_conflicts(self):
        def row(i, label, key, raw):
            return Original(i, label, (Span(key, "obj"),), key, raw)
        originals = [row(1, 1, "窗高", "窗高度"), row(2, 1, "窗的高度", "窗高度"),
                     row(3, 2, "窗的高度", "窗高尺寸"), row(4, None, "墙", "墙"),
                     row(5, 4, "地漏", "地漏"), row(6, 5, "孔宽", "孔宽"),
                     row(7, 5, "板宽", "板宽"), row(8, 5, "板宽", "另一种表述")]
        training, test, omitted = split_originals(originals)
        self.assertEqual(omitted, {1: "conflicting_template_ids", 2: "conflicting_template_ids",
                                   3: "conflicting_template_ids", 4: "missing_template_id"})
        self.assertIn(5, {r.clause_id for r in training})
        self.assertTrue(test)
        for partition in (training, test):
            ids = {r.clause_id for r in partition}
            self.assertEqual(7 in ids, 8 in ids)

    def test_all_rewrites_trace_to_training_and_cannot_equal_a_reserved_question(self):
        originals = load_originals()
        training, test, excluded = split_originals(originals)
        by_id = {r.clause_id: r for r in training}
        reserved = {key for s in originals for key in (s.key, s.source_key)}
        self.assertEqual(len(training) + len(test) + len(excluded), len(originals))
        self.assertTrue({k for r in training for k in (r.key, r.source_key)}.isdisjoint(
            k for r in test for k in (r.key, r.source_key)))
        rows = augment(training, reserved, per_class=8)
        self.assertEqual(rows, augment(training, reserved, per_class=8))
        self.assertEqual(48, len(rows))
        self.assertEqual(len(rows), len({question_key(r.spans) for r in rows}))
        for row in rows:
            parent, donor = by_id[row.parent_id], by_id[row.donor_id]
            i = row.position - 1
            self.assertEqual((row.label, MODE[row.label]), (parent.label, MODE[donor.label]))
            self.assertNotIn(row.label, (1, 5))
            self.assertNotIn(question_key(row.spans), reserved)
            self.assertIn(row.spans[i], donor.spans)
            self.assertEqual(parent.spans[i].tag, row.spans[i].tag)
            self.assertNotEqual(parent.spans[i].text, row.spans[i].text)
            self.assertEqual(row.spans[:i] + row.spans[i+1:], parent.spans[:i] + parent.spans[i+1:])

    def test_method_preview_exports_the_split_without_fitting_classifiers(self):
        with tempfile.TemporaryDirectory() as directory, patch("train_template_classifier.fit_one") as fit:
            with redirect_stdout(StringIO()):
                run = main(["--reports", directory])
            fit.assert_not_called()
            self.assertEqual({p.name for p in run.iterdir()}, {"split.csv", "augmentations.csv", "summary.json"})
            summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
            with (run / "split.csv").open(encoding="utf-8", newline="") as stream:
                counts = Counter(row["partition"] for row in csv.DictReader(stream))
            self.assertEqual((counts["train"], counts["test"]), (summary["original_train"], summary["original_test"]))
            self.assertNotIn("overall", summary)
            config = summary["training_config"]
            self.assertEqual((config["epochs"], config["batch_size"], config["hidden_units"], config["dropout"],
                              config["learning_rate"]), (250, 2, 256, 0.2, 0.001))
            self.assertEqual(config["scheduler"], "ReduceLROnPlateau")
