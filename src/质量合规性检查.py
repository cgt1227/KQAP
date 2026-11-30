"""从质量实测句选择诊断模板，查询图谱规则并判断是否合格。"""
from decimal import Decimal, InvalidOperation
import re
from unicodedata import normalize

from inference import annotate as annotate_rule, annotate_question
from legacy_query_helpers import (
    Query, attribute, connect_graph, match_term, measured, prepare_template, read_question, unpack, where_clause,
)
from 文本相似_聚类 import MatchError, TermMatch


NUMBER = r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)"
VALUE = re.compile(rf"^({NUMBER})(mm|cm|m|毫米|厘米|米|%|‰|处|个|次|块|根)?$", re.I)
EQUALITY = {"宜为", "应为", "应以", "是", "为", "采用", "=", "=="}
DIRECTION_SUFFIX = re.compile(r"(?:坡向|朝向|流向)$")
SCALE = {"mm": 1, "毫米": 1, "cm": 10, "厘米": 10, "m": 1000, "米": 1000,
         "%": Decimal("0.01"), "‰": Decimal("0.001")}


def quantity(text):
    match = VALUE.fullmatch(normalize("NFKC", text).strip())
    if not match:
        raise ValueError("无法识别数值或单位")
    unit = (match[2] or "").lower()
    dimension = "length" if unit in ("mm", "毫米", "cm", "厘米", "m", "米") else unit
    if unit in ("%", "‰"):
        dimension = "ratio"
    return Decimal(match[1]) * SCALE.get(unit, 1), dimension


def operand(text, design):
    text = text.strip().lstrip("+")
    relative = re.fullmatch(r"([+-]?)([lh]\d*|\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)", text, re.I)
    if not relative:
        return quantity(text)
    sign, numerator, denominator = relative.groups()
    if not Decimal(denominator):
        raise ValueError("规则中的分母为零")
    if numerator[0].lower() in "lh":
        if design is None:
            raise ValueError("规则包含设计尺寸变量")
        value, dim = design
    elif design is not None:
        value, dim = Decimal(numerator) * design[0], design[1]
    else:
        value, dim = Decimal(numerator), "ratio"
    return (-value if sign == "-" else value) / Decimal(denominator), dim


def compare(actual, limit, op, deviation):
    if op in ("≥", ">=", "不宜小于", "不应小于", "不应少于", "不小于", "应不小于", "大于等于", "不应低于"):
        return actual >= limit
    if op in ("≤", "<=", "不宜大于", "不应大于", "不得超过", "不超过", "不大于", "应小于等于", "小于等于"):
        return actual <= limit
    if op in ("<", "应低于", "应小于", "小于"):
        return actual < limit
    if op in (">", "大于"):
        return actual > limit
    if op in EQUALITY:
        return min(0, limit) <= actual <= max(0, limit) if deviation else actual == limit
    raise ValueError("无法识别比较符")


def tagged_constraints(spans):
    parts = [s for s in spans if s.tag in ("cmp", "Rprop") or (s.tag == "obj" and re.search(r"\d", s.text))]
    if parts and parts[-1].tag == "cmp" and all(s.tag != "cmp" for s in parts[:-1]):
        parts.insert(0, parts.pop())
    groups = []
    for span in parts:
        text = normalize("NFKC", span.text).strip()
        if span.tag == "cmp":
            groups.append((text, []))
        elif groups:
            groups[-1][1].append(text)
        else:
            raise ValueError("规则数值缺少比较符")
    if not groups or any(not values for _, values in groups):
        raise ValueError("规则标注缺少比较符或数值")
    return [(op, value) for op, values in groups for value in values]


def assess(rule, field, observed, planned, directional=False, *, spans=None):
    deviation = any(t in field + rule for t in ("允许偏差", "允许误差"))
    if deviation and not planned:
        return "请输入结构设计值"
    if spans is None:
        spans = annotate_rule(rule)
    try:
        if directional:
            observed = DIRECTION_SUFFIX.sub("", observed)
        actual, dim = quantity(observed)
        if directional and dim != "ratio":
            raise ValueError("方向关系缺少坡度单位")
        design = quantity(planned) if deviation else None
        dimensions = {d for d in (dim, design[1] if design else "") if d}
        if design is not None:
            actual -= design[0]
        checks = []
        for op, value in tagged_constraints(spans):
            if directional:
                value = DIRECTION_SUFFIX.sub("", value)
            for constraint in re.split(r"[,且]", value):
                limits = [operand(t, design) for t in re.split(r"[~～至]", constraint)]
                dimensions.update(d for _, d in limits if d)
                if len(limits) == 2 and op in EQUALITY:
                    checks.append(limits[0][0] <= actual <= limits[1][0])
                elif len(limits) == 1:
                    checks.append(compare(actual, limits[0][0], op, deviation))
                else:
                    raise ValueError("无法识别范围")
        if len(dimensions) > 1 or not checks:
            raise ValueError("单位或规则不明确")
        passed = all(checks)
    except (InvalidOperation, ValueError):
        return f"已查到规则，请核对数值表达式：{rule}"
    return ("质量合格" if passed else "质量检验不合格") + f"（依据：{rule}）"


def property_query(builder, nodes, prop, value):
    path, where, params, var = builder.path(nodes)
    keys = builder.keys(prop)
    # 同一属性可能既限定适用范围，又有单独的允许偏差字段。
    conditions = params.get(var + "_conditions", {})
    params["keys"] = [key for key in keys if key not in conditions]
    query = path + where_clause(where)
    query += f"\nWITH {var}, [k IN $keys WHERE {var}[k] IS NOT NULL] AS present"
    query += f"\nWHERE size(present) > 0\nRETURN DISTINCT {var}[head(present)] AS value, head(present) AS field"
    return Query(query, params, value)


def edge_query(builder, nodes, family, value, directed):
    if len(nodes) < 2:
        raise ValueError("关系模板需要两个构件")
    path, where, params, var = builder.path(nodes[:-1])
    target_path, target_where, target_params, _ = builder.path(nodes[-1:], prefix="target")
    params.update(target_params)
    where.extend(target_where)
    target = target_path.removeprefix("MATCH ")
    arrow = "->" if directed else "-"
    match = match_term("relation_family", family, builder.index)
    builder.log(TermMatch("relation", family, match.canonical, match.method, match.score))
    params["relations"] = builder.index.families[match.canonical]
    where.append("type(r) IN $relations")
    query = path + f"\nMATCH ({var})-[r]{arrow}{target}" + where_clause(where)
    return Query(query + "\nRETURN DISTINCT type(r) AS value, type(r) AS field", params, value)


def a1_property(builder, spans):
    positions, nodes = unpack(spans)
    return property_query(builder, nodes, attribute(spans, positions), measured(spans))


def a1_between(builder, spans):
    positions, nodes = unpack(spans)
    prop = attribute(spans, positions)
    value = measured(spans)
    if len(nodes) < 2 or not prop:
        raise ValueError("双构件模板缺少构件或关系")
    family = prop.removesuffix("允许偏差").removesuffix("允许误差")
    # 两部位间的限值也可能存为父构件的复合属性，如“铣平面第一安装孔距离允许偏差”。
    compound = "".join(builder.component_term(n) for n in nodes[-2:]) + prop
    has_compound = len(nodes) > 2 and any(
        compound + suffix in builder.index.words["property"] for suffix in ("", "允许偏差", "允许误差")
    )
    if has_compound:
        stored = property_query(builder, nodes[:-2], compound, value)
        try:
            edge = edge_query(builder, nodes, family, value, directed=False)
        except MatchError as exc:
            if exc.kind != "relation_family":
                raise
            return stored
        return Query(stored.cypher + "\nUNION\n" + edge.cypher, {**stored.params, **edge.params}, value)
    return edge_query(builder, nodes, family, value, directed=False)


def a1_conditional(builder, spans):
    positions, nodes = unpack(spans, conditioned=True)
    detail = "".join(builder.component_term(n) for n in nodes[1:])
    return property_query(builder, nodes[:1], detail + attribute(spans, positions), measured(spans))


def a1_direction(builder, spans):
    positions, nodes = unpack(spans)
    between = spans[positions[-2] + 1:positions[-1]] if len(positions) >= 2 else []
    directions = re.findall(r"坡向|朝向|流向", "".join(item.text for item in between))
    if not directions:
        raise ValueError("方向模板缺少指向关系")
    return edge_query(builder, nodes, attribute(spans, positions) + directions[-1], measured(spans), directed=True)


DIAGNOSIS_TEMPLATES = {
    1: ("A1.1 构件属性", a1_property),
    2: ("A1.2 两构件间的量值", a1_between),
    3: ("A1.3 带适用条件的属性", a1_conditional),
    4: ("A1.4 有方向的构件关系", a1_direction),
}


def prepare_diagnosis(spans, index=None):
    return prepare_template("diagnosis", spans, DIAGNOSIS_TEMPLATES, index)


def diagnose(question, design=None, graph_provider=None, annotator=None):
    question_annotator = annotator or annotate_question
    trace = prepare_diagnosis(question_annotator("diagnosis", question))
    graph = (graph_provider or connect_graph)()
    rows = graph.run(trace["cypher"], parameters=trace["parameters"])
    rules = {(str(row["value"]), str(row["field"])) for row in rows if row["value"] is not None}
    results = []
    trace["rule_annotations"] = []
    for value, field in sorted(rules):
        spans = annotate_rule(value)
        trace["rule_annotations"].append({"field": field, "value": value, "spans": [s._asdict() for s in spans]})
        results.append(assess(value, field, trace["measurement"], (design or "").strip(),
                              directional=trace["template_id"] == 4, spans=spans))
    output = "\n".join(dict.fromkeys(results)) if results else "图谱中没有符合这些条件的记录"
    return {"output": output, "trace": trace}


if __name__ == "__main__":
    args = read_question()
    print(diagnose(args.question, args.design)["output"])
