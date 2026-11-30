"""从检验问题选择问询模板，沿构件的检验方法关系读取答案。"""
from inference import annotate_question
from legacy_query_helpers import Query, attribute, connect_graph, prepare_template, read_question, unpack, where_clause


def inspection_query(builder, nodes, prop, detail=""):
    path, where, params, var = builder.path(nodes)
    params["relations"] = builder.methods(prop)
    where.append("type(r) IN $relations")
    if detail:
        # 早期图谱中有些检验方法关系指回了构件部位本身。
        params["detail"] = detail
        where.append("answer.name <> $detail")
    query = path + f"\nMATCH ({var})-[r]->(answer)" + where_clause(where)
    return Query(query + "\nRETURN DISTINCT answer.name AS value, type(r) AS field", params)


def a2_method(builder, spans):
    positions, nodes = unpack(spans)
    return inspection_query(builder, nodes, attribute(spans, positions))


def a2_conditional(builder, spans):
    positions, nodes = unpack(spans, conditioned=True)
    return inspection_query(builder, nodes, attribute(spans, positions))


def a2_component(builder, spans):
    positions, nodes = unpack(spans, conditioned=True)
    if len(nodes) < 2:
        raise ValueError("部位检验模板缺少所问部位")
    detail = builder.component_term(nodes[-1])
    prop = detail + attribute(spans, positions)
    return inspection_query(builder, nodes[:-1], prop, builder.term("node", nodes[-1].name))


def a2_between(builder, spans):
    positions, nodes = unpack(spans)
    if len(nodes) < 2:
        raise ValueError("双构件检验模板需要两个构件")
    if len(nodes) >= 3:
        parent, pair = nodes[:-2], nodes[-2:]
    else:
        parent, pair = nodes[:1], nodes[1:]
    prefix = "".join(builder.component_term(n) for n in pair)
    return inspection_query(builder, parent, prefix + attribute(spans, positions))


INSPECTION_TEMPLATES = {
    5: ("A2.1 构件检验方法", a2_method),
    6: ("A2.2 带适用条件的检验方法", a2_conditional),
    7: ("A2.3 条件构件上特定部位的检验方法", a2_component),
    8: ("A2.4 两构件间量值的检验方法", a2_between),
}


def prepare_inspection(spans, index=None):
    return prepare_template("inspection", spans, INSPECTION_TEMPLATES, index)


def query_methods(question, graph_provider=None, annotator=None):
    annotate = annotator or annotate_question
    trace = prepare_inspection(annotate("inspection", question))
    graph = (graph_provider or connect_graph)()
    rows = graph.run(trace["cypher"], parameters=trace["parameters"])
    methods = sorted({str(row["value"]) for row in rows if row["value"] is not None})
    return methods, trace


def inquire(question, graph_provider=None, annotator=None):
    methods, trace = query_methods(question, graph_provider, annotator)
    output = "、".join(methods) if methods else "图谱中没有符合这些条件的记录"
    return {"output": output, "trace": trace}


if __name__ == "__main__":
    print(inquire(read_question().question)["output"])
