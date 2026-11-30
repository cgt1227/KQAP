import json
import logging
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app import app
from data import parse_spans, question_spans
from legacy_query_helpers import QueryBuilder, connect_graph
from 文本相似_聚类 import MatchError, TermIndex, term_index
from 检验方法问询 import inquire, prepare_inspection
from 质量合规性检查 import assess, diagnose, prepare_diagnosis

CASES = json.loads((ROOT / "examples/templates.json").read_text(encoding="utf-8"))


class TemplateTests(unittest.TestCase):
    def test_model_selects_all_eight_templates_and_compiles_their_slots(self):
        expected = [
            ("keys", "弯曲矢高允许偏差"), ("keys", "铣平面第一安装孔距离允许偏差"),
            ("keys", "端部高度允许偏差"), ("relations", "坡度1%坡向应以"),
            ("relations", "弯曲矢高允许偏差检验方法是"), ("relations", "长度允许偏差检验方法是"),
            ("relations", "牛腿翘曲允许偏差检验方法是"), ("relations", "铣平面第一安装孔距离允许偏差检验方法是"),
        ]
        for case, (key, slot) in zip(CASES, expected):
            with self.subTest(case=case["expected_template"]):
                prepare = prepare_diagnosis if case["mode"] == "diagnosis" else prepare_inspection
                trace = prepare(parse_spans(case["annotation"]))
                self.assertEqual(case["expected_template"], trace["template_id"])
                self.assertIn(slot, trace["parameters"][key])
                self.assertIn("$" + key, trace["cypher"])
                self.assertNotIn(slot, trace["cypher"])

    def test_component_inspection_uses_parent_trait_and_distance_condition(self):
        case = next(case for case in CASES if case["expected_template"] == 7)
        trace = prepare_inspection(parse_spans(case["annotation"]))
        params = trace["parameters"]
        self.assertEqual(params["n0"], "钢柱")
        self.assertEqual(params["n0_traits"], ["多节"])
        self.assertEqual(params["n0_conditions"], {"牛腿端孔柱轴线距离": "大于1000mm"})
        self.assertIn("$n0_traits", trace["cypher"])
        self.assertIn("$n0_conditions", trace["cypher"])

    def test_answers_removed_from_inspection_training_examples(self):
        stem = "[柱/obj][高度/prop][允许偏差/prop][检验方法/Rprop]"
        normalize = lambda tail: question_spans("inspection", parse_spans(stem + tail))
        self.assertEqual(normalize("[是什么/cmp]"), normalize("[是/cmp][钢尺/obj]"))
        self.assertEqual(normalize("[是什么/cmp]"), normalize("[包括/cmp][观察/obj]"))

    def test_original_scripts_dispatch_by_the_predicted_template(self):
        for prepare_script, case, predicted, missing in [
            (prepare_diagnosis, CASES[0], 4, "方向模板缺少指向关系"),
            (prepare_inspection, CASES[5], 7, "部位检验模板缺少所问部位"),
        ]:
            with self.subTest(predicted=predicted), patch("train_template_classifier.predict", return_value=(predicted, 1.0)):
                with self.assertRaisesRegex(ValueError, missing):
                    prepare_script(case["annotation"])

    def test_method_name_comes_from_the_graph(self):
        question = "梁的构件倾斜度允许偏差的检验方法是什么"
        annotation = "[梁/obj]的[构件倾斜度/prop][允许偏差/prop]的[检验方法/Rprop][是什么/cmp]"
        graph = Mock()
        graph.run.return_value = [{"value": "经纬仪", "field": "构件倾斜度允许偏差检验方法是"}]
        annotator = Mock(return_value=annotation)
        data = inquire(question, graph_provider=lambda: graph, annotator=annotator)
        annotator.assert_called_once_with("inspection", question)
        trace = data["trace"]
        nodes = [s["text"] for s in trace["spans"] if s["tag"] in ("obj", "sobj")]
        self.assertEqual(nodes, ["梁"])
        self.assertEqual((trace["template_id"], trace["parameters"]["n0"], data["output"]), (5, "梁", "经纬仪"))
        graph.run.assert_called_once_with(trace["cypher"], parameters=trace["parameters"])

    def test_measurement_and_constraint_are_separate(self):
        raw = CASES[2]["annotation"].replace("2000mm", "2200mm").replace("2500mm", "2510mm")
        plan = prepare_diagnosis(parse_spans(raw))
        self.assertEqual(plan["template_id"], 3)
        self.assertEqual(plan["parameters"]["n0_conditions"], {"端部高度": "大于2200mm"})
        self.assertNotIn("端部高度", plan["parameters"]["keys"])
        self.assertEqual(plan["measurement"], "2510mm")

    def test_match_by_kind(self):
        index = term_index()
        for kind, raw, canonical in [
            ("node", "钢粱", "钢梁"), ("property", "构件倾斜度允许偏羌", "构件倾斜度允许偏差"),
            ("relation", "构件倾斜度允许偏差的检验方法是", "构件倾斜度允许偏差检验方法是"),
            ("condition", "多芇", "多节"),
        ]:
            with self.subTest(kind=kind):
                m = index.match(kind, raw)
                self.assertEqual((m.method, m.canonical), ("stroke", canonical))
                self.assertEqual(index.match(kind, canonical).method, "exact")

    def test_stroke_match_returns_the_highest_scoring_term(self):
        index = term_index()
        for kind, word, best in [
            ("node", "火星唱片", "尺量"),
            ("property", "牛腿端孔柱轴线距", "牛腿端孔柱轴线距离"),
            ("condition", "1.7mm", "1.2mm"),
        ]:
            with self.subTest(word=word):
                self.assertEqual(index.match(kind, word).canonical, best)
        self.assertRaises(MatchError, index.match, "node", "")
        empty = TermIndex({kind: [] for kind in ("node", "property", "condition", "relation")})
        self.assertRaises(MatchError, empty.match, "node", "钢梁")

    def test_attribute_precedes_deviation_for_exact_and_fuzzy_names(self):
        for prop in ("牛腿端孔柱轴线距离", "牛腿端孔柱轴线距"):
            with self.subTest(prop=prop):
                keys = QueryBuilder(term_index()).keys(prop)
                self.assertEqual(keys[:2], ["牛腿端孔柱轴线距离", "牛腿端孔柱轴线距离允许偏差"])

    def test_flask_uses_fuzzy_template_params_in_database_call(self):
        graph = Mock()
        graph.run.return_value = [{"value": "钢尺", "field": "长度允许偏差检验方法是"}]
        case = CASES[5]
        spans = parse_spans(case["annotation"].replace("钢梁", "钢粱"))
        with patch("检验方法问询.annotate_question", return_value=spans), \
             patch("检验方法问询.connect_graph", return_value=graph):
            result = app.test_client().post("/inquiry", data={"input": case["question"].replace("钢梁", "钢粱")})
        self.assertEqual(result.status_code, 200)
        data = result.get_json()
        self.assertEqual((data["trace"]["template_id"], data["output"]), (6, "钢尺"))
        self.assertEqual(data["trace"]["parameters"]["n0"], "钢梁")
        self.assertIn("stroke", [m["method"] for m in data["trace"]["terms"]])
        graph.run.assert_called_once_with(data["trace"]["cypher"], parameters=data["trace"]["parameters"])

    def test_low_scoring_term_is_queried_and_may_have_no_graph_record(self):
        spans = parse_spans(CASES[4]["annotation"].replace("平台支柱", "火星唱片"))
        graph = Mock()
        graph.run.return_value = []
        with patch("检验方法问询.annotate_question", return_value=spans), patch("检验方法问询.connect_graph", return_value=graph):
            result = app.test_client().post("/inquiry", data={"input": "问询"})
        self.assertEqual(result.status_code, 200)
        data = result.get_json()
        self.assertEqual(data["output"], "图谱中没有符合这些条件的记录")
        self.assertEqual(data["trace"]["parameters"]["n1"], "尺量")
        graph.run.assert_called_once_with(data["trace"]["cypher"], parameters=data["trace"]["parameters"])

    def test_diagnosis_annotates_returned_rules_and_uses_their_labels(self):
        case = CASES[0]
        rule = "不大于+5mm"
        row = {"value": rule, "field": "弯曲矢高允许偏差"}
        graph = Mock()
        question_tagger = Mock(return_value=parse_spans(case["annotation"]))
        for rows, annotation, expected in [
            ([row, row], "[不大于/cmp][+5mm/Rprop]", "质量合格"),
            ([row], "[不大于/prop][+5mm/Rprop]", "请核对"),
            ([], "", "没有符合"),
        ]:
            with self.subTest(annotation=annotation):
                graph.run.return_value = rows
                labels = parse_spans(annotation)
                with patch("质量合规性检查.annotate_rule", return_value=labels) as rule_tagger:
                    result = diagnose(case["question"], "18mm", lambda: graph, question_tagger)
                question_tagger.assert_called_with("diagnosis", case["question"])
                self.assertIn(expected, result["output"])
                records = result["trace"]["rule_annotations"]
                if rows:
                    rule_tagger.assert_called_once_with(rule)
                    self.assertEqual(records, [{**row, "spans": [s._asdict() for s in labels]}])
                else:
                    rule_tagger.assert_not_called()
                    self.assertEqual(records, [])

    def test_design_prompt_and_deviation_limits(self):
        rule, key = "是-3mm~+3mm", "高度允许偏差"
        spans = parse_spans("[是/cmp][-3mm~+3mm/Rprop]")
        self.assertIn("设计值", assess(rule, key, "20mm", ""))
        self.assertIn("不合格", assess(rule, key, "20mm", "50mm", spans=spans))
        self.assertIn("质量合格", assess(rule, key, "2.3cm", "20mm", spans=spans))
        self.assertIn("核对", assess(rule, key, "20%", "20mm", spans=spans))
        slope = parse_spans("[坡度/prop][1%/Rprop][坡向/prop][应以/cmp]")
        self.assertIn("不合格", assess("坡度1%坡向应以", "", "2%坡向", "", True, spans=slope))

    def test_multiple_tagged_comparisons_and_relative_limit(self):
        rule = "不小于2mm且小于10mm"
        spans = parse_spans("[不小于/cmp][2mm/obj][小于/cmp][10mm/Rprop]")
        self.assertIn("质量合格", assess(rule, "厚度", "2mm", "", spans=spans))
        self.assertIn("不合格", assess(rule, "厚度", "10mm", "", spans=spans))
        rule = "不大于l1/500且不大于5mm"
        spans = parse_spans("[不大于/cmp][l1/500/Rprop][不大于/cmp][5mm/Rprop]")
        self.assertIn("不合格", assess(rule, "长度允许偏差", "1003mm", "1000mm", spans=spans))


@unittest.skipUnless(os.getenv("KQAP_LIVE_TESTS") == "1", "需要已恢复或建好的 Neo4j 图谱和本地 BERT 权重")
class LiveGraphTests(unittest.TestCase):
    def test_eight_raw_questions_through_flask_and_neo4j(self):
        platform_rules = connect_graph().evaluate(
            "MATCH ({name: '钢平台'})-[:包含]->(n {name: '平台支柱'}) "
            "RETURN collect(DISTINCT n.弯曲矢高允许偏差)"
        )
        self.assertIn(platform_rules, (["不大于+5mm"], ["是+5mm"]))
        expected = [
            {f"质量合格（依据：{platform_rules[0]}）"}, {"质量合格（依据：是-1mm~+1mm）"},
            {"质量合格（依据：是-3mm~+3mm）"}, {"质量合格（依据：坡度1%坡向应以）"},
            {"拉线", "钢尺"}, {"钢尺"}, {"拉线", "直角尺", "钢尺"}, {"尺量", "观察"},
        ]
        client = app.test_client()
        for index, (case, wanted) in enumerate(zip(CASES, expected)):
            with self.subTest(case=case["expected_template"]):
                path = "/process" if case["mode"] == "diagnosis" else "/inquiry"
                design = case.get("design_value", "")
                response = client.post(path, data={"input": case["question"], "plan_value": design})
                self.assertEqual(response.status_code, 200)
                data = response.get_json()
                self.assertEqual(case["expected_template"], data["trace"]["template_id"])
                self.assertEqual(set(data["output"].split("、")), wanted)
                if case["mode"] == "diagnosis":
                    rules = data["trace"]["rule_annotations"]
                    self.assertTrue(rules)
                    for rule in rules:
                        self.assertIn(rule["value"], data["output"])
                        self.assertIn("cmp", {s["tag"] for s in rule["spans"]})


if __name__ == "__main__":
    logging.getLogger("fuzzychinese._character_to_stroke").setLevel(logging.ERROR)
    unittest.main()
