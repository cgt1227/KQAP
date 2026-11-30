"""查看示例的模板预测、术语匹配、Cypher 和可选的图谱查询结果。"""
import argparse
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from inference import annotate_question
from legacy_query_helpers import match_term
from 文本相似_聚类 import MatchError
from 检验方法问询 import inquire, prepare_inspection
from 质量合规性检查 import diagnose, prepare_diagnosis

PREPARE = {"diagnosis": prepare_diagnosis, "inspection": prepare_inspection}


def query_example(case, spans):
    def annotation(_mode, _question):
        return spans

    if case["mode"] == "diagnosis":
        result = diagnose(case["question"], design=case.get("design_value"), annotator=annotation)
    else:
        result = inquire(case["question"], annotator=annotation)
    return {**result["trace"], "output": result["output"]}


def main():
    # The stroke matcher warns on Latin characters in units such as mm.
    logging.getLogger("fuzzychinese._character_to_stroke").setLevel(logging.ERROR)
    parser = argparse.ArgumentParser(description="查看八个论文模板的模型预测、术语匹配和 Cypher")
    parser.add_argument("--case", type=int, choices=range(1, 9), help="只展示这个示例")
    parser.add_argument("--bert", action="store_true", help="从原句实时标注，需本地 BERT 权重")
    parser.add_argument("--graph", action="store_true", help="在配置的 Neo4j 数据库中执行查询，输出实际答案")
    parser.add_argument("--term", nargs=2, metavar=("ROLE", "WORD"), help="单独核对指定词库中的术语")
    args = parser.parse_args()
    if args.term:
        role, text = args.term
        if role not in ("node", "property", "relation", "condition"):
            parser.error("ROLE 取 node、property、relation 或 condition")
        try:
            result = match_term(role, text).record()
        except MatchError as exc:
            result = {"input": exc.text, "canonical": None, "candidates": exc.candidates,
                      "message": str(exc)}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    cases = json.loads(Path(__file__).with_name("templates.json").read_text(encoding="utf-8"))
    failures = 0
    for case in cases:
        expected = case["expected_template"]
        if args.case is not None and args.case != expected:
            continue
        mode = case["mode"]
        if args.bert:
            spans = annotate_question(mode, case["question"])
        else:
            spans = case["annotation"]
        trace = query_example(case, spans) if args.graph else PREPARE[mode](spans)
        # The expected label is consulted only after the prediction and compilation.
        failures += int(trace["template_id"] != expected)
        trace["question"] = case["question"]
        if "design_value" in case:
            trace["design_value"] = case["design_value"]
        trace["expected_template"] = expected
        trace["annotation_source"] = "bert" if args.bert else "example"
        print(json.dumps(trace, ensure_ascii=False, indent=2))
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
