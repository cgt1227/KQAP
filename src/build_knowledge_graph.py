from legacy_query_helpers import connect_graph
from py2neo import Graph, Node, Relationship, NodeMatcher, RelationshipMatcher
import re
from hashlib import sha256



def ensure_unique_constraint(graph):
    """
    为Entity标签的name属性创建唯一性约束，适用于Neo4j 4.x及以上版本。
    """
    constraint_query = "CREATE CONSTRAINT entity_name_unique IF NOT EXISTS FOR (n:Entity) REQUIRE n.name IS UNIQUE"
    graph.run(constraint_query)


def create_or_find_node_with_conditions(graph, label, name, special_props, common_props):
    matcher = NodeMatcher(graph)

    # 节点的名称和特殊属性共同参与匹配，普通属性可更新。
    query_conditions = {"name": name}
    query_conditions.update(special_props)
    nodes = list(matcher.match(label, **query_conditions))
    if nodes:
        node = nodes[0] # 假设只有一个节点匹配所有特殊属性
        for prop, value in common_props.items():
            # 更新普通属性，这里直接设置新值，避免创建列表
            node[prop] = value
        graph.push(node)
        return node
    else:
        all_props = {**special_props, **common_props}
        new_node = Node(label, name=name, **all_props)
        graph.create(new_node)
        return new_node

# 句式1案例：[端部/obj][高度/prop][大于/cmp][2000mm/SRprop]的[焊接实腹/SRprop][钢梁/sobj]的[端部/obj][高度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
# 句式1结构：obj+prop+cmp+SRprop+SRprop+sobj+obj+prop+prop+Rprop+cmp+obj类型
def process_text1(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "")
    pattern = r"\[(?P<obj1>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<srprop1>.+?)/SRprop\]\[(?P<srprop2>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj2>.+?)/obj\]\[(?P<prop2>.+?)/prop\]\[(?P<prop3>.+?)/prop\]\[(?P<rprop>.+?)/Rprop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<obj3>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    # 捕获值含方括号时，正则可能跨过了一个标注的边界。
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        "性质": f"{data['srprop2']}",
        f"{data['obj1']}{data['prop1']}": f"{data['cmp1']}{data['srprop1']}",
    }
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    obj3_special_props = {}
    obj3_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj3_name = data['obj3']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    obj3_node = create_or_find_node_with_conditions(graph, obj3_name, obj3_name, obj3_special_props, obj3_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj1_node)
    relation_name2 = f"{data['obj2']}{data['prop2']}{data['prop3']}{data['rprop']}{data['cmp2']}"
    relationship2 = Relationship(sobj_node, relation_name2, obj3_node)
    graph.create(relationship1)
    graph.create(relationship2)
    return True

# 句式2案例：[多节/SRprop]的[钢柱/sobj]的[一节柱/obj]的[高度/prop]的[允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
# 句式2结构：SRprop+sobj+obj+prop+prop+cmp+Rprop
def process_text2(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "")
    pattern = r"\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        "性质": f"{data['SRprop']}",
    }
    sobj_common_props = {}
    obj_special_props = {}
    obj_common_props = {
        f"{data['prop1']}{data['prop2']}":f"{data['cmp']}{data['Rprop']}"
    }
    sobj_name = data['sobj']
    obj_name = data['obj']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj_node)
    graph.create(relationship1)
    return True

# 句式3案例：[墙板/sobj]的[掉角/obj][应小于等于/cmp][1处（每块板）/Rprop]
# 句式3结构：sobj+obj+cmp+Rprop
def process_text3(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<obj>.+?)/obj\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj_special_props = {}
    obj_common_props = {
        f"{data['obj']}":f"{data['cmp']}{data['Rprop']}"
    }
    sobj_name = data['sobj']
    obj_name = data['obj']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, sobj_name, obj_special_props, obj_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj_node)
    graph.create(relationship1)
    return True

# 句式4案例：[梁/obj]的[构件倾斜度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经纬仪/obj]
# 句式4结构：obj+prop+prop+Rprop+cmp+obj
def process_text4(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "")
    pattern = r"\[(?P<obj1>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop1']}{data['prop2']}{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    return True
    
# 句式5案例：[墙板/obj]的[侧向弯曲/prop][允许偏差/prop][是/cmp][1/1000/Rprop]且[小于等于/cmp][10mm/Rprop]
# 句式5结构：obj+prop+prop+cmp+Rprop+cmp+Rprop
def process_text5(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "")
    pattern = r"\[(?P<obj>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<Rprop1>.+?)/Rprop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<Rprop2>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj_special_props = {}
    obj_common_props = {
        f"{data['prop1']}{data['prop2']}":f"{data['cmp1']}{data['Rprop2']}{data['cmp2']}{data['Rprop2']}"
    }
    obj_name = data['obj']
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    return True

# 句式6案例：[墙/sobj]的[中心线/obj][对轴线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
# 句式6结构：sobj+obj+prop+prop+Rprop+cmp+obj
def process_text6(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop1']}{data['prop2']}{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    return True

# 句式7案例：[钢平台/obj]的[平台表面平面度（1m范围内）/prop][允许偏差/prop][是/cmp][+6mm/Rprop]
# 句式7结构：obj+prop+prop+cmp+Rprop
def process_text7(text, graph,sentence_number):
    text = text.replace("的", "").replace("且", "")
    pattern = r"\[(?P<obj>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj_special_props = {}
    obj_common_props = {
        f"{data['prop1']}{data['prop2']}":f"{data['cmp']}{data['Rprop']}"
    }
    obj_name = data['obj']
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    return True
    
# 句式8案例：[墙板/sobj]的[纵向裂缝/obj]的[数量/prop]的[检验方法/Rprop][是/cmp][观察/obj]
# 句式8结构：sobj+obj+prop+Rprop+cmp+obj
def process_text8(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<prop>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop']}{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    return True

# 句式9案例：[墙板/sobj]的[每一端板宽方向/ARprop]的[掉角/obj]的[检验方法/Rprop][是/cmp][尺量/obj]
# 句式9结构：sobj+ARprop+obj+prop+Rprop+cmp+obj
def process_text9(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj1>.+?)/obj\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj1_special_props = {
        f"性质": f"{data['ARprop']}"
    }
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    return True

# 句式10案例：[长度/prop][小于等于/cmp][3m/SRprop]的[墙板/sobj]的[侧面损伤/obj]的[检验方法/Rprop][是/cmp][观察/obj]
# 句式10结构：prop+cmp+SRprop+sobj+obj+Rprop+cmp+obj
def process_text10(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "")
    pattern = r"\[(?P<prop>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"{data['prop']}": f"{data['cmp1']}{data['SRprop']}"
    }
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['Rprop']}{data['cmp2']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    return True

# 句式11案例：[预制混凝土构件/sobj][钢筋套筒灌浆连接/ARprop]用的[灌浆料/obj]的[检测参数/Rprop][是/cmp][流动度/obj]
# 句式11结构：sobj+ARprop+obj+Rprop+cmp+obj
def process_text11(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj1>.+?)/obj\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj1_special_props = {
        f"性质": f"{data['ARprop']}"
    }
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    return True

# 句式12案例：[设计要求起拱/ARprop]的[焊接实腹/ARprop][钢梁/obj]的[拱度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
# 句式12结构：ARprop+ARprop+obj+prop+prop+Rprop+cmp+obj
def process_text12(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "")
    pattern = r"\[(?P<ARprop1>.+?)/ARprop\]\[(?P<ARprop2>.+?)/ARprop\]\[(?P<obj1>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj1_special_props = {
        f"性质": f"{data['ARprop1']}且{data['ARprop2']}"
    }
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop1']}{data['prop2']}{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    return True

# 句式13案例：[铝合金/sobj]的[墙模板/obj][内部尺寸安装/prop][允许偏差/prop][是/cmp][+4mm,5mm/Rprop]
# 句式13结构：sobj+obj+prop+prop+cmp+Rprop
def process_text13(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<obj>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj_special_props = {}
    obj_common_props = {
        f"{data['prop1']}{data['prop2']}": f"{data['cmp']}{data['Rprop']}"
    }
    sobj_name = data['sobj']
    obj_name = data['obj']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj_node)
    graph.create(relationship1)
    return True

# 句式14案例：[墙板/sobj]的[外表面/obj]的[表面平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][2m靠尺/Rprop]
# 句式14结构：sobj+obj+prop+prop+Rprop+cmp+obj+Rprop
def process_text14(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<Rprop1>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]\[(?P<Rprop2>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {
        f"性质": f"{data['Rprop2']}"
    }
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj1_node)
    graph.create(relationship1)
    relation_name2 = f"{data['prop1']}{data['prop2']}{data['Rprop1']}{data['cmp']}"
    relationship2 = Relationship(obj1_node, relation_name2, obj2_node)
    graph.create(relationship2)
    return True

# 句式15案例：[夹心保温/ARprop][外墙板/obj]的[保温材料厚度/prop]的[检验方法/Rprop][是/cmp][测量保温材料厚度/obj]
# 句式15结构：ARprop+obj+prop+Rprop+cmp+obj
def process_text15(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "")
    pattern = r"\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj1>.+?)/obj\]\[(?P<prop>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj1_special_props = {
        f"性质": f"{data['ARprop']}"
    }
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop']}{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    return True

# 句式16案例：[长度/prop][小于/cmp][12m/ARprop]的[楼板/obj]的[长度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
# 句式16结构：prop+cmp+ARprop+obj+prop+prop+cmp+Rprop
def process_text16(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "")
    pattern = r"\[(?P<prop>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj_special_props = {
        f"{data['prop']}": f"{data['cmp1']}{data['ARprop']}"
    }
    obj_common_props = {
        f"{data['prop1']}{data['prop2']}": f"{data['cmp2']}{data['Rprop']}"
    }
    obj_name = data['obj']
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    return True

# 句式17案例：[预埋套筒/sobj]的[螺母/obj]与[混凝土面/obj][平面高差/prop][允许偏差/prop][是/cmp][-5mm/Rprop]
# 句式17结构：sobj+obj+obj+prop+prop+cmp+Rprop
def process_text17(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("与", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<obj2>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {
        f"{data['obj1']}{data['obj2']}{data['prop1']}{data['prop2']}": f"{data['cmp']}{data['Rprop']}"
    }
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop1']}{data['prop2']}{data['cmp']}{data['Rprop']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    relation_name3 = f"包含"
    relationship3 = Relationship(sobj_node, relation_name3, obj1_node)
    graph.create(relationship3)
    return True

# 句式18案例：[长度/prop][大于/cmp][24m/SRprop]的[钢桁架/sobj]的[两端支承面/obj][最外侧/prop][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
# 句式18结构：prop+cmp+SRprop+sobj+obj+prop+prop+prop+Rprop+cmp+obj
def process_text18(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "")
    pattern = r"\[(?P<prop1>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<prop2>.+?)/prop\]\[(?P<prop3>.+?)/prop\]\[(?P<prop4>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"{data['prop1']}": f"{data['cmp1']}{data['SRprop']}"
    }
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['obj1']}{data['prop2']}{data['prop3']}{data['prop4']}{data['Rprop']}{data['cmp2']}"
    relationship1 = Relationship(sobj_node, relation_name1, obj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    return True

# 句式19案例：[不外露/SRprop]的[板/sobj]的[底面/obj]的[相邻构件平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][塞尺/Rprop]
# 句式19结构：SRprop+sobj+obj+prop+prop+Rprop+cmp+obj+Rprop
def process_text19(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "")
    pattern = r"\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<Rprop1>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]\[(?P<Rprop2>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"性质": f"{data['SRprop']}"
    }
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {
        f"性质": f"{data['Rprop2']}"
    }
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['obj1']}{data['prop1']}{data['prop2']}{data['Rprop1']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    return True

# 句式20案例：[预留孔洞/obj]的[检查数量/Rprop][是/cmp][全数检查/obj]
# 句式20结构：obj+Rprop+cmp+obj
def process_text20(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "")
    pattern = r"\[(?P<obj1>.+?)/obj\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    return True

# 句式21案例：[设计未要求起拱/ARprop]的[钢桁架/obj]的[桁架跨中拱度/prop][允许偏差/prop][是/cmp][-5m~+10mm/Rprop]
# 句式21结构：ARprop+obj+prop+prop+cmp+Rprop
def process_text21(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "")
    pattern = r"\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj_special_props = {
        f"性质": f"{data['ARprop']}"
    }
    obj_common_props = {
        f"{data['prop1']}{data['prop2']}{data['cmp']}": f"{data['Rprop']}"
    }
    obj_name = data['obj']
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    return True

# 句式22案例：[单节/SRprop]的[钢柱/sobj]的[柱底面/obj]到[柱端与桁架连接/ARprop]的[最上一个/ARprop][安装孔/obj][距离/prop][允许偏差/prop][是/cmp][-1/5000~+1/5000,-15mm~+15mm/Rprop]
# 句式22结构：SRprop+sobj+obj+ARprop+ARprop+obj+prop+prop+cmp+Rprop
def process_text22(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("到", "")
    pattern = r"\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<ARprop1>.+?)/ARprop\]\[(?P<ARprop2>.+?)/ARprop\]\[(?P<obj2>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"性质": f"{data['SRprop']}"
    }
    sobj_common_props = {
        f"{data['obj1']}{data['ARprop1']}{data['ARprop2']}{data['obj2']}{data['prop1']}{data['prop2']}": f"{data['cmp']}{data['Rprop']}"
    }
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {
        f"性质": f"{data['ARprop1']}且{data['ARprop2']}"
    }
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop1']}{data['prop2']}{data['cmp']}{data['Rprop']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    relation_name3 = f"包含"
    relationship3 = Relationship(sobj_node, relation_name3, obj2_node)
    graph.create(relationship3)
    return True

# 句式23案例：[单层/SRprop]的[柱/sobj]的[受力支托（支承面）表面/obj]至[第一/ARprop][安装孔/obj][距离/prop]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
# 句式23结构：SRprop+sobj+obj+obj+prop+prop+Rprop+cmp+obj
def process_text23(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "")
    pattern = r"\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj2>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj3>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"性质": f"{data['SRprop']}"
    }
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {
        f"性质": f"{data['ARprop']}"
    }
    obj2_common_props = {}
    obj3_special_props = {}
    obj3_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj3_name = data['obj3']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    obj3_node = create_or_find_node_with_conditions(graph, obj3_name, obj3_name, obj3_special_props, obj3_common_props)
    relation_name1 = f"{data['obj1']}{data['ARprop']}{data['obj2']}{data['prop1']}{data['prop2']}{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(sobj_node, relation_name1, obj3_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    relation_name3 = f"包含"
    relationship3 = Relationship(sobj_node, relation_name3, obj2_node)
    graph.create(relationship3)
    return True

# 句式24案例：[现场淋水检测时/SRprop]的[外墙板/sobj]的[淋水管线/obj]的[离墙距离/prop][不宜大于/cmp][150mm/Rprop]
# 句式24结构：SRprop+sobj+obj+prop+cmp+Rprop
def process_text24(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "")
    pattern = r"\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj>.+?)/obj\]\[(?P<prop>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"性质": f"{data['SRprop']}"
    }
    sobj_common_props = {}
    obj_special_props = {}
    obj_common_props = {
        f"{data['prop']}": f"{data['cmp']}{data['Rprop']}"
    }
    sobj_name = data['sobj']
    obj_name = data['obj']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj_node)
    graph.create(relationship1)
    return True

# 句式25案例：[多节/SRprop]的[钢柱/sobj]的[柱身/obj][弯曲矢高/prop][允许偏差/prop][是/cmp][l1/5000/Rprop]且[不大于/cmp][5mm/Rprop]
# 句式25结构：SRprop+sobj+obj+prop+prop+cmp+Rprop+cmp+Rprop
def process_text25(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "")
    pattern = r"\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<Rprop1>.+?)/Rprop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<Rprop2>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"性质": f"{data['SRprop']}"
    }
    sobj_common_props = {}
    obj_special_props = {}
    obj_common_props = {
        f"{data['prop1']}{data['prop2']}": f"{data['cmp1']}{data['Rprop1']}{data['cmp2']}{data['Rprop2']}"
    }
    sobj_name = data['sobj']
    obj_name = data['obj']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj_node)
    graph.create(relationship1)
    return True

# 句式26案例：[实腹/SRprop]的[梁/sobj]的[两端最外侧/ARprop][安装孔/obj][距离/prop][允许偏差/prop][是/cmp][观察/obj]
# 句式26结构：SRprop+sobj+ARprop+obj+prop+prop+cmp+obj
def process_text26(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "")
    pattern = r"\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj1>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"性质": f"{data['SRprop']}"
    }
    sobj_common_props = {}
    obj1_special_props = {
        f"性质": f"{data['ARprop']}"
    }
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['ARprop']}{data['obj1']}{data['prop1']}{data['prop2']}{data['cmp']}"
    relationship1 = Relationship(sobj_node, relation_name1, obj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    return True

# 句式27案例：[牛腿端孔/obj]到[柱轴线/obj][距离/prop][大于/cmp][1000mm/SRprop]的[多节/SRprop][钢柱/sobj]的[牛腿翘曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
# 句式27结构：obj+obj+prop+cmp+SRprop+SRprop+sobj+prop+prop+Rprop+cmp+obj
def process_text27(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<obj1>.+?)/obj\]\[(?P<obj2>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<SRprop1>.+?)/SRprop\]\[(?P<SRprop2>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<prop2>.+?)/prop\]\[(?P<prop3>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<obj3>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"性质": f"{data['SRprop2']}",
        f"{data['obj1']}{data['obj2']}{data['prop1']}": f"{data['cmp1']}{data['SRprop1']}"
    }
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    obj3_special_props = {}
    obj3_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj3_name = data['obj3']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    obj3_node = create_or_find_node_with_conditions(graph, obj3_name, obj3_name, obj3_special_props, obj3_common_props)
    relation_name1 = f"{data['prop2']}{data['prop3']}{data['Rprop']}{data['cmp2']}"
    relationship1 = Relationship(sobj_node, relation_name1, obj3_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    relation_name3 = f"包含"
    relationship3 = Relationship(sobj_node, relation_name3, obj2_node)
    graph.create(relationship3)
    return True

# 句式28案例：[混凝土/obj][强度/prop]的[检查数量/Rprop][是/cmp][全数检查/obj]
# 句式28结构：obj+prop+Rprop+cmp+obj
def process_text28(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<obj1>.+?)/obj\]\[(?P<prop>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop']}{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    return True

# 句式29案例：[桁架/sobj]的[受力支托（支承面）表面/obj]至[第一/ARprop][安装孔/obj][距离/prop]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
# 句式29结构：sobj+obj+ARprop+obj+prop+prop+Rprop+cmp+obj
def process_text29(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj2>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj3>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {
        f"性质": f"{data['ARprop']}"
    }
    obj2_common_props = {}
    obj3_special_props = {}
    obj3_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj3_name = data['obj3']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    obj3_node = create_or_find_node_with_conditions(graph, obj3_name, obj3_name, obj3_special_props, obj3_common_props)
    relation_name1 = f"{data['obj1']}{data['ARprop']}{data['obj2']}{data['prop1']}{data['prop2']}{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(sobj_node, relation_name1, obj3_node)
    graph.create(relationship1)
    relation_name2 = f"{data['prop1']}{data['prop2']}{data['Rprop']}{data['cmp']}"
    relationship2 = Relationship(obj1_node, relation_name2, obj2_node)
    graph.create(relationship2)
    return True

# 句式30案例：[高度/prop][小于等于/cmp][10m/ARprop]的[单层/ARprop][柱/obj]的[柱轴线垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经维仪/obj]
# 句式30结构：prop+cmp+ARprop+ARprop+obj+prop+prop+Rprop+cmp+obj
def process_text30(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<prop1>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<ARprop1>.+?)/ARprop\]\[(?P<ARprop2>.+?)/ARprop\]\[(?P<obj1>.+?)/obj\]\[(?P<prop2>.+?)/prop\]\[(?P<prop3>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj1_special_props = {
        f"{data['prop1']}": f"{data['cmp1']}{data['ARprop1']}",
        f"性质": f"{data['ARprop2']}"
    }
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop2']}{data['prop3']}{data['Rprop']}{data['cmp2']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    return True

# 句式31案例：[试件框/sobj][洞口/obj]的[高/prop][不宜小于/cmp][3600mm/Rprop]
# 句式31结构：sobj+obj+prop+cmp+Rprop
def process_text31(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<obj>.+?)/obj\]\[(?P<prop>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj_special_props = {}
    obj_common_props = {
        f"{data['prop']}": f"{data['cmp']}{data['Rprop']}"
    }
    obj_name = data['obj']
    sobj_name = data['sobj']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj_node)
    graph.create(relationship1)
    return True

# 句式32案例：[长度/prop][大于等于/cmp][12m/ARprop]且[小于/cmp][18m/ARprop]的[楼板/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
# 句式32结构：prop+cmp+ARprop+ARprop+obj+prop+prop+Rprop+cmp+obj+Rprop
def process_text32(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<prop1>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<ARprop1>.+?)/ARprop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<ARprop2>.+?)/ARprop\]\[(?P<obj1>.+?)/obj\]\[(?P<prop2>.+?)/prop\]\[(?P<prop3>.+?)/prop\]\[(?P<Rprop1>.+?)/Rprop\]\[(?P<cmp3>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]\[(?P<Rprop2>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj1_special_props = {
        f"{data['prop1']}": f"{data['cmp1']}{data['ARprop1']}{data['cmp2']}{data['ARprop2']}"
    }
    obj1_common_props = {}
    obj2_special_props = {
        f"性质": f"{data['Rprop2']}"
    }
    obj2_common_props = {}
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop2']}{data['prop3']}{data['Rprop1']}{data['cmp3']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    return True

# 句式33案例：[预埋套筒/sobj]的[螺母/obj]与[混凝土面/obj][平面高差/prop][允许偏差/prop][是/cmp][-5mm/Rprop]
# 句式33结构：sobj+obj+obj+prop+prop+cmp+Rprop
def process_text33(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<obj2>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {
        f"{data['obj1']}{data['obj2']}{data['prop1']}{data['prop2']}": f"{data['cmp']}{data['Rprop']}"
    }
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop1']}{data['prop2']}{data['cmp']}{data['Rprop']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    relation_name3 = f"包含"
    relationship3 = Relationship(sobj_node, relation_name3, obj2_node)
    graph.create(relationship3)
    return True

# 句式34案例：[多节/ARprop][柱/obj]的[全高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经维仪/obj]
# 句式34结构：ARprop+obj+prop+Rprop+cmp+obj
def process_text34(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj1>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj1_special_props = {
        f"性质": f"{data['ARprop']}"
    }
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop1']}{data['prop2']}{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    return True

# 句式35案例：[壁厚/prop][小于等于/cmp][1.2mm/ARprop]的[金属管/obj]的[位置/prop][不应/cmp][预埋在装配式构件内/Rprop]
# 句式35结构：prop+cmp+ARprop+obj+prop+cmp+Rprop
def process_text35(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<prop1>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj>.+?)/obj\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj_special_props = {
        f"性质": f"{data['ARprop']}",
        f"{data['prop1']}": f"{data['cmp1']}{data['ARprop']}"
    }
    obj_common_props = {
        f"{data['prop2']}": f"{data['cmp2']}{data['Rprop']}"
    }
    obj_name = data['obj']
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    return True

# 句式36案例：[现场淋水检测时/SRprop]的[外墙板/sobj]的[淋水管线/sobj]的[淋水孔/obj]的[孔距/prop][宜为/cmp][180mm~220mm/Rprop]
# 句式36结构：SRprop+sobj+sobj+obj+prop+cmp+Rprop
def process_text36(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj1>.+?)/sobj\]\[(?P<sobj2>.+?)/sobj\]\[(?P<obj>.+?)/obj\]\[(?P<prop>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj1_special_props = {
        f"性质": f"{data['SRprop']}"
    }
    sobj1_common_props = {}
    sobj2_special_props = {}
    sobj2_common_props = {}
    obj_special_props = {}
    obj_common_props = {
        f"{data['prop']}": f"{data['cmp']}{data['Rprop']}"
    }
    sobj1_name = data['sobj1']
    sobj2_name = data['sobj2']
    obj_name = data['obj']
    sobj1_node = create_or_find_node_with_conditions(graph, sobj1_name, sobj1_name, sobj1_special_props, sobj1_common_props)
    sobj2_node = create_or_find_node_with_conditions(graph, sobj2_name, sobj2_name, sobj2_special_props, sobj2_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj1_node, relation_name1, sobj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj2_node, relation_name2, obj_node)
    graph.create(relationship2)
    return True

# 句式37案例：[长度/prop][大于/cmp][24m/SRprop]的[钢桁架/sobj]的[桁架最外端/ARprop][两个孔/obj][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
# 句式37结构：prop+cmp+SRprop+sobj+ARprop+obj+prop+prop+Rprop+cmp+obj
def process_text37(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<prop1>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj1>.+?)/obj\]\[(?P<prop2>.+?)/prop\]\[(?P<prop3>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"{data['prop1']}{data['cmp1']}": f"{data['SRprop']}"
    }
    sobj_common_props = {}
    obj1_special_props = {
        f"性质": f"{data['ARprop']}"
    }
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj1_node)
    graph.create(relationship1)
    relation_name2 = f"{data['prop2']}{data['prop3']}{data['cmp2']}"
    relationship2 = Relationship(obj1_node, relation_name2, obj2_node)
    graph.create(relationship2)
    return True

# 句式38案例：[管线集成工程/sobj]的[楼板和墙板内并列敷设/ARprop]的[导管/obj][管距/prop][不应小于/cmp][25mm/Rprop]
# 句式38结构：sobj+ARprop+obj+prop+cmp+Rprop
def process_text38(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj>.+?)/obj\]\[(?P<prop>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj_special_props = {
        f"性质": f"{data['ARprop']}"
    }
    obj_common_props = {
        f"{data['prop']}": f"{data['cmp']}{data['Rprop']}"
    }
    sobj_name = data['sobj']
    obj_name = data['obj']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj_node)
    graph.create(relationship1)
    return True

# 句式39案例：[高度/prop][大于/cmp][10m/ARprop]的[单层/ARprop][柱/obj]的[柱轴线垂直度/prop][允许偏差/prop][是/cmp][h/1000/Rprop]且[不应大于/cmp][25mm/Rprop]
# 句式39结构：prop+cmp+ARprop+ARprop+obj+prop+prop+cmp+Rprop+cmp+Rprop
def process_text39(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<prop1>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<ARprop1>.+?)/ARprop\]\[(?P<ARprop2>.+?)/ARprop\]\[(?P<obj>.+?)/obj\]\[(?P<prop2>.+?)/prop\]\[(?P<prop3>.+?)/prop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<Rprop1>.+?)/Rprop\]\[(?P<cmp3>.+?)/cmp\]\[(?P<Rprop2>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj_special_props = {
        f"{data['prop1']}": f"{data['cmp1']}{data['ARprop1']}",
        f"性质": f"{data['ARprop2']}"
    }
    obj_common_props = {
        f"{data['prop2']}{data['prop3']}": f"{data['cmp2']}{data['Rprop1']}{data['cmp3']}{data['Rprop2']}"
    }
    obj_name = data['obj']
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    return True

# 句式40案例：[长度/prop][小于等于/cmp][3m/SRprop]的[墙板/sobj]的[侧面损伤/obj][应小于/cmp][2处/Rprop]
# 句式40结构：prop+cmp+SRprop+sobj+obj+cmp+Rprop
def process_text40(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<prop>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj>.+?)/obj\]\[(?P<cmp2>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"{data['prop']}": f"{data['cmp1']}{data['SRprop']}"
    }
    sobj_common_props = {}
    obj_special_props = {}
    obj_common_props = {
        f"{data['obj']}": f"{data['cmp2']}{data['Rprop']}"
    }
    sobj_name = data['sobj']
    obj_name = data['obj']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj_node)
    graph.create(relationship1)
    return True

# 句式41案例：[单节/SRprop]的[钢柱/sobj]的[柱身/obj][弯曲矢高/prop][允许误差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
# 句式41结构：SRprop+sobj+obj+prop+prop+Rprop+cmp+obj
def process_text41(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"性质": f"{data['SRprop']}"
    }
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop1']}{data['prop2']}{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(sobj_node, relation_name1, obj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    return True

# 句式42案例：[墙板/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
# 句式42结构：obj+prop+prop+Rprop+cmp+obj+Rprop
def process_text42(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<obj1>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<Rprop1>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]\[(?P<Rprop2>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {
        f"性质": f"{data['Rprop2']}"
    }
    obj2_common_props = {}
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop1']}{data['prop2']}{data['Rprop1']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    return True

# 句式43案例：[墙板/sobj]的[每一端板宽方向/ARprop]的[掉角/obj][应小于等于/cmp][150mm/Rprop]
# 句式43结构：sobj+ARprop+obj+cmp+Rprop
def process_text43(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj>.+?)/obj\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj_special_props = {
        f"性质": f"{data['ARprop']}"
    }
    obj_common_props = {
        f"{data['obj']}": f"{data['cmp']}{data['Rprop']}"
    }
    sobj_name = data['sobj']
    obj_name = data['obj']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj_node)
    graph.create(relationship1)
    return True

# 句式44案例：[长度/prop][小于/cmp][12m/ARprop]的[柱/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
# 句式44结构：prop+cmp+ARprop+obj+prop+prop+Rprop+cmp+obj+Rprop
def process_text44(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<prop1>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj1>.+?)/obj\]\[(?P<prop2>.+?)/prop\]\[(?P<prop3>.+?)/prop\]\[(?P<Rprop1>.+?)/Rprop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]\[(?P<Rprop2>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj1_special_props = {
        f"{data['prop1']}": f"{data['cmp1']}{data['ARprop']}"
    }
    obj1_common_props = {}
    obj2_special_props = {
        f"性质": f"{data['Rprop2']}"
    }
    obj2_common_props = {}
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop2']}{data['prop3']}{data['Rprop1']}{data['cmp2']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    return True

# 句式45案例：[长度/prop][小于等于/cmp][6m/ARprop]的[墙/obj]的[构件垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
# 句式45结构：prop+cmp+ARprop+obj+prop+prop+Rprop+cmp+obj
def process_text45(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<prop1>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj1>.+?)/obj\]\[(?P<prop2>.+?)/prop\]\[(?P<prop3>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj1_special_props = {
        f"{data['prop1']}": f"{data['cmp1']}{data['ARprop']}"
    }
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop2']}{data['prop3']}{data['Rprop']}{data['cmp2']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    return True

# 句式46案例：[端部/obj][有/cmp][凸缘支座板/SRprop]的[焊接实腹/SRprop][钢梁/sobj]的[长度/prop][允许偏差/prop][是/cmp][-5mm~0mm/Rprop]
# 句式46结构：obj+cmp+SRprop+SRprop+sobj+prop+prop+cmp+Rprop
def process_text46(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<obj>.+?)/obj\]\[(?P<cmp1>.+?)/cmp\]\[(?P<SRprop1>.+?)/SRprop\]\[(?P<SRprop2>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"{data['obj']}": f"{data['cmp1']}{data['SRprop1']}",
        f"性质": f"{data['SRprop2']}"
    }
    sobj_common_props = {
        f"{data['prop1']}{data['prop2']}": f"{data['cmp2']}{data['Rprop']}"
    }
    obj_special_props = {}
    obj_common_props = {}
    sobj_name = data['sobj']
    obj_name = data['obj']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj_node)
    graph.create(relationship1)
    return True

# 句式47案例：[长度/prop][大于等于/cmp][12m/ARprop]且[小于/cmp][18m/ARprop]的[墙板/obj]的[长度/prop][允许偏差/prop][是/cmp][-10mm~+10mm/Rprop]
# 句式47结构：prop+cmp+ARprop+cmp+ARprop+obj+prop+prop+cmp+Rprop
def process_text47(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<prop1>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<ARprop1>.+?)/ARprop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<ARprop2>.+?)/ARprop\]\[(?P<obj>.+?)/obj\]\[(?P<prop2>.+?)/prop\]\[(?P<prop3>.+?)/prop\]\[(?P<cmp3>.+?)/cmp\]\[(?P<Rprop1>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj_special_props = {
        "性质": data['ARprop2'],
        f"{data['prop1']}": f"{data['cmp1']}{data['ARprop1']}{data['cmp2']}{data['ARprop2']}",
    }
    obj_common_props = {
        f"{data['prop2']}{data['prop3']}": f"{data['cmp3']}{data['Rprop1']}"
    }
    obj_name = data['obj']
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    return True

# 句式48案例：[多节/SRprop]的[钢柱/sobj]的[牛腿端孔/obj]到[柱轴线/obj][距离/prop][允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
# 句式48结构：SRprop+sobj+obj+obj+prop+prop+cmp+Rprop
def process_text48(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<obj2>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"性质": f"{data['SRprop']}"
    }
    sobj_common_props = {
        f"{data['obj1']}{data['obj2']}{data['prop1']}{data['prop2']}": f"{data['cmp']}{data['Rprop']}"
    }
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj1_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj2_node)
    graph.create(relationship2)
    relation_name3 = f"{data['prop1']}{data['prop2']}{data['cmp']}{data['Rprop']}"
    relationship3 = Relationship(obj1_node, relation_name3, obj2_node)
    graph.create(relationship3)
    return True

# 句式49案例：[预制混凝土构件/sobj][钢筋浆锚连接/ARprop]用的[灌浆料/obj]的[一个检验批/Rprop][是/cmp][按进场批次每50t/Rprop]
# 句式49结构：sobj+ARprop+obj+Rprop++cmp+Rprop
def process_text49(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj>.+?)/obj\]\[(?P<Rprop1>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop2>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj_special_props = {
        f"性质": f"{data['ARprop']}"
    }
    obj_common_props = {
        f"{data['Rprop1']}": f"{data['cmp']}{data['Rprop2']}"
    }
    sobj_name = data['sobj']
    obj_name = data['obj']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj_node)
    graph.create(relationship1)
    return True

# 句式50案例：[多节/SRprop][柱/sobj]的[单节柱/obj]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
# 句式50结构：SRprop+sobj+obj+prop+Rprop+cmp+obj
def process_text50(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<prop>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"性质": f"{data['SRprop']}"
    }
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj1_node)
    graph.create(relationship1)
    relation_name2 = f"{data['prop']}{data['Rprop']}{data['cmp']}"
    relationship2 = Relationship(obj1_node, relation_name2, obj2_node)
    graph.create(relationship2)
    return True

# 句式51案例：[管线集成工程/sobj]的[管道/obj][预埋位置/prop][距离/prop][结构连接部位/obj][不小于/cmp][300mm/Rprop]
# 句式51结构：sobj+obj+prop+prop+obj+cmp+Rprop
def process_text51(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<obj2>.+?)/obj\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {
        f"{data['prop1']}{data['prop2']}{data['obj2']}": f"{data['cmp']}{data['Rprop']}"
    }
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj1_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj2_node)
    graph.create(relationship2)
    relation_name3 = f"{data['prop1']}{data['prop2']}{data['cmp']}{data['Rprop']}"
    relationship3 = Relationship(obj1_node, relation_name3, obj2_node)
    graph.create(relationship3)
    return True

# 句式52案例：[牛腿端孔/obj]到[柱轴线/prop][距离/prop][大于/cmp][1000mm/SRprop]的[多节/SRprop][钢柱/sobj]的[牛腿翘曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
# 句式52结构：obj+prop+prop+cmp+SRprop+SRprop+sobj+prop+prop+Rprop+cmp+obj
def process_text52(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<obj1>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<SRprop1>.+?)/SRprop\]\[(?P<SRprop2>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<prop3>.+?)/prop\]\[(?P<prop4>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"{data['obj1']}{data['prop1']}{data['prop2']}": f"{data['cmp1']}{data['SRprop1']}",
        f"性质": f"{data['SRprop2']}"
    }
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj1_node)
    graph.create(relationship1)
    relation_name2 = f"{data['prop3']}{data['prop4']}{data['Rprop']}{data['cmp2']}"
    relationship2 = Relationship(sobj_node, relation_name2, obj2_node)
    graph.create(relationship2)
    return True

# 句式53案例：[长度/prop][大于/cmp][24m/SRprop]的[钢桁架/sobj]的[两端支承面/obj][最外侧/prop][距离/prop][允许偏差/prop][是/cmp][-10mm~+5mm/Rprop]
# 句式53结构：prop+cmp+SRprop+sobj+obj++prop+prop+prop+cmp+Rprop
def process_text53(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<prop1>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj>.+?)/obj\]\[(?P<prop2>.+?)/prop\]\[(?P<prop3>.+?)/prop\]\[(?P<prop4>.+?)/prop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"{data['prop1']}{data['cmp1']}": f"{data['SRprop']}"
    }
    sobj_common_props = {
        f"{data['obj']}{data['prop2']}{data['prop3']}{data['prop4']}": f"{data['cmp2']}{data['Rprop']}"
    }
    obj_special_props = {}
    obj_common_props = {
        f"{data['prop2']}{data['prop3']}{data['prop4']}": f"{data['cmp2']}{data['Rprop']}"
    }
    sobj_name = data['sobj']
    obj_name = data['obj']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj_node)
    graph.create(relationship1)
    return True

# 句式54案例：[钢板/ARprop][剪力墙/obj][对口错边/prop]的[允许偏差/prop][是/cmp][t/5/Rprop]且[不应大于/cmp][3mm/Rprop]
# 句式54结构：ARprop+obj+prop+prop+cmp+Rprop+cmp+Rprop
def process_text54(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "")
    pattern = r"\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<Rprop1>.+?)/Rprop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<Rprop2>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj_special_props = {
        f"性质": f"{data['ARprop']}"
    }
    obj_common_props = {
        f"{data['prop1']}{data['prop2']}": f"{data['cmp1']}{data['Rprop1']}{data['cmp2']}{data['Rprop2']}"
    }
    obj_name = data['obj']
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    return True

# 句式55案例：[线盒/obj]与[混凝土面/obj][平面高差/prop][允许偏差/prop][是/cmp][-5mm/Rprop]
# 句式55结构：obj+obj+prop+prop+cmp+Rprop
def process_text55(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "")
    pattern = r"\[(?P<obj1>.+?)/obj\]\[(?P<obj2>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj1_special_props = {}
    obj1_common_props = {
        f"{data['obj2']}{data['prop1']}{data['prop2']}": f"{data['cmp']}{data['Rprop']}"
    }
    obj2_special_props = {}
    obj2_common_props = {}
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop1']}{data['prop2']}{data['cmp']}{data['Rprop']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    return True

# 句式56案例：[墙板/sobj]的[侧面损伤/obj]的[检验方法/Rprop][是/cmp][观察/obj]
# 句式56结构：sobj+obj+Rprop+cmp+obj
def process_text56(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    return True

# 句式57案例：[卫生间/sobj]的[地面/obj][坡度/prop][应以/cmp][1%坡向/Rprop][地漏/obj]
# 句式57结构：sobj+obj+prop+cmp+Rprop+obj
def process_text57(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<prop>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {
        f"{data['prop']}": f"{data['cmp']}{data['Rprop']}{data['obj2']}"
    }
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop']}{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    return True

# 句式58案例：[多节/SRprop]的[钢柱/sobj]的[牛腿端孔/obj]到[柱轴线/obj][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
# 句式58结构：SRprop+sobj+obj+obj+prop+prop+Rprop+cmp+obj
def process_text58(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "")
    pattern = r"\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<obj2>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj3>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"性质": f"{data['SRprop']}"
    }
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    obj3_special_props = {}
    obj3_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj3_name = data['obj3']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    obj3_node = create_or_find_node_with_conditions(graph, obj3_name, obj3_name, obj3_special_props, obj3_common_props)
    relation_name1 = f"{data['obj2']}{data['prop1']}{data['prop2']}{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj3_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    relation_name3 = f"包含"
    relationship3 = Relationship(sobj_node, relation_name3, obj2_node)
    graph.create(relationship3)
    return True

# 句式59案例：[有吊车梁/ARprop]的[单层/ARprop][柱/obj]的[柱基准点标高/prop][允许偏差/prop][是/cmp][-5mm~+3mm/Rprop]
# 句式59结构：ARprop+ARprop+obj+prop+prop+cmp+Rprop
def process_text59(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "")
    pattern = r"\[(?P<ARprop1>.+?)/ARprop\]\[(?P<ARprop2>.+?)/ARprop\]\[(?P<obj>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj_special_props = {
        f"性质": f"{data['ARprop1']}且{data['ARprop2']}"
    }
    obj_common_props = {
        f"{data['prop1']}{data['prop2']}": f"{data['cmp']}{data['Rprop']}"
    }
    obj_name = data['obj']
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    return True

# 句式60案例：[管线集成工程/sobj]的[管道/sobj][穿过有结构变型的承重墙、梁或围护构件等时/SRprop][预留洞口/obj]的[余量尺寸/prop][不应小于/cmp][0.15m/Rprop]
# 句式60结构：sobj+sobj+SRprop+obj+prop+cmp+Rprop
def process_text60(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "")
    pattern = r"\[(?P<sobj1>.+?)/sobj\]\[(?P<sobj2>.+?)/sobj\]\[(?P<SRprop>.+?)/SRprop\]\[(?P<obj>.+?)/obj\]\[(?P<prop>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj1_special_props = {}
    sobj1_common_props = {}    
    sobj2_special_props = {
        f"性质": f"{data['SRprop']}"
    }
    sobj2_common_props = {}
    obj_special_props = {}
    obj_common_props = {
        f"{data['prop']}": f"{data['cmp']}{data['Rprop']}"
    }
    sobj1_name = data['sobj1']
    sobj2_name = data['sobj2']
    obj_name = data['obj']
    sobj1_node = create_or_find_node_with_conditions(graph, sobj1_name, sobj1_name, sobj1_special_props, sobj1_common_props)
    sobj2_node = create_or_find_node_with_conditions(graph, sobj2_name, sobj2_name, sobj2_special_props, sobj2_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj1_node, relation_name1, sobj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj2_node, relation_name2, obj_node)
    graph.create(relationship2)
    return True

# 句式61案例：[给排水管线/obj]和[电气管线/obj]的[敷设间距/prop][应不小于/cmp][200mm/Rprop]
# 句式61结构：obj+obj+prop+cmp+Rprop
def process_text61(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<obj1>.+?)/obj\]\[(?P<obj2>.+?)/obj\]\[(?P<prop>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj1_special_props = {}
    obj1_common_props = {}    
    obj2_special_props = {}
    obj2_common_props = {}
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop']}{data['cmp']}{data['Rprop']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    return True

# 句式62案例：[多节/SRprop][柱/sobj]的[单节柱/obj]的[允许偏差/prop][是/cmp][h/1000/Rprop]且[不应大于/cmp][10mm/Rprop]
# 句式62结构：obj+obj+prop+cmp+Rprop
def process_text62(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj>.+?)/obj\]\[(?P<prop>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<Rprop1>.+?)/Rprop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<Rprop2>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"性质": f"{data['SRprop']}"
    }
    sobj_common_props = {}
    obj_special_props = {}
    obj_common_props = {
        f"{data['prop']}": f"{data['cmp1']}{data['Rprop1']}{data['cmp2']}{data['Rprop2']}"
    }    
    sobj_name = data['sobj']
    obj_name = data['obj']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj_node)
    graph.create(relationship1)
    return True

# 句式63案例：[热箱/sobj]的[外壁/obj]和[周边壁面/obj]的[距离/prop][不小于/cmp][1000mm/Rprop]
# 句式63结构：sobj+obj+obj+prop+cmp+Rprop
def process_text63(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<obj2>.+?)/obj\]\[(?P<prop>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}    
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop']}{data['cmp']}{data['Rprop']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    relation_name3 = f"包含"
    relationship3 = Relationship(sobj_node, relation_name3, obj2_node)
    graph.create(relationship3)
    return True

# 句式64案例：[端部/obj][有/cmp][凸缘支座板/obj]的[焊接实腹/SRprop][钢梁/sobj]的[长度/prop][允许偏差/prop][是/cmp][-5mm~0mm/Rprop]
# 句式64结构：obj+cmp+obj+SRprop+sobj+prop+prop+cmp+Rprop
def process_text64(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<obj1>.+?)/obj\]\[(?P<cmp1>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"性质": f"{data['SRprop']}且{data['obj1']}{data['cmp1']}{data['obj2']}"
    }
    sobj_common_props = {
        f"{data['prop1']}{data['prop2']}": f"{data['cmp2']}{data['Rprop']}"
    }
    obj1_special_props = {
        f"性质": f"{data['cmp1']}{data['obj2']}"
    }
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}    
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj1_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj2_node)
    graph.create(relationship2)
    return True

# 句式65案例：[多节/SRprop]的[钢柱/sobj]的[铣平面/obj]到[第一排/ARprop][安装孔/obj][距离/prop][允许偏差/prop][是/cmp][-1mm~+1mm/Rprop]
# 句式65结构：SRprop+sobj+obj+obj+prop+prop+cmp+Rprop
def process_text65(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj2>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"性质": f"{data['SRprop']}"
    }
    sobj_common_props = {
        f"{data['obj1']}{data['ARprop']}{data['obj2']}{data['prop1']}{data['prop2']}": f"{data['cmp']}{data['Rprop']}"
    }
    obj1_special_props = {}
    obj1_common_props = {
        f"{data['ARprop']}{data['obj2']}{data['prop1']}{data['prop2']}": f"{data['cmp']}{data['Rprop']}"
    }
    obj2_special_props = {
        f"性质": f"{data['ARprop']}"
    }
    obj2_common_props = {}    
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop1']}{data['prop2']}{data['cmp']}{data['Rprop']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    relation_name3 = f"包含"
    relationship3 = Relationship(sobj_node, relation_name3, obj2_node)
    graph.create(relationship3)
    return True

# 句式66案例：[热箱/obj]的[进深尺寸/prop][不宜小于/cmp][1500mm/Rprop]
# 句式66结构：obj+prop+cmp+Rprop
def process_text66(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<obj>.+?)/obj\]\[(?P<prop>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj_special_props = {}
    obj_common_props = {
        f"{data['prop']}": f"{data['cmp']}{data['Rprop']}"
    } 
    obj_name = data['obj']
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    return True

# 句式67案例：[牛腿端孔/obj]到[柱轴线/obj][距离/prop][大于/cmp][1000mm/SRprop]的[多节/SRprop]的[钢柱/sobj]的[牛腿翘曲/prop][允许偏差/prop][是/cmp][+3mm/Rprop]
# 句式67结构：obj+obj+prop+cmp+SRprop+SRprop+sobj+prop+prop+Rprop
def process_text67(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<obj1>.+?)/obj\]\[(?P<obj2>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<SRprop1>.+?)/SRprop\]\[(?P<SRprop2>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<prop2>.+?)/prop\]\[(?P<prop3>.+?)/prop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"{data['obj1']}{data['obj2']}{data['prop1']}": f"{data['cmp1']}{data['SRprop1']}",
        f"性质": f"{data['SRprop2']}"
    }
    sobj_common_props = {
        f"{data['prop2']}{data['prop3']}": f"{data['cmp2']}{data['Rprop']}"
    } 
    obj1_special_props = {}
    obj1_common_props = {} 
    obj2_special_props = {}
    obj2_common_props = {} 
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj1_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj2_node)
    graph.create(relationship2)
    return True

# 句式68案例：[端部/obj][有/cmp][凸缘支座板/obj]的[焊接实腹/SRprop][钢梁/sobj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
# 句式68结构：obj+cmp+obj+SRprop+sobj+prop+prop+Rprop+cmp+obj
def process_text68(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<obj1>.+?)/obj\]\[(?P<cmp1>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<obj3>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"性质": f"{data['SRprop']}且{data['obj1']}{data['cmp1']}{data['obj2']}"
    }
    sobj_common_props = {}
    obj1_special_props = {
        f"性质": f"{data['cmp1']}{data['obj2']}"
    }
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    obj3_special_props = {}
    obj3_common_props = {}    
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj3_name = data['obj3']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    obj3_node = create_or_find_node_with_conditions(graph, obj3_name, obj3_name, obj3_special_props, obj3_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj1_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj2_node)
    graph.create(relationship2)
    relation_name3 = f"{data['prop1']}{data['prop2']}{data['Rprop']}{data['cmp2']}"
    relationship3 = Relationship(sobj_node, relation_name3, obj3_node)
    graph.create(relationship3)
    return True

# 句式69案例：[高度/prop][小于等于/cmp][10m/ARprop]的[单层/ARprop][柱/obj]的[柱轴线垂直度/prop][允许偏差/prop][是/cmp][h/1000/Rprop]
# 句式69结构：prop+cmp+ARprop+ARprop+obj+prop+prop+cmp+Rprop
def process_text69(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<prop1>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<ARprop1>.+?)/ARprop\]\[(?P<ARprop2>.+?)/ARprop\]\[(?P<obj>.+?)/obj\]\[(?P<prop2>.+?)/prop\]\[(?P<prop3>.+?)/prop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj_special_props = {
        f"性质": f"{data['ARprop2']}",
        f"{data['prop1']}": f"{data['cmp1']}{data['ARprop1']}"
    }
    obj_common_props = {
        f"{data['prop2']}{data['prop3']}": f"{data['cmp2']}{data['Rprop']}"
    }    
    obj_name = data['obj']
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    return True

# 句式70案例：[多节/SRprop][钢柱/sobj]的[非连接处/sobj]的[截面/obj][尺寸/prop][允许偏差/prop][是/cmp][-4mm~+4mm/Rprop]
# 句式70结构：prop+cmp+ARprop+ARprop+obj+prop+prop+cmp+Rprop
def process_text70(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj1>.+?)/sobj\]\[(?P<sobj2>.+?)/sobj\]\[(?P<obj>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj1_special_props = {
        f"性质": f"{data['SRprop']}"
    }
    sobj1_common_props = {}
    sobj2_special_props = {}
    sobj2_common_props = {}
    obj_special_props = {}
    obj_common_props = {
        f"{data['prop1']}{data['prop2']}": f"{data['cmp']}{data['Rprop']}"
    }    
    sobj1_name = data['sobj1']
    sobj2_name = data['sobj2']
    obj_name = data['obj']
    sobj1_node = create_or_find_node_with_conditions(graph, sobj1_name, sobj1_name, sobj1_special_props, sobj1_common_props)
    sobj2_node = create_or_find_node_with_conditions(graph, sobj2_name, sobj2_name, sobj2_special_props, sobj2_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj1_node, relation_name1, sobj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj2_node, relation_name2, obj_node)
    graph.create(relationship2)
    return True

# 句式71案例：[卫生间/sobj]的[地漏/obj]的[顶标高/prop][应低于/cmp][地面/obj][5mm~10mm/Rprop]
# 句式71结构：sobj+obj+prop+cmp+obj+Rprop
def process_text71(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<prop>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {
        f"{data['prop']}": f"{data['cmp']}{data['obj2']}{data['Rprop']}"
    }
    obj2_special_props = {}
    obj2_common_props = {}    
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj1_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj2_node)
    graph.create(relationship2)
    return True

# 句式72案例：[墙板/sobj][不允许有/cmp][横向裂缝/obj]
# 句式72结构：sobj+cmp+obj
def process_text72(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj_special_props = {}
    obj_common_props = {}
    sobj_name = data['sobj']
    obj_name = data['obj']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    relation_name1 = f"{data['cmp']}"
    relationship1 = Relationship(sobj_node, relation_name1, obj_node)
    graph.create(relationship1)
    return True

# 句式73案例：[单节/SRprop]的[钢柱/sobj]的[柱底面/obj]到[柱端与桁架连接/ARprop]的[最上一个/ARprop][安装孔/obj][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
# 句式73结构：SRprop+sobj+obj+ARprop+ARprop+obj+prop+prop+Rprop+cmp+obj
def process_text73(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<ARprop1>.+?)/ARprop\]\[(?P<ARprop2>.+?)/ARprop\]\[(?P<obj2>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj3>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"性质": f"{data['SRprop']}"
    }
    sobj_common_props = {}
    obj1_special_props = {
        f"性质": f"{data['ARprop1']}且{data['ARprop2']}"
    }
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    obj3_special_props = {}
    obj3_common_props = {} 
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj3_name = data['obj3']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    obj3_node = create_or_find_node_with_conditions(graph, obj3_name, obj3_name, obj3_special_props, obj3_common_props)
    relation_name1 = f"{data['ARprop1']}{data['ARprop2']}{data['obj2']}{data['prop1']}{data['prop2']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj3_node)
    graph.create(relationship1)
    relation_name2 = f"{data['prop1']}{data['prop2']}{data['cmp']}{data['obj3']}"
    relationship2 = Relationship(obj1_node, relation_name2, obj2_node)
    graph.create(relationship2)
    return True

# 句式74案例：[长度/prop][大于/cmp][24m/SRprop]的[钢桁架/sobj]的[桁架最外端/ARprop][两个孔/obj][距离/prop][允许偏差/prop][是/cmp][-10mm~+5mm/Rprop]
# 句式74结构：prop+cmp+SRprop+sobj+ARprop+obj+prop+prop+cmp+Rprop
def process_text74(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<prop1>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj>.+?)/obj\]\[(?P<prop2>.+?)/prop\]\[(?P<prop3>.+?)/prop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"{data['prop1']}": f"{data['cmp1']}{data['SRprop']}"
    }
    sobj_common_props = {}
    obj_special_props = {
        f"性质": f"{data['ARprop']}"
    }
    obj_common_props = {
        f"{data['prop2']}{data['prop3']}": f"{data['cmp2']}{data['Rprop']}"
    }
    sobj_name = data['sobj']
    obj_name = data['obj']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj_node)
    graph.create(relationship1)
    return True

# 句式75案例：[外墙挂板/obj]的[相邻构件平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][2m靠尺/ARprop][尺量/obj]
# 句式75结构：obj+prop+prop+Rprop+cmp+ARprop+obj
def process_text75(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<obj1>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {
        f"性质": f"{data['ARprop']}"
    }
    obj2_common_props = {}
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop1']}{data['prop2']}{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    return True

# 句式76案例：[多节/SRprop][钢柱/sobj]的[连接处/sobj]的[截面/obj][尺寸/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
# 句式76结构：SRprop+sobj+sobj+obj+prop+prop+Rprop+cmp+obj
def process_text76(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<SRprop>.+?)/SRprop\]\[(?P<sobj1>.+?)/sobj\]\[(?P<sobj2>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj2>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj1_special_props = {
        f"性质": f"{data['SRprop']}"
    }
    sobj1_common_props = {}
    sobj2_special_props = {}
    sobj2_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    sobj1_name = data['sobj1']
    sobj2_name = data['sobj2']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj1_node = create_or_find_node_with_conditions(graph, sobj1_name, sobj1_name, sobj1_special_props, sobj1_common_props)
    sobj2_node = create_or_find_node_with_conditions(graph, sobj2_name, sobj2_name, sobj2_special_props, sobj2_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"{data['prop1']}{data['prop2']}{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(obj1_node, relation_name1, obj2_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj1_node, relation_name2, sobj2_node)
    graph.create(relationship2)
    relation_name3 = f"包含"
    relationship3 = Relationship(sobj2_node, relation_name3, obj1_node)
    graph.create(relationship3)
    return True

# 句式77案例：[预埋套筒/sobj]的[螺母/obj]与[混凝土面/obj][平面高差/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
# 句式77结构：sobj+obj+obj+prop+prop+Rprop+cmp+obj
def process_text77(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<sobj>.+?)/sobj\]\[(?P<obj1>.+?)/obj\]\[(?P<obj2>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<prop2>.+?)/prop\]\[(?P<Rprop>.+?)/Rprop\]\[(?P<cmp>.+?)/cmp\]\[(?P<obj3>.+?)/obj\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {}
    sobj_common_props = {}
    obj1_special_props = {}
    obj1_common_props = {}
    obj2_special_props = {}
    obj2_common_props = {}
    obj3_special_props = {}
    obj3_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    obj3_name = data['obj3']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    obj3_node = create_or_find_node_with_conditions(graph, obj3_name, obj3_name, obj3_special_props, obj3_common_props)
    relation_name1 = f"{data['obj1']}{data['obj2']}{data['prop1']}{data['prop2']}{data['Rprop']}{data['cmp']}"
    relationship1 = Relationship(sobj_node, relation_name1, obj3_node)
    graph.create(relationship1)
    relation_name2 = f"包含"
    relationship2 = Relationship(sobj_node, relation_name2, obj1_node)
    graph.create(relationship2)
    relation_name3 = f"包含"
    relationship3 = Relationship(sobj_node, relation_name3, obj2_node)
    graph.create(relationship3)
    return True

# 句式78案例：[有垫板/ARprop]的[焊缝间隙/obj][允许偏差/prop][是/cmp][-2mm~+3mm/Rprop]
# 句式78结构：ARprop+obj+prop+cmp+Rprop
def process_text78(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<ARprop>.+?)/ARprop\]\[(?P<obj>.+?)/obj\]\[(?P<prop>.+?)/prop\]\[(?P<cmp>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    obj_special_props = {
        f"性质": f"{data['ARprop']}"
    }
    obj_common_props = {
        f"{data['prop']}": f"{data['cmp']}{data['Rprop']}"
    }
    obj_name = data['obj']
    obj_node = create_or_find_node_with_conditions(graph, obj_name, obj_name, obj_special_props, obj_common_props)
    return True

# 句式79案例：[端部/obj][高度/prop][大于/cmp][2000mm/SRprop]的[焊接实腹/SRprop][钢梁/sobj]的[端部/obj][高度/prop][允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
# 句式79结构：obj+prop+cmp+SRprop+SRprop+sobj+obj+prop+prop+cmp+Rprop
def process_text79(text, graph, sentence_number):
    text = text.replace("的", "").replace("且", "").replace("用", "").replace("至", "").replace("到", "").replace("与", "").replace("和", "")
    pattern = r"\[(?P<obj1>.+?)/obj\]\[(?P<prop1>.+?)/prop\]\[(?P<cmp1>.+?)/cmp\]\[(?P<SRprop1>.+?)/SRprop\]\[(?P<SRprop2>.+?)/SRprop\]\[(?P<sobj>.+?)/sobj\]\[(?P<obj2>.+?)/obj\]\[(?P<prop2>.+?)/prop\]\[(?P<prop3>.+?)/prop\]\[(?P<cmp2>.+?)/cmp\]\[(?P<Rprop>.+?)/Rprop\]"
    match = re.fullmatch(pattern, text)
    if not match:
        return False
    data = match.groupdict()
    illegal_chars = ['[', ']']
    if any(illegal_char in value for value in data.values() for illegal_char in illegal_chars):
        return False
    sobj_special_props = {
        f"{data['obj1']}{data['prop1']}": f"{data['cmp1']}{data['SRprop1']}",
        f"性质": f"{data['SRprop2']}"
    }
    sobj_common_props = {
        f"{data['obj2']}{data['prop2']}{data['prop3']}": f"{data['cmp2']}{data['Rprop']}"
    }
    obj1_special_props = {}
    obj1_common_props = {
        f"{data['prop2']}{data['prop3']}": f"{data['cmp2']}{data['Rprop']}"
    }
    obj2_special_props = {}
    obj2_common_props = {}
    sobj_name = data['sobj']
    obj1_name = data['obj1']
    obj2_name = data['obj2']
    sobj_node = create_or_find_node_with_conditions(graph, sobj_name, sobj_name, sobj_special_props, sobj_common_props)
    obj1_node = create_or_find_node_with_conditions(graph, obj1_name, obj1_name, obj1_special_props, obj1_common_props)
    obj2_node = create_or_find_node_with_conditions(graph, obj2_name, obj2_name, obj2_special_props, obj2_common_props)
    relation_name1 = f"包含"
    relationship1 = Relationship(sobj_node, relation_name1, obj2_node)
    graph.create(relationship1)
    return True

process_functions = [process_text1, process_text2, process_text3, process_text4, process_text5, process_text6, process_text7, process_text8, process_text9, process_text10,
                     process_text11, process_text12, process_text13, process_text14, process_text15, process_text16, process_text17, process_text18, process_text19, process_text20,
                     process_text21, process_text22, process_text23, process_text24, process_text25, process_text26, process_text27, process_text28, process_text29, process_text30,
                     process_text31, process_text32, process_text33, process_text34, process_text35, process_text36, process_text37, process_text38, process_text39, process_text40,
                     process_text41, process_text42, process_text43, process_text44, process_text45, process_text46, process_text47, process_text48, process_text49, process_text50,
                     process_text51, process_text52, process_text53, process_text54, process_text55, process_text56, process_text57, process_text58, process_text59, process_text60,
                     process_text61, process_text62, process_text63, process_text64, process_text65, process_text66, process_text67, process_text68, process_text69, process_text70,
                     process_text71, process_text72, process_text73, process_text74, process_text75, process_text76, process_text77, process_text78, process_text79
                     ]

def process_paragraph(paragraph, graph):
    sentences = paragraph.strip().split('\n')
    for i, sentence in enumerate(sentences, start=1):
        matched_count = 0
        for process_function in process_functions:
            result = process_function(sentence, graph, i)
            if result:
                matched_count += 1
                if matched_count > 1:
                    print(f"第{i}句文本结构匹配多个句式: {sentence}")
                    break
        if matched_count == 0:
            print(f"第{i}句未匹配任何句式: {sentence}")

# 建图语料，每行一条带语义标注的规则。
paragraph = """
[端部/obj][高度/prop][大于/cmp][2000mm/SRprop]的[焊接实腹/SRprop][钢梁/sobj]的[端部/obj][高度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[多节/SRprop]的[钢柱/sobj]的[一节柱/obj]的[高度/prop]的[允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
[墙板/sobj]的[掉角/obj][应小于等于/cmp][1处（每块板）/Rprop]
[梁/obj]的[构件倾斜度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经纬仪/obj]
[墙板/obj]的[侧向弯曲/prop][允许偏差/prop][是/cmp][1/1000/Rprop]且[小于等于/cmp][10mm/Rprop]
[墙/obj]的[构件中心线对轴线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[钢平台/obj]的[平台表面平面度（1m范围内）/prop][允许偏差/prop][是/cmp][+6mm/Rprop]
[墙板/sobj]的[纵向裂缝/obj]的[数量/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[墙板/sobj]的[纵向裂缝/obj]的[宽度/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[墙板/sobj]的[每一端板宽方向/ARprop]的[掉角/obj]的[检验方法/Rprop][是/cmp][尺量/obj]
[基础/obj]的[构件中心线对轴线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[长度/prop][小于等于/cmp][3m/SRprop]的[墙板/sobj]的[侧面损伤/obj]的[检验方法/Rprop][是/cmp][观察/obj]
[梁/obj]的[构件倾斜度/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[预制混凝土构件/sobj][钢筋套筒灌浆连接/ARprop]用的[灌浆料/obj]的[检测参数/Rprop][是/cmp][流动度/obj]
[桁架/obj]的[侧向弯曲/prop][允许偏差/prop][是/cmp][1/1000/Rprop]且[小于等于/cmp][20mm/Rprop]
[拉毛粗糙面/obj]的[沟槽平均间距/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][深度尺量测/obj]
[铝合金/sobj]的[梁侧模板/obj][平整度安装/prop][允许偏/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[预制管道/obj]的[同一平面上/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][直尺/obj]
[设计要求起拱/ARprop]的[焊接实腹/ARprop][钢梁/obj]的[拱度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[墙板/obj]的[厚度/prop][允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
[铝合金/sobj]的[墙模板/obj][内部尺寸安装/prop][允许偏差/prop][是/cmp][+4mm,5mm/Rprop]
[墙板/sobj]的[外表面/obj]的[表面平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][2m靠尺/Rprop]
[夹心保温/ARprop][外墙板/obj]的[保温材料厚度/prop]的[检验方法/Rprop][是/cmp][测量保温材料厚度/obj]
[压痕粗糙面/obj]的[深度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][深度尺量测/obj]
[长度/prop][小于/cmp][12m/ARprop]的[楼板/obj]的[长度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[墙板/obj]的[轴线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[端部/obj][高度/prop][大于/cmp][2000mm/SRprop]的[焊接实腹/SRprop][钢梁/sobj]的[端部/obj][高度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[长度/prop][小于/cmp][12m/ARprop]的[柱/obj]的[长度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[预留孔洞/obj]的[检查数量/Rprop][是/cmp][全数检查/obj]
[设计未要求起拱/ARprop]的[钢桁架/obj]的[桁架跨中拱度/prop][允许偏差/prop][是/cmp][--5m~+10mm/Rprop]
[楼板/obj]的[对角线差/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[单节/SRprop]的[钢柱/sobj]的[柱底面/obj]到[柱端与桁架连接/ARprop]的[最上一个/ARprop][安装孔/obj][距离/prop][允许偏差/prop][是/cmp][-1/5000~+1/5000,-15mm~+15mm/Rprop]
[灌浆套筒/sobj]的[连接钢筋/obj][中心线位置/prop]的[允许偏差/prop][是/cmp][+2mm/Rprop]
[梁/sobj]的[内表面/obj]的[表面平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][2m靠尺/Rprop]
[单层/SRprop]的[柱/sobj]的[受力支托（支承面）表面/obj]至[第一/ARprop][安装孔/obj][距离/prop]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[长度/prop][小于/cmp][12m/ARprop]的[梁/obj]的[长度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[现场淋水检测时/SRprop]的[外墙板/sobj]的[淋水管线/obj]的[离墙距离/prop][不宜大于/cmp][150mm/Rprop]
[多节/SRprop]的[柱/sobj]的[铣平面/obj]至[第一/ARprop][安装孔/obj][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[多节/SRprop]的[钢柱/sobj]的[柱身/obj][弯曲矢高/prop][允许偏差/prop][是/cmp][l1/5000/Rprop]且[不大于/cmp][5mm/Rprop]
[实腹/SRprop]的[梁/sobj]的[两端最外侧/ARprop][安装孔/obj][距离/prop][允许偏差/prop][是/cmp][观察/obj]
[栏杆立柱/obj]的[间距/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[牛腿端孔/obj]到[柱轴线/obj][距离/prop][大于/cmp][1000mm/SRprop]的[多节/SRprop][钢柱/sobj]的[牛腿翘曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[混凝土/obj][强度/prop]的[检查数量/Rprop][是/cmp][全数检查/obj]
[桁架/sobj]的[受力支托（支承面）表面/obj]至[第一/ARprop][安装孔/obj][距离/prop]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[高度/prop][小于等于/cmp][10m/ARprop]的[单层/ARprop][柱/obj]的[柱轴线垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经维仪/obj]
[预制混凝土构件/sobj][钢筋浆锚连接/ARprop]用的[底部接缝坐浆料/obj]的[检测参数/Rprop][是/cmp][抗压强度/obj]
[试件框/sobj][洞口/obj]的[高/prop][不宜小于/cmp][3600mm/Rprop]
[键槽/obj]的[宽度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[预埋螺栓/obj]的[外露长度/prop][允许偏差/prop][是/cmp][-5mm~+10mm/Rprop]
[长度/prop][大于等于/cmp][12m/ARprop]且[小于/cmp][18m/ARprop]的[楼板/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[设备管线/sobj]的[预埋螺栓/obj]的[外露长度/prop][允许偏差/prop][是/cmp][+10,0mm/Rprop]
[预埋套筒/sobj]的[螺母/obj]与[混凝土面/obj][平面高差/prop][允许偏差/prop][是/cmp][-5mm/Rprop]
[高度/prop][大于/cmp][10m/ARprop]的[单层/ARprop][柱/obj]的[柱轴线垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[预埋套筒/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][+2mm/Rprop]
[多节/ARprop][柱/obj]的[全高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经维仪/obj]
[预留孔/obj]的[中心线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[单层/SRprop]的[柱/sobj]的[受力支托（支承面）表面/obj]至[第一/ARprop][安装孔/obj][距离/prop]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[键槽/obj]的[长度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[铝合金/sobj]的[模板/obj][垂直度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[踏步/obj]的[间距/prop][允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
[夹心保温/ARprop][外墙板/obj]的[热工性能/prop]的[检查数量/Rprop][是/cmp][检查质量证明文件/obj]
[墙/sobj]的[底面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[有吊车梁/ARprop]的[单层/ARprop][柱/obj]的[柱基准点标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[墙/sobj]的[底面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[壁厚/prop][小于等于/cmp][1.2mm/ARprop]的[金属管/obj]的[位置/prop][不应/cmp][预埋在装配式构件内/Rprop]
[现场淋水检测时/SRprop]的[外墙板/sobj]的[淋水管线/sobj]的[淋水孔/obj]的[孔距/prop][宜为/cmp][180mm~220mm/Rprop]
[墙板/obj]的[拼缝高差/prop][允许偏差/prop][是/cmp][+1mm/Rprop]
[牛腿端孔/obj]到[柱轴线/obj][距离/prop][大于/cmp][1000mm/SRprop]的[多节/SRprop][钢柱/sobj]的[牛腿扭曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[管线集成工程/sobj]的[楼板和墙板内并列敷设/ARprop]的[导管/obj][管距/prop][不应小于/cmp][25mm/Rprop]
[柱/sobj]的[内表面/obj]的[表面平整度/prop][允许偏差/prop][是/cmp][+4mm/Rprop]
[长度/prop][小于等于/cmp][3m/SRprop]的[墙板/sobj]的[侧面损伤/obj][应小于/cmp][2处/Rprop]
[单节/SRprop]的[钢柱/sobj]的[柱身/obj][弯曲矢高/prop][允许误差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[楼面层/ARprop][叠合板/obj]的[中心位移/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[热箱/sobj][开口/obj]的[高/prop][不宜小于/cmp][4100mm/Rprop]
[长度/prop][大于/cmp][6m/ARprop]的[柱/obj]的[构件垂直度/prop][允许偏差/prop][是/cmp][+10mm/Rprop]
[实腹/SRprop]的[梁/sobj]的[两端最外侧/ARprop][安装孔/obj][距离/prop][允许偏差/prop][是/cmp][尺量/obj]
[墙/sobj]的[底面/obj]的[构件标高/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[柱/sobj]的[连接处/obj]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[铝合金/sobj]的[楼板模板/obj]的[表面平整度安装/prop][允许偏差/prop][是/cmp][3mm/Rprop]
[门洞/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[桁架/obj]的[侧向弯曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[墙板/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[焊接实腹/ARprop][钢梁/obj]的[扭曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[墙/obj]的[构件中心线对轴线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经纬仪/obj]
[柱/sobj]的[底面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[墙板/sobj]的[每一端板宽方向/ARprop]的[掉角/obj][应小于等于/cmp][150mm/Rprop]
[墙/sobj]的[支垫/obj]的[中心位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[预制混凝土构件/sobj][钢筋浆锚连接/ARprop]用的[灌浆料/obj]的[一个检验批/Rprop][是/cmp][按进场批次每50t/Rprop]
[压痕粗糙面/obj]的[沟槽平均间距/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺量测/obj]
[设计未要求起拱/ARprop]的[焊接实腹/ARprop][钢梁/obj]的[拱度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[电盒/obj]的[中心线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[外露/SRprop]的[墙/sobj]的[侧面/obj]的[相邻构件平整度/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[长度/prop][大于/cmp][24m/SRprop]的[钢桁架/sobj]的[桁架最外端/ARprop][两个孔/obj][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[板/sobj]的[顶面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[桁架/sobj]的[支座/obj]的[中心位置/prop][允许偏差/prop][是/cmp][+10mm/Rprop]
[长度/prop][小于/cmp][12m/ARprop]的[柱/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[铝合金/sobj]的[墙模板/obj][轴线位置安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[墙板/sobj]的[每一端板宽方向/ARprop]的[掉角/obj]的[检验方法/Rprop][是/cmp][观察/obj]
[高度/prop][小于等于/cmp][10m/ARprop]的[单层/ARprop][柱/obj]的[柱轴线垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[单节/SRprop]的[钢柱/sobj]的[牛腿面/obj]的[翘曲/prop][允许偏差/prop][是/cmp][+2mm/Rprop]
[预留孔洞/obj]的[数量/prop]的[检验方法/Rprop][包括/cmp][观察/obj]
[预留孔/obj]的[尺寸/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[墙板/sobj]的[侧面损伤/obj][应小于等于/cmp][1处（每侧）/Rprop]
[梁/sobj]的[内表面/obj]的[表面平整度/prop][允许偏差/prop][是/cmp][+4mm/Rprop]
[梁/sobj]的[底面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[墙板/obj]的[高度/prop][允许偏差/prop][是/cmp][-4mm~+4mm/Rprop]
[桁架/obj]的[构件中心线对轴线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经纬仪/obj]
[预埋线管/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][+10mm/Rprop]
[铝合金/sobj]的[柱模板/obj][轴线位置安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[试件框/sobj][洞口/obj]的[宽/prop][不宜小于/cmp][3000mm/Rprop]
[预留孔洞/obj]的[数量/prop]的[检验方法/Rprop][包括/cmp][钢尺/obj]
[柱/sobj]的[底面/obj]的[构件标高/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[长度/prop][小于等于/cmp][6m/ARprop]的[墙/obj]的[构件垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[铝合金/sobj]的[墙模板/obj][内部尺寸安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[预留孔/obj]的[尺寸/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[楼板/obj]的[对角线差/prop][允许偏差/prop][是/cmp][+6mm/Rprop]
[长度/prop][大于/cmp][3m/SRprop]的[墙板/sobj]的[侧面损伤/obj]的[检验方法/Rprop][是/cmp][观察/obj]
[柱/sobj]的[连接处/obj]的[允许偏差/prop][是/cmp][+2mm/Rprop]
[墙板/obj]的[板缝水平度/prop][允许偏差/prop][是/cmp][+3mm/Rprop]
[端部/obj][有/cmp][凸缘支座板/obj]的[焊接实腹/SRprop][钢梁/sobj]的[长度/prop][允许偏差/prop][是/cmp][-5mm~0mm/Rprop]
[预制部件/obj]的[同一平面上/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[铝合金/sobj]的[梁模板/obj][轴线位置安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[多节/SRprop][柱/sobj]的[单节柱/obj]的[垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[密拼板/obj]的[宽度/prop][允许偏差/prop][是/cmp][-4mm~+2mm/Rprop]
[墙板/obj]的[洞口偏移/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[梁/sobj]的[支垫/obj]的[中心位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[门洞/obj]的[高度/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[长度/prop][小于/cmp][12m/ARprop]的[梁/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[预制混凝土构件/sobj]的[预埋件/obj]的[数量/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[窗洞/obj]的[对角线差/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[桁架/obj]的[构件倾斜度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[多节/SRprop][柱/sobj]的[单节柱/obj]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[多节/SRprop]的[柱/sobj]的[铣平面/obj]至[第一/ARprop][安装孔/obj][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[柱/sobj]的[内表面/obj]的[表面平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][2m靠尺/Rprop]
[多节/SRprop]的[钢柱/sobj]的[一节柱/obj]的[高度/prop]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[电盒/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[窗洞/obj]的[高度/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[叠合板/obj]的[厚度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[管线集成工程/sobj]的[管道/obj][预埋位置/prop][距离/prop][结构连接部位/obj][不小于/cmp][300mm/Rprop]
[柱/sobj]的[支座/obj]的[中心位置/prop][允许偏差/prop][是/cmp][+10mm/Rprop]
[钢平台/obj]的[平台表面平面度（1m范围内）/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][塞尺/obj]
[长度/prop][大于/cmp][6m/ARprop]的[柱/obj]的[构件垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[墙板/obj]的[高度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[桁架/obj]的[构件中心线对轴线位置/prop][允许偏差/prop][是/cmp][+8mm/Rprop]
[夹心保温/ARprop][外墙板/obj]的[保温材料厚度/prop]的[检查数量/Rprop][是/cmp][检查质量证明文件/obj]
[梁/sobj]的[顶面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[铝合金/sobj]的[单跨楼板/obj]的[长宽尺寸累计误差安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[长度/prop][大于/cmp][6m/ARprop]的[墙/obj]的[构件垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[吊环/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[预留洞/obj]的[尺寸/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[钢筋桁架/obj]的[间距/prop][允许偏差/prop][是/cmp][-10mm~+10mm/Rprop]
[预制保温外壳/obj]的[厚度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢针刺入/obj]
[柱/obj]的[构件中心线对轴线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[高度/prop][大于/cmp][10m/ARprop]的[单层/ARprop][柱/obj]的[柱轴线垂直度/prop][允许偏差/prop][是/cmp][h/1000/Rprop]且[不应大于/cmp][25mm/Rprop]
[使用卷材/ARprop]的[预制保温外壳/obj]的[表面平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][2m靠尺/obj]
[钢桁架/obj]的[桁架跨中高度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[长度/prop][大于等于/cmp][12m/ARprop]且[小于/cmp][18m/ARprop]的[桁架/obj]的[长度/prop][允许偏差/prop][是/cmp][-10mm~+10mm/Rprop]
[多节/SRprop]的[钢柱/sobj]的[两端最外侧安装孔/obj][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[预制围墙板/obj]的[安装高度/prop]的[允许偏差/prop][不大于/cmp][10mm/Rprop]
[预留孔洞/obj]的[规格/prop]的[检验方法/Rprop][包括/cmp][钢尺/obj]
[桁架/sobj]的[受力支托（支承面）表面/obj]至[第一安装孔/obj][距离/prop]的[允许偏差/prop][是/cmp][-1mm~+1mm/Rprop]
[钢平台/sobj]的[平台支柱/obj]的[高度/prop][允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
[木砖/obj]的[中心线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[拉毛粗糙面/obj]的[深度/prop][允许偏差/prop][是/cmp][+2mm/Rprop]
[铝合金/sobj]的[单跨楼板/obj]的[长宽尺寸累计误差安装/prop][允许偏差/prop][是/cmp][±5mm/Rprop]
[踏步/obj]的[间距/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[预埋板/obj]的[中心线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[桁架/obj]的[侧向弯曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][直尺量测/obj][最大侧向弯曲处/Rprop]
[多节/SRprop][柱/sobj]的[底层柱/obj][柱底轴线对定位轴线偏移/prop][允许偏差/prop][是/cmp][+3mm/Rprop]
[墙板/obj]的[厚度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[门洞/obj]的[对角线差/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[柱/obj]的[侧向弯曲/prop][允许偏差/prop][是/cmp][1/1000/Rprop]且[小于等于/cmp][10mm/Rprop]
[夹心保温/ARprop][外墙板/obj]的[热工性能/prop]的[检查数量/Rprop][是/cmp][全数检查/obj]
[管线集成工程/sobj]的[楼板和墙板内并列敷设/ARprop]的[导管/obj][埋深/prop][不应小于/cmp][25mm/Rprop]
[柱/sobj]的[顶面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[钢桁架/obj]的[相邻节间弦杆弯曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[钢平台/obj]的[平台两对角线/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[多节/SRprop]的[钢柱/sobj]的[一节柱/obj]的[柱身扭曲/prop][允许偏差/prop][是/cmp][l1/250/Rprop]且[不大于/cmp][5mm/Rprop]
[牛腿端孔/obj]到[柱轴线/obj][距离/prop][大于/cmp][1000mm/SRprop]的[多节/SRprop][钢柱/sobj]的[牛腿翘曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[柱/sobj]的[底面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[墙板/obj]的[轴线位置/prop][允许偏差/prop][是/cmp][+3mm/Rprop]
[使用卷材/ARprop]的[预制保温外壳/obj]的[表面平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][楔形塞尺/obj]
[预制部件/obj]的[标高位移安装/prop][允许偏差/prop][是/cmp][±10mm/Rprop]
[插筋/obj]的[位置/prop]的[检验方法/Rprop][包括/cmp][钢尺/obj]
[墙板/obj]的[对角线差/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[钢板/ARprop][剪力墙/obj][对口错边/prop]的[允许偏差/prop][是/cmp][t/5/Rprop]且[不应大于/cmp][3mm/Rprop]
[铝合金/sobj]的[墙模板/obj][平整度安装/prop][允许偏差/prop][是/cmp][3mm/Rprop]
[桁架/sobj]的[截面/obj]的[尺寸/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[墙板/sobj]的[内表面/obj]的[表面平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][塞尺/Rprop]
[线盒/obj]与[混凝土面/obj][平面高差/prop][允许偏差/prop][是/cmp][-5mm/Rprop]
[梁/sobj]的[底面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[外露/SRprop]的[板/sobj]的[底面/obj]的[相邻构件平整度/prop][允许偏差/prop][是/cmp][+3mm/Rprop]
[钢梯/obj]的[纵向挠曲矢高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[长度/prop][大于等于/cmp][12m/ARprop]且[小于/cmp][18m/ARprop]的[柱/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[长度/prop][大于/cmp][24m/SRprop]的[钢桁架/sobj]的[两端支承面/obj][最外侧/prop][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[预制道板/sobj]的[安装路面/obj]的[平整度/prop][不大于/cmp][10mm/Rprop]
[楼板/obj]的[宽度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[预制道板/obj][安装位置/prop][允许偏差/prop][不大于/cmp][100mm/Rprop]
[外墙构件/sobj]的[拼接缝防水嵌缝材料/obj]的[一个检验批/prop][是/cmp][按进场批次每20t/Rprop]
[吊钉/obj]与[混凝土面/obj][平面高差/prop][允许偏差/prop][是/cmp][-5mm/Rprop]
[长度/prop][小于等于/cmp][6m/ARprop]的[柱/obj]的[构件垂直度/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[墙板/sobj]的[侧面损伤/obj]的[检验方法/Rprop][是/cmp][观察/obj]
[长度/prop][大于等于/cmp][18m/ARprop]的[桁架/obj]的[长度/prop][允许偏差/prop][是/cmp][-20mm~+20mm/Rprop]
[多节/SRprop]的[钢柱/sobj]的[牛腿端孔/obj]到[柱轴线/obj][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[压痕粗糙面/obj]的[沟槽平均间距/prop][允许偏差/prop][是/cmp][3倍压痕直径/Rprop]
[墙/sobj]的[支座/obj]的[中心位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[铝合金/sobj]的[梁模板/obj][轴线位置安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[键槽/obj]的[宽度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[高度/prop][大于/cmp][10m/ARprop]的[单层/ARprop][柱/obj]的[柱轴线垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[主结构构件/sobj]的[连接处/obj]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[板/sobj]的[顶面/obj]的[构件标高/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[卫生间/sobj]的[地面/obj][坡度/prop][应以/cmp][1%坡向/Rprop][地漏/obj]
[有吊车梁/ARprop]的[单层/ARprop][柱/obj]的[柱基准点标高/prop][允许偏差/prop][是/cmp][-5mm~+3mm/Rprop]
[夹心保温/ARprop][外墙板/obj]的[热工性能/prop]的[检查数量/Rprop][是/cmp][每种规格抽查3块/obj]
[板/obj]的[构件中心线对轴线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[板/sobj]的[顶面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[预制管道/obj]的[标高位移安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[预制围墙板/sobj]的[面裂缝/obj]的[长度/prop][是/cmp][50mm~100mm/Rprop]
[多节/SRprop]的[钢柱/sobj]的[柱身/obj][弯曲矢高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[多节/SRprop][柱/sobj]的[底层柱/obj][柱底轴线对定位轴线偏移/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[长度/prop][大于/cmp][6m/ARprop]的[墙/obj]的[构件垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经纬仪/obj]
[长度/prop][小于等于/cmp][3m/SRprop]的[墙板/sobj]的[侧面损伤/obj]的[检验方法/Rprop][是/cmp][尺量/obj]
[不外露/SRprop]的[柱/sobj]的[侧面/obj]的[相邻构件平整度/prop][允许偏差/prop][是/cmp][+8mm/Rprop]
[墙板/sobj]的[侧面损伤/obj]的[深度/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[柱/sobj]的[支垫/obj]的[中心位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[多节/SRprop][柱/sobj]的[单节柱/obj]的[允许偏差/prop][是/cmp][h/1000/Rprop]且[不应大于/cmp][10mm/Rprop]
[铝合金/sobj]的[模板/obj][垂直度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[铝合金/sobj]的[柱模板/obj][平整度安装/prop][允许偏差/prop][是/cmp][3mm/Rprop]
[长度/prop][小于等于/cmp][5m/ARprop]的[钢筋桁架模板/obj]的[宽度/prop][允许偏差/prop][是/cmp][-4mm~+4mm/Rprop]
[墙板/sobj]的[侧面损伤/obj]的[长度/prop][应小于等于/cmp][300mm/Rprop]
[柱/sobj]的[内表面/obj]的[表面平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][2m靠尺/Rprop]
[无垫板/ARprop]的[焊缝/obj][间隙/prop][允许偏差/prop][是/cmp][0mm~+3mm/Rprop]
[钢梯/obj]的[纵向挠曲矢高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[楼面层/ARprop][叠合板/obj]的[标高/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[钢桁架/obj]的[相邻节间弦杆弯曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[铝合金/sobj]的[楼板模板/obj]的[表面平整度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][2m靠尺/obj]
[柱/sobj]的[支座/obj]的[中心位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[插筋/obj]的[检查数量/Rprop][是/cmp][全数检查/obj]
[墙板/sobj]的[纵向裂缝/obj]的[数量/prop][应小于等于/cmp][3条/Rprop]
[预制混凝土构件/sobj][钢筋浆锚连接/ARprop]用的[底部接缝坐浆料/obj]的[检测参数/Rprop][是/cmp][竖向膨胀率/obj]
[钢平台/obj]的[梯梁长度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[墙板/obj]的[板缝水平度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[预埋板/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[长度/prop][大于等于/cmp][12m/ARprop]且[小于/cmp][18m/ARprop]的[楼板/obj]的[长度/prop][允许偏差/prop][是/cmp][-10mm~+10mm/Rprop]
[长度/prop][小于等于/cmp][6m/ARprop]的[墙/obj]的[构件垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经纬仪/obj]
[长度/prop][小于等于/cmp][3m/SRprop]的[墙板/sobj]的[缺棱/obj][应小于/cmp][2处/Rprop]
[插筋/obj]的[数量/prop]的[检验方法/Rprop][包括/cmp][钢尺/obj]
[高度/prop][小于等于/cmp][10m/ARprop]的[单层/ARprop][柱/obj]的[柱轴线垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[多节/ARprop][柱/obj]的[全高/prop][允许偏差/prop][是/cmp][+35mm/Rprop]
[管线集成工程/sobj]的[管道/sobj][穿过有结构变型的承重墙、梁或围护构件等时/SRprop][预留洞口/obj]的[余量尺寸/prop][不应小于/cmp][0.15m/Rprop]
[铝合金/sobj]的[底模/obj][标号安装/prop][允许偏差/prop][是/cmp][±5mm/Rprop]
[铝合金/sobj]的[相邻模板/obj]的[拼缝缝隙宽度安装/prop][允许偏差/prop][小于等于/cmp][1.5mm/Rprop]
[长度/prop][大于等于/cmp][12m/ARprop]且[小于/cmp][18m/ARprop]的[桁架/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[多节/SRprop]的[钢柱/sobj]的[牛腿端孔/obj]到[柱轴线/obj][距离/prop][允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
[外露/SRprop]的[梁/sobj]的[底面/obj]的[相邻构件平整度/prop][允许偏差/prop][是/cmp][+3mm/Rprop]
[铝合金/sobj]的[模板/obj][垂直度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[梁/obj]的[侧向弯曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][直尺量测/obj][最大侧向弯曲处/Rprop]
[叠合板/obj]的[厚度/prop][允许偏差/prop][是/cmp][-2mm~+5mm/Rprop]
[桁架/sobj]的[支垫/obj]的[中心位置/prop][允许偏差/prop][是/cmp][+10mm/Rprop]
[预制混凝土构件/sobj][钢筋套筒灌浆连接/ARprop]用的[灌浆料/obj]的[一个检验批/Rprop][是/cmp][按进场批次每20t/Rprop]
[有垫板/ARprop]的[焊缝/obj][间隙/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[长度/prop][大于等于/cmp][18m/ARprop]的[柱/obj]的[长度/prop][允许偏差/prop][是/cmp][-20mm~+20mm/Rprop]
[窗洞/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[牛腿端孔/obj]到[柱轴线/prop][距离/prop][小于等于/cmp][1000mm/SRprop]的[多节/SRprop][钢柱/sobj]的[牛腿翘曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[长度/prop][大于等于/cmp][18m/ARprop]的[桁架/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[密拼板/obj]的[高度/prop][允许偏差/prop][是/cmp][-4mm~+2mm/Rprop]
[给排水管线/obj]和[电气管线/obj]的[敷设间距/prop][应不小于/cmp][200mm/Rprop]
[预制管道/obj]的[纵向水平度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[门洞/obj]的[宽度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[墙/sobj]的[顶面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[管线集成工程/sobj]的[管道/obj][预埋位置/prop][距离/prop][构件边缘/obj][不小于/cmp][150mm/Rprop]
[墙板/sobj]的[横向裂缝/obj]的[检验方法/Rprop][是/cmp][尺量/obj]
[长度/prop][大于/cmp][6m/ARprop]的[柱/obj]的[构件垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[使用涂料/ARprop]的[预制保温外壳/obj]的[表面平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][2m靠尺/obj]
[钢平台/obj]的[平台长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[柱/obj]的[侧向弯曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[多节/SRprop][柱/sobj]的[单节柱/obj]的[垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[墙/sobj]的[顶面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[夹心保温/ARprop][外墙板/obj]的[热工性能/prop]的[检验方法/Rprop][是/cmp][核查出厂抽样检验报告/obj]
[墙板/obj]的[墙面垂直度/prop][允许偏差/prop][是/cmp][+3mm/Rprop]
[墙板/obj]的[宽度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[多节/SRprop][柱/sobj]的[单节柱/obj]的[垂直度/prop][允许偏差/prop][是/cmp][h/1000/Rprop]且[不应大于/cmp][10mm/Rprop]
[预制混凝土构件/sobj]的[预埋件/obj]的[规格/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[铝合金/sobj]的[梁侧模/obj][内部尺寸安装/prop][允许偏差/prop][是/cmp][+4mm,5mm/Rprop]
[长度/prop][小于等于/cmp][6m/ARprop]的[柱/obj]的[构件垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经纬仪/obj]
[铝合金/sobj]的[柱模板/obj][平整度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[铝合金/sobj]的[墙模板/obj][平整度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[窗洞/obj]的[宽度/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[铝合金/sobj]的[梁底模板/obj]的[表面平整度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[梁/sobj]的[受力支托（支承面）表面/obj]至[第一/ARprop][安装孔/obj][距离/prop]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[柱/obj]的[构件中心线对轴线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经纬仪/obj]
[不外露/SRprop]的[柱/sobj]的[侧面/obj]的[相邻构件平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][塞尺/Rprop]
[预制部件/obj]的[平面位移安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[窗洞/obj]的[高度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[外墙挂板/obj]的[相邻构件平整度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[柱/sobj]的[截面/obj]的[尺寸/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[长度/prop][大于等于/cmp][12m/ARprop]且[小于/cmp][18m/ARprop]的[梁/obj]的[长度/prop][允许偏差/prop][是/cmp][-10mm~+10mm/Rprop]
[板/sobj]的[支座/obj]的[中心位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[单层/ARprop][柱/obj]的[弯曲矢高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[楼面层/ARprop][叠合板/obj]的[标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[长度/prop][大于/cmp][24m/SRprop]的[钢桁架/sobj]的[两端支承面/obj][最外侧/prop][距离/prop][允许偏差/prop][是/cmp][-10mm~+5mm/Rprop]
[不外露/SRprop]的[墙/sobj]的[侧面/obj]的[相邻构件平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][塞尺/Rprop]
[墙/sobj]的[顶面/obj]的[构件标高/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[设计要求起拱/ARprop]的[钢桁架/obj]的[桁架跨中拱度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[板/sobj]的[底面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[多节/SRprop][柱/sobj]的[单节柱/obj]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][经维仪/obj]
[墙板/sobj]的[侧面损伤/obj]的[长度/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[钢桁架/obj]的[相邻节间弦杆弯曲/prop][允许偏差/prop][是/cmp][l/1000/Rprop]
[长度/prop][大于/cmp][24m/SRprop]的[钢桁架/sobj]的[桁架最外端/ARprop][两个孔/obj][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[预埋件/obj]的[检查数量/Rprop][是/cmp][全数检查/obj]
[板/sobj]的[底面/obj]的[构件标高/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[多节/SRprop][柱/sobj]的[底层柱/obj][柱底轴线对定位轴线偏移/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[电盒/obj]与[混凝土面/obj][平面高差/prop][允许偏差/prop][是/cmp][-5mm/Rprop]
[墙板/sobj]的[板厚方向/ARprop]的[掉角/obj][应小于等于/cmp][4/<UNK>/Rprop]
[钢平台/sobj]的[平台支柱/obj]的[弯曲矢高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[热箱/sobj]的[外壁/obj]和[周边壁面/obj]的[距离/prop][不小于/cmp][1000mm/Rprop]
[预制混凝土构件/sobj][钢筋浆锚连接/ARprop]用的[灌浆料/obj]的[检测参数/Rprop][是/cmp][抗压强度/obj]
[墙板/obj]的[翘曲弯曲/prop][允许偏差/prop][是/cmp][1/1000/Rprop]且[小于等于/cmp][+20mm/Rprop]
[焊接实腹/ARprop][钢梁/obj]的[扭曲/prop][允许偏差/prop][是/cmp][l/250/Rprop]且[不大于/cmp][10mm/Rprop]
[受压构件/obj]的[弯曲矢高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[预制混凝土构件/sobj][钢筋浆锚连接/ARprop]用的[灌浆料/obj]的[检测参数/Rprop][是/cmp][竖向膨胀率/obj]
[焊接实腹/ARprop][钢梁/obj]的[侧弯矢高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[设计未要求起拱/ARprop]的[焊接实腹/ARprop][钢梁/obj]的[拱度/prop][允许偏差/prop][是/cmp][-5mm~+10mm/Rprop]
[预留洞/obj]的[深度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[铝合金/sobj]的[单跨楼板/obj]的[长宽尺寸累计误差安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[柱/sobj]的[内表面/obj]的[表面平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][塞尺/Rprop]
[预留洞/obj]的[尺寸/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[预制部件/obj]的[同一平面上/prop][允许偏差/prop][是/cmp][3mm/Rprop]
[多节/SRprop][柱/sobj]的[底层柱/obj][柱底轴线对定位轴线偏移/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经维仪/obj]
[牛腿端孔/obj]到[柱轴线/obj][距离/prop][大于/cmp][1000mm/SRprop]的[多节/SRprop]的[钢柱/sobj]的[牛腿翘曲/prop][允许偏差/prop][是/cmp][+3mm/Rprop]
[墙板/sobj]的[板厚方向/ARprop]的[掉角/obj]的[检验方法/Rprop][是/cmp][尺量/obj]
[桁架/sobj]的[支垫/obj]的[中心位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[多节/SRprop][柱/sobj]的[单节柱/obj]的[垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经维仪/obj]
[叠合梁/sobj]的[截面/obj]的[尺寸/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[多节/SRprop][柱/sobj]的[单节柱/obj]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[无垫板/ARprop]的[焊缝间隙/obj][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[拉毛粗糙面/obj]的[沟槽平均间距/prop][允许偏差/prop][是/cmp][-30mm~+30mm/Rprop]
[冲毛粗糙面/obj]的[深度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][深度尺量测/obj]
[长度/prop][小于等于/cmp][3m/SRprop]的[墙板/sobj]的[缺棱/obj]的[检验方法/Rprop][是/cmp][观察/obj]
[端部/obj][有/cmp][凸缘支座板/obj]的[焊接实腹/SRprop][钢梁/sobj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[预制管道/obj]的[同一平面上/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[墙板/obj]的[板缝垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[长度/prop][大于等于/cmp][18m/ARprop]的[楼板/obj]的[长度/prop][允许偏差/prop][是/cmp][-20mm~+20mm/Rprop]
[柱/sobj]的[连接处/obj]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[预制部件/obj]的[平面位移安装/prop][允许偏差/prop][是/cmp][10mm/Rprop]
[其他形式/ARprop]的[焊接实腹/ARprop][钢梁/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[多节/SRprop]的[钢柱/sobj]的[铣平面/obj]到[第一排/ARprop][安装孔/obj][距离/prop][允许偏差/prop][是/cmp][-1mm~+1mm/Rprop]
[梁/sobj]的[支座/obj]的[中心位置/prop][允许偏差/prop][是/cmp][+10mm/Rprop]
[柱/sobj]的[支垫/obj]的[中心位置/prop][允许偏差/prop][是/cmp][+10mm/Rprop]
[预制保温外壳/obj]的[厚度/prop][允许偏差/prop][是/cmp][-0.05mm~+0.1mm/Rprop]
[灌浆套筒/obj]的[检验指标/Rprop][包括/cmp][尺寸偏差/obj]
[预制部件/obj]的[横向水平度安装/prop][允许偏差/prop][是/cmp][1‰/Rprop]
[预制混凝土构件/sobj]的[预埋件/obj]的[数量/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[设计要求起拱/ARprop]的[焊接实腹/ARprop][钢梁/obj]的[拱度/prop][允许偏差/prop][是/cmp][-l/5000~+l/5000/Rprop]
[钢平台/sobj]的[平台支柱/obj]的[弯曲矢高/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[热箱/obj]的[进深尺寸/prop][不宜小于/cmp][1500mm/Rprop]
[牛腿端孔/obj]到[柱轴线/prop][距离/prop][大于/cmp][1000mm/SRprop]的[多节/SRprop][钢柱/sobj]的[牛腿扭曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[高度/prop][小于等于/cmp][10m/ARprop]的[单层/ARprop][柱/obj]的[柱轴线垂直度/prop][允许偏差/prop][是/cmp][h/1000/Rprop]
[墙板/obj]的[对角线差/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[主结构构件/sobj]的[连接处/obj]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[桁架/obj]的[构件倾斜度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经纬仪/obj]
[墙板/obj]的[翘曲弯曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][调平尺/obj][在两端量测/Rprop]
[铝合金/sobj]的[底模/obj][标号安装/prop][允许偏差/prop][检验方法/Rprop][是/cmp][吊线/obj]
[桁架/obj]的[构件倾斜度/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[单节/SRprop]的[钢柱/sobj]的[柱底面/obj]到[柱端与桁架连接/ARprop]的[最上一个/ARprop][安装孔/obj][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[板/obj]的[构件中心线对轴线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经纬仪/obj]
[墙板/sobj]的[接缝/obj]的[宽度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[夹心保温/ARprop][外墙板/obj]的[热工性能/prop]的[检验方法/Rprop][是/cmp][测量保温材料厚度/obj]
[铝合金/sobj]的[楼板模板/obj]的[表面平整度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[热箱/sobj][开口/obj]的[宽/prop][不宜小于/cmp][4000mm/Rprop]
[预制部件/obj]的[间距/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][直尺/Rprop]
[楼板/obj]的[高度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[墙板/sobj]的[横向裂缝/obj]的[检验方法/Rprop][是/cmp][观察/obj]
[墙板/obj]的[侧向弯曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][直尺量测/obj][最大侧向弯曲处/Rprop]
[钢桁架/obj]的[桁架跨中高度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[铝合金/sobj]的[柱模板/obj][内部尺寸安装/prop][允许偏差/prop][是/cmp][+4mm,5mm/Rprop]
[钢平台/obj]的[钢梯宽度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[钢平台/obj]的[平台表面平面度（1m范围内）/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][1m直尺/obj]
[吊钉/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[铝合金/sobj]的[相邻模板/obj]的[拼缝缝隙宽度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][2m塞尺/obj]
[牛腿端孔/obj]到[柱轴线/obj][距离/prop][大于/cmp][1000mm/SRprop]的[多节/SRprop][钢柱/sobj]的[牛腿扭曲/prop][允许偏差/prop][是/cmp][+3mm/Rprop]
[梁/sobj]的[顶面/obj]的[构件标高/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[长度/prop][大于等于/cmp][12m/ARprop]且[小于/cmp][18m/ARprop]的[柱/obj]的[长度/prop][允许偏差/prop][是/cmp][-10mm~+10mm/Rprop]
[多节/SRprop][钢柱/sobj]的[非连接处/sobj]的[截面/obj][尺寸/prop][允许偏差/prop][是/cmp][-4mm~+4mm/Rprop]
[牛腿端孔/obj]到[柱轴线/obj][距离/prop][小于等于/cmp][1000mm/SRprop]的[多节/SRprop][钢柱/sobj]的[牛腿扭曲/prop][允许偏差/prop][是/cmp][+2mm/Rprop]
[预制部件/obj]的[平面位移安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经维仪/obj]
[长度/prop][小于/cmp][12m/ARprop]的[桁架/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[预制管道/obj]的[间距/prop][允许偏差/prop][是/cmp][15mm/Rprop]
[预制部件/obj]的[平面位移安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[吊环/obj]与[混凝土面/obj][平面高差/prop][允许偏差/prop][是/cmp][-5mm/Rprop]
[长度/prop][大于/cmp][3m/SRprop]的[墙板/sobj]的[侧面损伤/obj][应小于/cmp][3处/Rprop]
[预制管道/obj]的[标高位移安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[铝合金/sobj]的[相邻模板/obj]的[表面高低差安装/prop][允许偏差/prop][是/cmp][1.5mm/Rprop]
[栏杆/obj]的[高度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[铝合金/sobj]的[梁侧模板/obj][平整度安装/prop][允许偏/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[预制管道/obj]的[横向水平度安装/prop][允许偏差/prop][是/cmp][1‰/Rprop]
[梁/obj]的[构件倾斜度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[梁/sobj]的[内表面/obj]的[表面平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][塞尺/Rprop]
[钢梯/obj]的[安装孔距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[多节/ARprop][柱/obj]的[柱子定位轴线/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[桁架节点/obj]的[间距/prop][允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
[楼板/sobj]的[内表面/obj]的[表面平整度/prop][允许偏差/prop][是/cmp][+4mm/Rprop]
[高度/prop][大于/cmp][10m/ARprop]的[单层/ARprop][柱/obj]的[柱轴线垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经维仪/obj]
[预埋螺栓/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][+2mm/Rprop]
[墙板/obj]的[宽度/prop][允许偏差/prop][是/cmp][-4mm~+4mm/Rprop]
[夹心保温/ARprop][外墙板/obj]的[热工性能/prop]的[检验方法/Rprop][是/cmp][核查出厂合格证明文件/obj]
[门洞/obj]的[宽度/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[预制管道/obj]的[平面位移安装/prop][允许偏差/prop][是/cmp][10mm/Rprop]
[长度/prop][大于等于/cmp][18m/ARprop]的[梁/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[板/sobj]的[支垫/obj]的[中心位置/prop][允许偏差/prop][是/cmp][+10mm/Rprop]
[使用卷材/ARprop]的[预制保温外壳/obj]的[表面平整度/prop][允许偏差/prop][是/cmp][5mm/Rprop]
[现场淋水检测时/SRprop]的[外墙板/sobj]的[淋水管线/obj][内径/prop][宜为/cmp][20±5mm/Rprop]
[预埋螺栓/obj]的[外露长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[受压构件/obj]的[弯曲矢高/prop][允许偏差/prop][是/cmp][1/1000/Rprop]且[不应大于/cmp][10mm/Rprop]
[多节/SRprop]的[钢柱/sobj]的[两端最外侧安装孔/obj][距离/prop][允许偏差/prop][是/cmp][-2mm~+2mm/Rprop]
[铝合金/sobj]的[梁底模板/obj]的[表面平整度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][2m塞尺/obj]
[长度/prop][大于/cmp][3m/SRprop]的[墙板/sobj]的[缺棱/obj]的[检验方法/Rprop][是/cmp][尺量/obj]
[键槽/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[栏杆立柱/obj]的[间距/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[预制管道/obj]的[平面位移安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经维仪/obj]
[预制部件/obj]的[标高位移安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[外露/SRprop]的[墙/sobj]的[侧面/obj]的[相邻构件平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][2m靠尺/Rprop]
[楼面层/ARprop][叠合板/obj]的[搁置长度/prop][允许偏差/prop][是/cmp][0~+15mm/Rprop]
[预留洞/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[长度/prop][小于/cmp][5m/ARprop]的[钢筋桁架模板/obj]的[长度/prop][允许偏差/prop][是/cmp][-4mm~+4mm/Rprop]
[楼板/obj]的[侧向弯曲/prop][允许偏差/prop][是/cmp][1/1000/Rprop]且[小于等于/cmp][10mm/Rprop]
[铝合金/sobj]的[墙模板/obj][平整度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[预制部件/obj]的[标高位移安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经维仪/obj]
[墙板/sobj]的[缺棱/obj][应小于等于/cmp][1处（每侧）/Rprop]
[钢平台/sobj]的[平台支柱/obj]的[高度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[梁/sobj]的[顶面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[管线集成工程/sobj]的[消防配电线路导管/obj]的[保护层厚度/prop][不小于/cmp][30mm/Rprop]
[使用涂料/ARprop]的[预制保温外壳/obj]的[表面平整度/prop][允许偏差/prop][是/cmp][10mm/Rprop]
[预制围墙板/sobj]的[面裂缝/obj]的[宽度/prop][是/cmp][0.5mm~1mm/Rprop]
[预制管道/obj]的[标高位移安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[板/sobj]的[支垫/obj]的[中心位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[墙板/sobj]的[内表面/obj]的[表面平整度/prop][允许偏差/prop][是/cmp][+4mm/Rprop]
[一般项目/obj]的[质量合格点率/prop][不小于/cmp][80%/Rprop]
[受压构件/obj]的[弯曲矢高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[拉毛粗糙面/obj]的[沟槽平均间距/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺量测/obj]
[楼板/obj]的[侧向弯曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[钢平台/obj]的[平台长度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[卫生间/sobj]的[地漏/obj]的[顶标高/prop][应低于/cmp][地面/obj][5mm~10mm/Rprop]
[牛腿端孔/obj]到[柱轴线/prop][距离/prop][小于等于/cmp][1000mm/SRprop]的[多节/SRprop][钢柱/sobj]的[牛腿扭曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][直角尺/obj]
[预制混凝土构件/sobj][钢筋套筒灌浆连接/ARprop]用的[灌浆料/obj]的[检测参数/Rprop][是/cmp][抗压强度/obj]
[长度/prop][小于等于/cmp][5m/ARprop]的[钢筋桁架模板/obj]的[长度/prop][允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
[预埋套筒/sobj]的[螺母/obj][中心线位置/prop][允许偏差/prop][是/cmp][+2mm/Rprop]
[预制部件/obj]的[标高位移安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[单节/SRprop]的[钢柱/sobj]的[柱身/obj][弯曲矢高/prop][允许误差/prop]的[检验方法/Rprop][是/cmp][直角尺/obj]
[铝合金/sobj]的[模板/obj][垂直度安装/prop][允许偏差/prop][是/cmp][5mm/Rprop]
[单节/SRprop]的[钢柱/sobj]的[柱身/obj][弯曲矢高/prop][允许误差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[墙板/obj]的[板缝垂直度/prop][允许偏差/prop][是/cmp][+3mm/Rprop]
[柱/sobj]的[截面/obj]的[尺寸/prop][允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
[多节/SRprop]的[钢柱/sobj]的[铣平面/obj]到[第一排安装孔/obj][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[夹心保温/ARprop][外墙板/obj]的[热工性能/prop]的[检验方法/Rprop][是/cmp][核查出厂型式检验报告/obj]
[预留洞/obj]的[中心线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[梁/obj]的[构件中心线对轴线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[基础/obj]的[构件中心线对轴线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经纬仪/obj]
[桁架/sobj]的[截面/obj]的[尺寸/prop][允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
[梁/sobj]的[支座/obj]的[中心位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[钢筋/obj][直径/prop]的[检验方法/Rprop][是/cmp][检查质量证明文件/obj]
[预制围墙板/sobj]的[缺楞掉角/obj]的[宽度/prop][是/cmp][10mm~25mm/Rprop]
[单层/SRprop]的[柱/sobj]的[受力支托（支承面）表面/obj]至[第一安装孔/obj][距离/prop]的[允许偏差/prop][是/cmp][-1mm~+1mm/Rprop]
[外露/SRprop]的[板/sobj]的[底面/obj]的[相邻构件平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][塞尺/Rprop]
[单层/SRprop][柱/sobj]的[柱脚底座/obj][中心线对定位轴线偏移/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[压痕粗糙面/obj]的[深度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺量测/obj]
[单节/SRprop]的[钢柱/sobj]的[牛腿面/obj]的[翘曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[预制管道/obj]的[纵向水平度安装/prop][允许偏差/prop][是/cmp][1‰/Rprop]
[铝合金/sobj]的[梁侧模/obj][内部尺寸安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[墙板/sobj]的[板长方向/ARprop]的[掉角/obj][应小于等于/cmp][300mm/Rprop]
[单节/SRprop]的[钢柱/sobj]的[牛腿面/obj]的[翘曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[线盒/obj]的[中心线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[栏杆/obj]的[高度/prop][允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
[长度/prop][大于/cmp][24m/SRprop]的[钢桁架/sobj]的[桁架最外端/ARprop][两个孔/obj][距离/prop][允许偏差/prop][是/cmp][-10mm~+5mm/Rprop]
[其他形式/ARprop]的[焊接实腹/ARprop][钢梁/obj]的[长度/prop][允许偏差/prop][是/cmp][-l/2500~+l/2500,-10mm~+10mm/Rprop]
[钢筋/obj][位置/prop]的[检查数量/Rprop][是/cmp][全数检查/obj]
[墙板/sobj]的[缺棱/obj]的[长度/prop][应小于等于/cmp][300mm/Rprop]
[灌浆套筒/sobj]的[连接钢筋/obj][中心线位置/prop]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[墙板/sobj]的[纵向裂缝/obj]的[宽度/prop][应小于/cmp][0.2mm/Rprop]
[板/obj]的[构件中心线对轴线位置/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[铝合金/sobj]的[柱模板/obj][内部尺寸安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[使用涂料/ARprop]的[预制保温外壳/obj]的[表面平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][楔形塞尺/obj]
[墙/obj]的[构件中心线对轴线位置/prop][允许偏差/prop][是/cmp][+8mm/Rprop]
[不外露/SRprop]的[梁/sobj]的[底面/obj]的[相邻构件平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][2m靠尺/Rprop]
[插筋/obj]的[规格/prop]的[检验方法/Rprop][包括/cmp][观察/obj]
[窗洞/obj]的[对角线差/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[长度/prop][大于等于/cmp][18m/ARprop]的[梁/obj]的[长度/prop][允许偏差/prop][是/cmp][-20mm~+20mm/Rprop]
[门洞/obj]的[中心线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[外墙挂板/obj]的[相邻构件平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][2m靠尺/ARprop][尺量/obj]
[钢板/ARprop][剪力墙/obj][平面外/prop]的[允许偏差/prop][是/cmp][l/250+10mm/Rprop]且[不应大于/cmp][30mm/Rprop]
[实腹/SRprop]的[梁/sobj]的[两端最外侧安装孔/obj][距离/prop]的[允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
[吊钉/obj]的[中心线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[焊接实腹/ARprop][钢梁/obj]的[侧弯矢高/prop][允许偏差/prop][是/cmp][l/2000/Rprop]且[不大于/cmp][10mm/Rprop]
[墙板/obj]的[墙面垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][2m托线板/obj]
[墙板/sobj]的[纵向裂缝/obj]的[数量/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[柱/obj]的[构件中心线对轴线位置/prop][允许偏差/prop][是/cmp][+8mm/Rprop]
[楼板/obj]的[厚度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[设计未要求起拱/ARprop]的[钢桁架/obj]的[桁架跨中拱度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[梁/sobj]的[底面/obj]的[构件标高/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[长度/prop][大于/cmp][6m/ARprop]的[柱/obj]的[构件垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经纬仪/obj]
[预制混凝土构件/sobj][钢筋套筒灌浆连接/ARprop]用的[灌浆料/obj]的[检测参数/Rprop][是/cmp][竖向膨胀率/obj]
[设计要求起拱/ARprop]的[焊接实腹/ARprop][钢梁/obj]的[拱度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[长度/prop][大于/cmp][5m/ARprop]的[钢筋桁架模板/obj]的[宽度/prop][允许偏差/prop][是/cmp][-4mm~+4mm/Rprop]
[梁/sobj]的[截面/obj]的[尺寸/prop][允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
[铝合金/sobj]的[楼板模板/obj]的[表面平整度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][2m塞尺/obj]
[墙板/obj]的[侧向弯曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[多节/SRprop]的[钢柱/sobj]的[一节柱/obj]的[柱身扭曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[预留孔/obj]的[深度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[冲毛粗糙面/obj]的[深度/prop][允许偏差/prop][是/cmp][+2mm/Rprop]
[楼板/obj]的[宽度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[梁/sobj]的[支垫/obj]的[中心位置/prop][允许偏差/prop][是/cmp][+10mm/Rprop]
[预制管道/obj]的[标高位移安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经维仪/obj]
[牛腿端孔/obj]到[柱轴线/obj][距离/prop][小于等于/cmp][1000mm/SRprop]的[多节/SRprop]的[钢柱/sobj]的[牛腿翘曲/prop][允许偏差/prop][是/cmp][+2mm/Rprop]
[长度/prop][大于/cmp][6m/ARprop]的[墙/obj]的[构件垂直度/prop][允许偏差/prop][是/cmp][+10mm/Rprop]
[墙板/sobj]的[外表面/obj]的[表面平整度/prop][允许偏差/prop][是/cmp][+3mm/Rprop]
[端部/obj][高度/prop][小于等于/cmp][2000mm/SRprop]的[焊接实腹/SRprop][钢梁/sobj]的[端部/obj][高度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[夹心保温/ARprop][外墙板/obj]的[保温材料厚度/prop]的[检查数量/Rprop][是/cmp][全数检查/obj]
[墙/sobj]的[支垫/obj]的[中心位置/prop][允许偏差/prop][是/cmp][+10mm/Rprop]
[梁/obj]的[构件搁置长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[多节/ARprop][柱/obj]的[全高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[长度/prop][小于等于/cmp][6m/ARprop]的[墙/obj]的[构件垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[钢平台/obj]的[梯梁长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[长度/prop][小于等于/cmp][3m/SRprop]的[墙板/sobj]的[缺棱/obj]的[检验方法/Rprop][是/cmp][尺量/obj]
[预埋螺栓/obj]的[中心线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[墙板/sobj]的[纵向裂缝/obj]的[总长/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[夹心保温/ARprop][外墙板/obj]的[保温材料厚度/prop]的[检验方法/Rprop][是/cmp][核查出厂抽样检验报告/obj]
[长度/prop][小于等于/cmp][24m/SRprop]的[钢桁架/sobj]的[桁架最外端/ARprop][两个孔/obj][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[预制部件/obj]的[横向水平度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[长度/prop][大于等于/cmp][12m/ARprop]且[小于/cmp][18m/ARprop]的[梁/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[牛腿端孔/obj]到[柱轴线/prop][距离/prop][大于/cmp][1000mm/SRprop]的[多节/SRprop][钢柱/sobj]的[牛腿扭曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][直角尺/obj]
[设计要求起拱/ARprop]的[钢桁架/obj]的[桁架跨中拱度/prop][允许偏差/prop][是/cmp][-l/5000~+l/5000/Rprop]
[牛腿端孔/obj]到[柱轴线/prop][距离/prop][小于等于/cmp][1000mm/SRprop]的[多节/SRprop][钢柱/sobj]的[牛腿翘曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[楼板/obj]的[翘曲弯曲/prop][允许偏差/prop][是/cmp][1/2000/Rprop]且[小于等于/cmp][+20mm/Rprop]
[墙板/obj]的[长度/prop][允许偏差/prop][是/cmp][-4mm~+4mm/Rprop]
[不外露/SRprop]的[梁/sobj]的[底面/obj]的[相邻构件平整度/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[铝合金/sobj]的[柱模板/obj][平整度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[叠合梁/sobj]的[截面/obj]的[尺寸/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[墙板/sobj]的[侧面损伤/obj]的[深度/prop][应小于等于/cmp][50mm/Rprop]
[长度/prop][小于等于/cmp][24m/SRprop]的[钢桁架/sobj]的[两端支承面/obj][最外侧/prop][距离/prop][允许偏差/prop][是/cmp][-7mm~+3mm/Rprop]
[多节/ARprop][柱/obj]的[全高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[长度/prop][大于等于/cmp][18m/ARprop]的[柱/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[预埋线管/obj]的[中心线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[钢筋/obj][直径/prop]的[检查数量/Rprop][是/cmp][全数检查/obj]
[门洞/obj]的[对角线差/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[钢平台/sobj]的[平台支柱/obj]的[弯曲矢高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[外墙构件/obj]的[拼接缝防水嵌缝材料/prop]的[检测参数/Rprop][是/cmp][流动性/obj]
[桁架/obj]的[构件中心线对轴线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[预制部件/obj]的[间距/prop][允许偏差/prop][是/cmp][15mm/Rprop]
[混凝土/obj][强度/prop]的[检验方法/Rprop][是/cmp][检查质量证明文件/obj]
[预埋板/obj]与[混凝土面/obj][平面高差/prop][允许偏差/prop][是/cmp][-5mm/Rprop]
[键槽/obj]的[高度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[预制管道/obj]的[横向水平度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[板/obj]的[构件搁置长度/prop][允许偏差/prop][是/cmp][-10mm~+10mm/Rprop]
[多节/SRprop][钢柱/sobj]的[连接处/sobj]的[截面/obj][尺寸/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[墙板/sobj]的[侧面损伤/obj]的[深度/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[牛腿端孔/obj]到[柱轴线/prop][距离/prop][大于/cmp][1000mm/SRprop]的[多节/SRprop][钢柱/sobj]的[牛腿翘曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][直角尺/obj]
[多节/SRprop][钢柱/sobj]的[柱脚底板/obj][平面度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][1m直尺/obj]
[桁架/sobj]的[受力支托（支承面）表面/obj]至[第一/ARprop][安装孔/obj][距离/prop]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[墙板/sobj]的[缺棱/obj]的[深度/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[预留孔洞/obj]的[位置/prop]的[检验方法/Rprop][包括/cmp][钢尺/obj]
[主结构构件/sobj]的[连接处/obj]的[允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
[预制部件/obj]的[纵向水平度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[长度/prop][小于等于/cmp][6m/ARprop]的[柱/obj]的[构件垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[插筋/obj]的[数量/prop]的[检验方法/Rprop][包括/cmp][观察/obj]
[夹心保温/ARprop][外墙板/obj]的[保温材料厚度/prop]的[检验方法/Rprop][是/cmp][核查出厂型式检验报告/obj]
[钢筋桁架/obj]的[高度/prop][允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
[墙板/sobj]的[外表面/obj]的[表面平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][塞尺/Rprop]
[木砖/obj]与[混凝土面/obj][平面高差/prop][允许偏差/prop][是/cmp][-5mm/Rprop]
[楼板/sobj]的[内表面/obj]的[表面平整度/prop][允许偏差/prop][是/cmp][+4mm/Rprop]
[墙/sobj]的[顶面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[梁/obj]的[构件倾斜度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[现场淋水检测时/SRprop]的[外墙板/sobj]的[淋水管线/sobj]的[淋水孔/obj]的[直径/prop][宜为/cmp][3mm/Rprop]
[楼面层/ARprop][叠合板/obj]的[搁置长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[柱/sobj]的[顶面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[外露/SRprop]的[柱/sobj]的[侧面/obj]的[相邻构件平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][2m靠尺/Rprop]
[密拼板/obj]的[高度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[预埋套筒/sobj]的[螺母/obj][中心线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[外露/SRprop]的[梁/sobj]的[底面/obj]的[相邻构件平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][2m靠尺/Rprop]
[单层/ARprop][柱/obj]的[弯曲矢高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[拉毛粗糙面/obj]的[深度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][深度尺量测/obj]
[预留孔/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[钢平台/obj]的[平台宽度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[钢平台/obj]的[平台两对角线/prop][允许偏差/prop][是/cmp][+6mm/Rprop]
[灌浆套筒/sobj]的[连接钢筋/obj][钢筋外露长度/prop]的[允许偏差/prop][是/cmp][+10mm/Rprop]
[多节/SRprop][钢柱/sobj]的[非连接处/sobj]的[截面/obj][尺寸/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[预留洞/obj]的[深度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[焊接实腹/ARprop][钢梁/obj]的[侧弯矢高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[墙板/sobj]的[纵向裂缝/obj]的[总长/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[不外露/SRprop]的[墙/sobj]的[侧面/obj]的[相邻构件平整度/prop][允许偏差/prop][是/cmp][+8mm/Rprop]
[钢筋锚固板/obj]的[连接质量/prop]的[检验方法/Rprop][是/cmp][检查质量证明文件/obj]
[牛腿端孔/obj]到[柱轴线/prop][距离/prop][小于等于/cmp][1000mm/SRprop]的[多节/SRprop][钢柱/sobj]的[牛腿翘曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][直角尺/obj]
[钢筋/obj][位置/prop]的[检验方法/Rprop][是/cmp][检查质量证明文件/obj]
[铝合金/sobj]的[梁底模板/obj]的[表面平整度安装/prop][允许偏差/prop][是/cmp][3mm/Rprop]
[铝合金/sobj]的[墙模板/obj][平整度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[墙板/obj]的[轴线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经纬仪/obj]
[梁/sobj]的[连接处/obj]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[预留孔/obj]的[深度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[预制管道/obj]的[平面位移安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[多节/SRprop]的[柱/sobj]的[铣平面/obj]至[第一/ARprop][安装孔/obj][距离/prop]的[允许偏差/prop][是/cmp][-1mm~+1mm/Rprop]
[灌浆套筒/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][+2mm/Rprop]
[键槽/obj]的[中心线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[无吊车梁/ARprop]的[单层/ARprop][柱/obj]的[柱基准点标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[铝合金/sobj]的[梁底模板/obj]的[表面平整度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][2m靠尺/obj]
[墙板/sobj]的[板长方向/ARprop]的[掉角/obj]的[检验方法/Rprop][是/cmp][观察/obj]
[墙板/sobj]的[侧面损伤/obj]的[检验方法/Rprop][是/cmp][尺量/obj]
[柱/sobj]的[顶面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[铝合金/sobj]的[梁侧模板/obj][平整度安装/prop][允许偏差/prop][是/cmp][3mm/Rprop]
[设计要求起拱/ARprop]的[钢桁架/obj]的[桁架跨中拱度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[线盒/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[多节/ARprop][柱/obj]的[柱子定位轴线/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经维仪/obj]
[窗洞/obj]的[宽度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[外墙挂板/obj]的[相邻构件平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][塞尺/Rprop]
[梁/sobj]的[连接处/obj]的[允许偏差/prop][是/cmp][+2mm/Rprop]
[墙板/sobj][不允许有/cmp][横向裂缝/obj]
[单层/SRprop][柱/sobj]的[柱脚底座/obj][中心线对定位轴线偏移/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[楼板/obj]的[厚度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[墙板/sobj]的[纵向裂缝/obj]的[宽度/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[梁/sobj]的[受力支托（支承面）表面/obj]至[第一安装孔/obj][距离/prop]的[允许偏差/prop][是/cmp][-1mm~+1mm/Rprop]
[墙板/sobj]的[侧面损伤/obj]的[长度/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[桁架/sobj]的[支座/obj]的[中心位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[墙板/sobj]的[板长方向/ARprop]的[掉角/obj]的[检验方法/Rprop][是/cmp][尺量/obj]
[设计未要求起拱/ARprop]的[钢桁架/obj]的[桁架跨中拱度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[梁/sobj]的[连接处/obj]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[拉毛粗糙面/obj]的[深度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺量测/obj]
[夹心保温/ARprop][外墙板/obj]的[保温材料厚度/prop]的[检查数量/Rprop][是/cmp][每种规格抽查3块/obj]
[预埋套筒/sobj]的[螺母/obj]与[混凝土面/obj][平面高差/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[楼板/obj]的[翘曲弯曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][调平尺/obj][在两端量测/Rprop]
[长度/prop][大于/cmp][6m/ARprop]的[墙/obj]的[构件垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[铝合金/sobj]的[墙模板/obj][轴线位置安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[铝合金/sobj]的[柱模板/obj][轴线位置安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[牛腿端孔/obj]到[柱轴线/prop][距离/prop][小于等于/cmp][1000mm/SRprop]的[多节/SRprop][钢柱/sobj]的[牛腿扭曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[板/sobj]的[底面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[墙板/sobj]的[缺棱/obj]的[长度/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[墙板/sobj]的[缺棱/obj]的[深度/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[有垫板/ARprop]的[焊缝间隙/obj][允许偏差/prop][是/cmp][-2mm~+3mm/Rprop]
[长度/prop][小于等于/cmp][24m/SRprop]的[钢桁架/sobj]的[两端支承面/obj][最外侧/prop][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[多节/SRprop]的[钢柱/sobj]的[一节柱/obj]的[柱身扭曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[焊接实腹/ARprop][钢梁/obj]的[扭曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[窗洞/obj]的[中心线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[吊环/obj]的[中心线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[钢平台/obj]的[钢梯宽度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[墙/sobj]的[支座/obj]的[中心位置/prop][允许偏差/prop][是/cmp][+10mm/Rprop]
[墙板/sobj]的[板厚方向/ARprop]的[掉角/obj]的[检验方法/Rprop][是/cmp][观察/obj]
[长度/prop][小于/cmp][12m/ARprop]的[楼板/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[梁/sobj]的[顶面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[梁/sobj]的[截面/obj]的[尺寸/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[柱/sobj]的[底面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[设备管线/sobj]的[预埋管/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][3mm/Rprop]
[灌浆套筒/sobj]的[连接钢筋/obj][钢筋外露长度/prop]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[墙板/sobj]的[缺棱/obj]的[检验方法/Rprop][是/cmp][尺量/obj]
[夹心保温/ARprop][外墙板/obj]的[保温材料厚度/prop]的[检验方法/Rprop][是/cmp][核查出厂合格证明文件/obj]
[墙板/obj]的[表面平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][塞尺/Rprop]
[设备管线/sobj]的[预埋螺栓/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][2mm/Rprop]
[钢梯/obj]的[纵向挠曲矢高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[楼板/obj]的[侧向弯曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][直尺量测/obj][最大侧向弯曲处/Rprop]
[长度/prop][小于/cmp][12m/ARprop]的[桁架/obj]的[长度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[门洞/obj]的[高度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[灌浆套筒/obj]的[检验指标/Rprop][包括/cmp][标识/obj]
[现场淋水检测时/SRprop]的[外墙板/sobj]的[淋水管线/obj]的[临水水压/prop][不应低于/cmp][0.<UNK>/Rprop]
[梁/obj]的[构件中心线对轴线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经纬仪/obj]
[灌浆套筒/obj]的[检验指标/Rprop][包括/cmp][外观质量/obj]
[多节/SRprop][钢柱/sobj]的[连接处/sobj]的[截面/obj][尺寸/prop][允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
[设备管线/sobj]的[预埋洞/obj]的[尺寸/prop][允许偏差/prop][是/cmp][+10,0mm/Rprop]
[长度/prop][大于等于/cmp][18m/ARprop]的[楼板/obj]的[长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[现场淋水检测时/ARprop]的[外墙板/obj]的[试验时间/prop][不应少于/cmp][30min/Rprop]
[墙板/obj]的[板缝垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][2m托线板/obj]
[预留孔洞/obj]的[位置/prop]的[检验方法/Rprop][包括/cmp][观察/obj]
[牛腿端孔/obj]到[柱轴线/prop][距离/prop][小于等于/cmp][1000mm/SRprop]的[多节/SRprop][钢柱/sobj]的[牛腿扭曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[预制管道/obj]的[平面位移安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[预制混凝土构件/sobj]的[预埋件/obj]的[位置/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[基础/obj]的[构件中心线对轴线位置/prop][允许偏差/prop][是/cmp][+15mm/Rprop]
[外露/SRprop]的[柱/sobj]的[侧面/obj]的[相邻构件平整度/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[预制管道/obj]的[标高位移安装/prop][允许偏差/prop][是/cmp][±10mm/Rprop]
[铝合金/sobj]的[柱模板/obj][轴线位置安装/prop][允许偏差/prop][是/cmp][3mm/Rprop]
[柱/obj]的[侧向弯曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][直尺量测/obj][最大侧向弯曲处/Rprop]
[单层/ARprop][柱/obj]的[弯曲矢高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][经维仪/obj]
[墙板/obj]的[洞口偏移/prop][允许偏差/prop][是/cmp][+8mm/Rprop]
[键槽/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[多节/ARprop][柱/obj]的[柱子定位轴线/prop][允许偏差/prop][是/cmp][+1mm/Rprop]
[墙板/sobj]的[接缝/obj]的[宽度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[长度/prop][小于等于/cmp][6m/ARprop]的[墙/obj]的[构件垂直度/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[多节/SRprop][钢柱/sobj]的[柱脚底板/obj][平面度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][塞尺/obj]
[梁/obj]的[构件搁置长度/prop][允许偏差/prop][是/cmp][-10mm~+10mm/Rprop]
[设备管线/sobj]的[预埋洞/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][10mm/Rprop]
[预制混凝土构件/sobj][钢筋浆锚连接/ARprop]用的[底部接缝坐浆料/obj]的[一个检验批/Rprop][是/cmp][按进场批次每50t/Rprop]
[铝合金/sobj]的[底模/obj][标号安装/prop][允许偏差/prop][检验方法/Rprop][是/cmp][水准仪/obj]
[铝合金/sobj]的[相邻模板/obj]的[表面高低差安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[单层/ARprop][柱/obj]的[弯曲矢高/prop][允许偏差/prop][是/cmp][-8mm~+5mm/Rprop]
[铝合金/sobj]的[底模/obj][标号安装/prop][允许偏差/prop][检验方法/Rprop][是/cmp][钢尺/obj]
[不外露/SRprop]的[板/sobj]的[底面/obj]的[相邻构件平整度/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[梁/obj]的[侧向弯曲/prop][允许偏差/prop][是/cmp][1/1000/Rprop]且[小于等于/cmp][10mm/Rprop]
[长度/prop][大于/cmp][3m/SRprop]的[墙板/sobj]的[缺棱/obj]的[检验方法/Rprop][是/cmp][观察/obj]
[墙板/sobj]的[缺棱/obj]的[长度/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[长度/prop][小于等于/cmp][24m/SRprop]的[钢桁架/sobj]的[桁架最外端/ARprop][两个孔/obj][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[墙板/obj]的[轴线位置/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[端部/obj][高度/prop][大于/cmp][2000mm/SRprop]的[焊接实腹/SRprop][钢梁/sobj]的[端部/obj][高度/prop][允许偏差/prop][是/cmp][-3mm~+3mm/Rprop]
[给排水/obj]的[间距/prop][应不小于/cmp][100mm/Rprop]
[插筋/obj]的[规格/prop]的[检验方法/Rprop][包括/cmp][钢尺/obj]
[板/obj]的[构件搁置长度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[多节/SRprop]的[钢柱/sobj]的[一节柱/obj]的[柱身扭曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[多节/SRprop][钢柱/sobj]的[柱脚底板/obj][平面度/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[多节/ARprop][柱/obj]的[柱子定位轴线/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[柱/sobj]的[顶面/obj]的[构件标高/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[铝合金/sobj]的[梁侧模板/obj][平整度安装/prop][允许偏/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[长度/prop][小于等于/cmp][6m/ARprop]的[柱/obj]的[构件垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[桁架/obj]的[构件倾斜度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[预制围墙板/sobj]的[缺楞掉角/obj]的[长度/prop][是/cmp][20mm~30mm/Rprop]
[压痕粗糙面/obj]的[沟槽平均间距/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][深度尺量测/obj]
[端部/obj][高度/prop][小于等于/cmp][2000mm/SRprop]的[焊接实腹/SRprop][钢梁/sobj]的[端部/obj][高度/prop][允许偏差/prop][是/cmp][-2mm~+2mm/Rprop]
[铝合金/sobj]的[墙模板/obj][轴线位置安装/prop][允许偏差/prop][是/cmp][3mm/Rprop]
[钢平台/obj]的[平台宽度/prop][允许偏差/prop][是/cmp][+6mm/Rprop]
[键槽/obj]的[高度/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[梁/obj]的[侧向弯曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[多节/SRprop]的[钢柱/sobj]的[柱身/obj][弯曲矢高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[设备管线/sobj]的[预留孔/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][3mm/Rprop]
[板/sobj]的[底面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[预制部件/obj]的[同一平面上/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][直尺/obj]
[铝合金/sobj]的[柱模板/obj][平整度安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[钢桁架/obj]的[桁架跨中高度/prop][允许偏差/prop][是/cmp][-10mm~+10mm/Rprop]
[铝合金/sobj]的[梁模板/obj][轴线位置安装/prop][允许偏差/prop][是/cmp][3mm/Rprop]
[焊接实腹/ARprop][钢梁/obj]的[扭曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[墙板/obj]的[表面平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][2m靠尺/Rprop]
[预制部件/obj]的[标高位移安装/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[外墙构件/obj]的[拼接缝防水嵌缝材料/prop]的[检测参数/Rprop][是/cmp][弹性恢复率/obj]
[单层/SRprop][柱/sobj]的[柱脚底座/obj][中心线对定位轴线偏移/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[墙板/sobj]的[缺棱/obj]的[检验方法/Rprop][是/cmp][观察/obj]
[预制管道/obj]的[间距/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][直尺/Rprop]
[墙板/obj]的[墙面垂直度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][吊线/obj]
[长度/prop][大于/cmp][3m/SRprop]的[墙板/sobj]的[缺棱/obj][应小于/cmp][3处/Rprop]
[无吊车梁/ARprop]的[单层/ARprop][柱/obj]的[柱基准点标高/prop][允许偏差/prop][是/cmp][-8mm~+5mm/Rprop]
[梁/sobj]的[受力支托（支承面）表面/obj]至[第一/ARprop][安装孔/obj][距离/prop]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][观察/obj]
[预制管道/obj]的[同一平面上/prop][允许偏差/prop][是/cmp][15mm/Rprop]
[板/sobj]的[顶面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][水准仪/obj]
[墙板/sobj]的[内表面/obj]的[表面平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][2m靠尺/Rprop]
[预制混凝土构件/sobj]的[预埋件/obj]的[位置/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[楼板/obj]的[高度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[墙板/obj]的[板缝水平度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[墙板/sobj]的[缺棱/obj]的[深度/prop][应小于等于/cmp][50mm/Rprop]
[板/sobj]的[支座/obj]的[中心位置/prop][允许偏差/prop][是/cmp][+10mm/Rprop]
[长度/prop][大于/cmp][3m/SRprop]的[墙板/sobj]的[侧面损伤/obj]的[检验方法/Rprop][是/cmp][尺量/obj]
[楼面层/ARprop][叠合板/obj]的[中心位移/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[梁/obj]的[构件中心线对轴线位置/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[单节/SRprop]的[钢柱/sobj]的[柱底面/obj]到[牛腿支承面/obj][距离/prop]的[允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[墙/sobj]的[底面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[木砖/obj]的[中心线位置/prop][允许偏差/prop][是/cmp][+5mm/Rprop]
[预留孔洞/obj]的[规格/prop]的[检验方法/Rprop][包括/cmp][观察/obj]
[预制混凝土构件/sobj]的[预埋件/obj]的[规格/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[长度/prop][小于等于/cmp][24m/SRprop]的[钢桁架/sobj]的[桁架最外端/ARprop][两个孔/obj][距离/prop][允许偏差/prop][是/cmp][-7mm~+3mm/Rprop]
[单节/SRprop]的[钢柱/sobj]的[牛腿面/obj]的[翘曲/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][直角尺/obj]
[单节/SRprop]的[钢柱/sobj]的[柱身/obj][弯曲矢高/prop][允许误差/prop][是/cmp][l1/1200/Rprop]且[不大于/cmp][12mm/Rprop]
[密拼板/obj]的[宽度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp]用[尺量/obj][两端及中间部，取其中偏差绝对值较大值/Rprop]
[梁/sobj]的[底面/obj]的[构件标高/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[设计未要求起拱/ARprop]的[焊接实腹/ARprop][钢梁/obj]的[拱度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[压痕粗糙面/obj]的[深度/prop][允许偏差/prop][是/cmp][+2mm/Rprop]
[墙板/sobj]的[纵向裂缝/obj]的[总长/prop][应小于等于/cmp][<UNK>/Rprop]
[长度/prop][小于等于/cmp][24m/SRprop]的[钢桁架/sobj]的[两端支承面/obj][最外侧/prop][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][拉线/obj]
[墙板/obj]的[表面平整度/prop][允许偏差/prop][是/cmp][+3mm/Rprop]
[钢梯/obj]的[安装孔距离/prop][允许偏差/prop][是/cmp][-5mm~+5mm/Rprop]
[插筋/obj]的[位置/prop]的[检验方法/Rprop][包括/cmp][观察/obj]
[钢筋锚固板/obj]的[连接质量/prop]的[检查数量/Rprop][是/cmp][全数检查/obj]
[预制部件/obj]的[纵向水平度安装/prop][允许偏差/prop][是/cmp][1‰/Rprop]
[墙板/obj]的[拼缝高差/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj]
[单节/SRprop]的[钢柱/sobj]的[柱底面/obj]到[牛腿支承面/obj][距离/prop]的[允许偏差/prop][是/cmp][-l1/2000~+l1/2000,-8mm~+8mm/Rprop]
[长度/prop][大于/cmp][24m/SRprop]的[钢桁架/sobj]的[两端支承面/obj][最外侧/prop][距离/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][钢尺/obj]
[不外露/SRprop]的[板/sobj]的[底面/obj]的[相邻构件平整度/prop][允许偏差/prop]的[检验方法/Rprop][是/cmp][尺量/obj][塞尺/Rprop]
"""
if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="将标注规则导入独立的研究图谱")
    parser.add_argument("--reset", action="store_true", help="先清空已配置的目标数据库")
    args = parser.parse_args()
    graph = connect_graph()
    if args.reset:
        graph.run("MATCH (n) DETACH DELETE n")
    elif graph.run("MATCH (n) RETURN n LIMIT 1").evaluate() is not None:
        parser.error("目标库已有数据。请选择空的研究数据库，以避免重复导入。")
    ensure_unique_constraint(graph)
    process_paragraph(paragraph, graph)
