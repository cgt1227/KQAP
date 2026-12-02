"""质量诊断与检验问询共用的图谱连接、术语匹配和模板选择。"""
import argparse
from dataclasses import dataclass, field
from functools import lru_cache
import os
import re

from 文本相似_聚类 import term_index


@lru_cache(maxsize=1)
def connect_graph():
    from py2neo import Graph
    password = os.environ.get("NEO4J_PASSWORD")
    if not password:
        raise RuntimeError("连接图谱需要配置 NEO4J_PASSWORD")
    return Graph(os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
                 auth=(os.environ.get("NEO4J_USER", "neo4j"), password),
                 name=os.environ.get("NEO4J_DATABASE", "neo4j"))


def read_question():
    parser = argparse.ArgumentParser(description="装配式建筑质量知识图谱问答")
    parser.add_argument("question", nargs="?", default=os.environ.get("INPUT"))
    parser.add_argument("--design", default=os.environ.get("plan_INPUT"))
    args = parser.parse_args()
    if not args.question:
        parser.error("请传入问题文本")
    return args


@dataclass
class Entity:
    name: str
    traits: list = field(default_factory=list)
    constraints: dict = field(default_factory=dict)


@dataclass
class Query:
    cypher: str
    params: dict
    measurement: str = ""


def entity(name, prefix):
    traits, constraints, pending = [], {}, []
    for item in prefix:
        if item.tag in ("ARprop", "SRprop"):
            if pending and pending[-1].tag == "cmp":
                key = "".join(s.text for s in pending[:-1])
                if not key:
                    raise ValueError("适用条件缺少约束属性")
                constraints[key] = pending[-1].text + item.text
            else:
                traits.extend(item.text.split("且"))
            pending.clear()
        elif item.tag == "obj" and pending and pending[-1].text in ("有", "设有", "带有"):
            traits.append("".join(s.text for s in pending) + item.text)
            pending.clear()
        else:
            pending.append(item)
    return Entity(name, traits, constraints)


def unpack(spans, conditioned=False):
    """按原文顺序提取构件，并把前置条件归到对应构件。"""
    positions = [i for i, item in enumerate(spans) if item.tag in ("obj", "sobj")]
    if not positions:
        raise ValueError("模板缺少构件")
    if conditioned:
        parents = [i for i in positions if spans[i].tag == "sobj"]
        qualifiers = [i for i, item in enumerate(spans) if item.tag in ("ARprop", "SRprop")]
        heads = [i for i in positions if qualifiers and i > qualifiers[-1]]
        if not (parents or heads):
            raise ValueError("未找到适用条件约束的构件")
        head = parents[-1] if parents else heads[0]
        positions = [i for i in positions if i >= head]

    previous = -1
    nodes = []
    for i in positions:
        nodes.append(entity(spans[i].text, spans[previous + 1:i]))
        previous = i
    return positions, nodes


def attribute(spans, positions):
    tail = spans[positions[-1] + 1:]
    props = [s.text for s in tail if s.tag == "prop"]
    if not props and len(positions) >= 2:
        # 双构件条款也可能把属性写在两个构件之间。
        props = [s.text for s in spans[positions[-2] + 1:positions[-1]] if s.tag == "prop"]
    return "".join(props)


def measured(spans):
    values = [s.text for s in spans if s.tag == "Rprop"]
    if not values:
        raise ValueError("诊断模板缺少实测值")
    return values[-1]


def match_term(kind, text, index=None):
    """在指定类别的词表中先查原词，再按笔画相似度匹配。"""
    if index is None:
        index = term_index()
    return index.match(kind, text)


class QueryBuilder:
    def __init__(self, index):
        self.index = index
        self.matches = []

    def log(self, match):
        if match not in self.matches:
            self.matches.append(match)
        return match.canonical

    def term(self, kind, value):
        return self.log(match_term(kind, value, self.index))

    def alternatives(self, kind, variants):
        variants = list(dict.fromkeys(v for v in variants if v))
        known = self.index.words[kind]
        exact = [self.term(kind, v) for v in variants if v in known]
        if exact:
            return exact
        if not variants:
            raise ValueError("模板缺少属性或关系名")
        return [self.term(kind, variants[0])]

    def keys(self, prop):
        if not prop:
            raise ValueError("查询缺少属性名")
        if prop.endswith(("允许偏差", "允许误差")):
            return self.alternatives("property", [prop])
        suffixes = ("是", "允许偏差", "允许误差")
        known = self.index.words["property"]
        variants = [prop + suffix for suffix in ("", *suffixes) if prop + suffix in known]
        if variants:
            return [self.term("property", key) for key in variants]
        closest = self.term("property", prop)
        return [closest] + [self.term("property", closest + suffix)
                            for suffix in suffixes if closest + suffix in known]

    def methods(self, prop):
        base = prop.removesuffix("检验方法")
        variants = [base + "检验方法是"]
        if not base.endswith(("允许偏差", "允许误差")):
            variants.extend([base + "允许偏差检验方法是", base + "允许误差检验方法是"])
        return self.alternatives("relation", variants)

    def component_term(self, node):
        name = self.term("node", node.name)
        qualifiers = [self.term("condition", v) for v in node.traits]
        qualifiers.extend(self.term("property", k) + v for k, v in node.constraints.items())
        return "".join(qualifiers) + name

    def path(self, nodes, prefix="n"):
        """沿“包含”关系定位构件，分别绑定每个节点的名称和条件。"""
        if not nodes:
            raise ValueError("模板缺少查询起点")
        parts, where, params = [], [], {}
        for i, node in enumerate(nodes):
            var = prefix + str(i)
            params[var] = self.term("node", node.name)
            parts.append("(" + var + " {name: $" + var + "})")
            if node.traits:
                params[var + "_traits"] = [self.term("condition", v) for v in node.traits]
                where.append(f"all(t IN ${var}_traits WHERE t IN split(coalesce({var}.性质, ''), '且'))")
            if node.constraints:
                params[var + "_conditions"] = {self.term("property", k): v for k, v in node.constraints.items()}
                where.append(f"all(k IN keys(${var}_conditions) WHERE {var}[k] = ${var}_conditions[k])")
        return "MATCH " + "-[:包含]->".join(parts), where, params, var


def where_clause(conditions):
    return "\nWHERE " + " AND ".join(conditions) if conditions else ""

#选出一个查询模板，把句子里的构件和属性填进去，生成一条可以交给 Neo4j 执行的查询语句
def prepare_template(mode, spans, templates, index=None):
    from data import question_spans
    from train_template_classifier import predict

    if isinstance(spans, str):
        spans = chouqu(spans)
    spans = question_spans(mode, spans)
    template_id, probability = predict(mode, spans)
    name, build_query = templates[template_id]
    builder = QueryBuilder(term_index() if index is None else index)
    query = build_query(builder, spans)
    return {
        "mode": mode, "spans": [s._asdict() for s in spans],
        "template_id": template_id, "template": name, "model_probability": round(probability, 4),
        "terms": [m.record() for m in builder.matches], "measurement": query.measurement,
        "cypher": query.cypher, "parameters": query.params,
    }


def shuru(sentence):
      
      
    file_path = "D:\\auto-rule-transform-main\\data\\xiaofang\\test\\sentences.txt"

    # Open the file in write mode, which will overwrite its contents
    with open(file_path, 'w', encoding='utf-8') as file:
        file.write(sentence)  
          


# 判断obj和sobj的相对位置
def extract_weizhi(sentence):
    elements = re.findall(r'\[(.*?)\/(.*?)\]', sentence)
    obj_positions = [i for i, elem in enumerate(elements) if elem[1] == 'obj']
    sobj_positions = [i for i, elem in enumerate(elements) if elem[1] == 'sobj']
    
    extracted_elements = []
    if sobj_positions:
        position_relation = obj_positions[0] > sobj_positions[-1]
    else:
        position_relation=True
        


    
    return position_relation
# 两个obj，提取中间元素
def extract_2obj_rel(sentence):
    elements = re.findall(r'\[(.*?)\/(.*?)\]', sentence)
    obj_positions = [i for i, elem in enumerate(elements) if elem[1] == 'obj']
    sobj_positions = [i for i, elem in enumerate(elements) if elem[1] == 'sobj']
    
    extracted_elements = []

    if len(obj_positions) > 1:
        # 检查两个obj是否连在一起
        if obj_positions[1] - obj_positions[0] == 1 and sobj_positions:
            # 处理连续的obj和sobj之后的元素
            pos = max(sobj_positions[0], obj_positions[1])
            
            for i in range(pos, len(elements)):
                if elements[i][1] in ['cmp', 'prop', 'Rprop']:
                    extracted_elements.append(elements[i][0])
        else:
            # 检查第二个obj后面带有标记的元素数量
            marked_elements_after_second_obj = [elem for i, elem in enumerate(elements[obj_positions[1]+1:], start=obj_positions[1]+1) if elem[1] in ['cmp', 'prop', 'Rprop', 'sobj']]
            if len(marked_elements_after_second_obj) <= 1:               
                # 如果第二个obj后面带有标记的元素小于等于1
                if extract_weizhi(sentence):
                    for i in range(obj_positions[0]+1, obj_positions[1]):
                        if elements[i][1] in ['cmp', 'prop', 'Rprop']:
                            extracted_elements.append(elements[i][0])
                else:
                    sobj_pos = sobj_positions[0]
                    for i in range(sobj_pos, obj_positions[1]):
                        if elements[i][1] in ['cmp', 'prop', 'Rprop']:
                            extracted_elements.append(elements[i][0])                                       
                    
            else:
                # 处理只有一个obj或第二个obj后面带有多个标记元素的情况
                for i in range(obj_positions[1]+1, len(elements)):
                    if elements[i][1] in ['cmp', 'prop', 'Rprop']:
                        extracted_elements.append(elements[i][0])
    else:
        # 单个obj情况，提取obj之后所有符合条件的元素
        for i in range(obj_positions[0]+1, len(elements)):
            if elements[i][1] in ['cmp', 'prop', 'Rprop']:
                extracted_elements.append(elements[i][0])
    
    return ''.join(extracted_elements)
# 抽取SRprop
def extract_SRprop(sentence):
    elements = re.findall(r'\[(.*?)\/(.*?)\]', sentence)
    SRprop_positions = [i for i, elem in enumerate(elements) if elem[1] == 'SRprop']
    obj_positions = [i for i, elem in enumerate(elements) if elem[1] == 'obj']
    my_SRprop={}
    if extract_weizhi(sentence)==False:
        for i in SRprop_positions:
            if elements[i-1][1]!='cmp':
                if '性质' in my_SRprop:
                    my_SRprop['性质'] += '且' + elements[i][0]
                else:
                    my_SRprop["性质"] =elements[i][0]
            else:
                ss=[]
                for t in range(obj_positions[0],i-1):
                    ss.append(elements[t][0])
                shuxing=''.join(ss)
                aa=[]
                for t in range(i-1,i+1):
                    aa.append(elements[t][0])
                shuxingzhi="".join(aa)
                my_SRprop[shuxing]=shuxingzhi
    else:
        previous_i = None
        for i in SRprop_positions:
            if elements[i-1][1]!='cmp':
                if '性质' in my_SRprop:
                    my_SRprop['性质'] += '且' + elements[i][0]
                else:
                    my_SRprop["性质"] =elements[i][0]
            else:
                if elements[i-2][1]=='prop':
                    aa=[]
                    for mm in range(i):
                        tt=i-mm
                        if elements[tt-2][1]=='prop':
                            aa.append(elements[tt-2][0])
                        else:
                            break
                    aa.reverse()
                    shuxing="".join(aa)
                    bb=[]
                    for mm in range(i-1,i+1):
                        bb.append(elements[mm][0])
                    shuxingzhi="".join(bb)
                    my_SRprop[shuxing] =shuxingzhi
                else:
                    aa=[]
                    for mm in range(previous_i):
                        tt=previous_i-mm
                        if elements[tt-2][1]=='prop':
                            aa.append(elements[tt-2][0])
                        else:
                            break
                    aa.reverse()
                    shuxing="".join(aa) 
                    bb=[]
                    for mm in range(i-1,i+1):
                        bb.append(elements[mm][0])
                    shuxingzhi="".join(bb)  
                    my_SRprop[shuxing] += shuxingzhi    
            previous_i = i
    return my_SRprop   

# 抽取ARprop
def extract_ARprop(sentence):
    elements = re.findall(r'\[(.*?)\/(.*?)\]', sentence)
    ARprop_positions = [i for i, elem in enumerate(elements) if elem[1] == 'ARprop']
    obj_positions = [i for i, elem in enumerate(elements) if elem[1] == 'obj']
    my_ARprop={}

    previous_i = None
    for i in ARprop_positions:
        if elements[i-1][1]!='cmp':
            if '性质' in my_ARprop: 
                my_ARprop['性质'] += '且' + elements[i][0]
            else:
                my_ARprop["性质"] =elements[i][0]
        else:
            if elements[i-2][1]=='prop':
                aa=[]
                for mm in range(i):
                    tt=i-mm
                    if elements[tt-2][1]=='prop':
                        aa.append(elements[tt-2][0])
                    else:
                        break
                aa.reverse()
                shuxing="".join(aa)
                bb=[]
                for mm in range(i-1,i+1):
                    bb.append(elements[mm][0])
                shuxingzhi="".join(bb)
                my_ARprop[shuxing] =shuxingzhi
            else:
                aa=[]
                for mm in range(previous_i):
                    tt=previous_i-mm
                    if elements[tt-2][1]=='prop':
                        aa.append(elements[tt-2][0])
                    else:
                        break
                aa.reverse()
                shuxing="".join(aa) 
                bb=[]
                for mm in range(i-1,i+1):
                    bb.append(elements[mm][0])
                shuxingzhi="".join(bb)  
                my_ARprop[shuxing] += shuxingzhi    
        previous_i = i
    return my_ARprop    
   

def chouqu(text):
    elements = re.findall(r'\[(.*?)\]', text)

    # 最后一段是语义标签，前面的斜杠属于原文。
    extracted_elements = []
    for elem in elements:
        parts = elem.split('/')
        if len(parts) == 3:
            combined_parts = f"{parts[0]}/{parts[1]}"
            extracted_elements.append((combined_parts, parts[2]))
        elif len(parts) == 2:
            extracted_elements.append((parts[0], parts[1]))
        else:
            combined_parts = '/'.join(parts[:-1])
            extracted_elements.append((combined_parts, parts[-1]))
    return(extracted_elements)

   


def extract_shuxing(sentence):
    elements = chouqu(sentence)
    sobj_positions = [i for i, elem in enumerate(elements) if elem[1] == 'sobj']
    obj_positions = [i for i, elem in enumerate(elements) if elem[1] == 'obj']
    cmp_positions = [i for i, elem in enumerate(elements) if elem[1] == 'cmp']

        
    if sobj_positions:
        extracted_elements = []
        pos = max(sobj_positions[-1], obj_positions[-1])
        for m in cmp_positions:
            if m > pos:
                cmp_pos=m
                break                  
        for i in range(pos+1, cmp_pos):           
            extracted_elements.append(elements[i][0]) 
    else:
        extracted_elements = []
        for m in cmp_positions:
            if m> obj_positions[-1]:
                cmp_pos=m
                break           
        for i in range(obj_positions[-1]+1, cmp_pos):
            
            extracted_elements.append(elements[i][0])  
    return ''.join(extracted_elements)    

      
def panduan(shiti,sheji,zhenshi):
    if sheji:
        number_match = re.search(r"(-?\d+(\.\d+)?)",sheji)
        sheji = float(number_match.group()) if number_match else None       

    number_match = re.search(r"(-?\d+(\.\d+)?)",zhenshi)
    zhenshi = float(number_match.group()) if number_match else None    
    elements =chouqu(shiti)
    
    cmp_positions = [i for i, elem in enumerate(elements) if elem[1] == 'cmp']
    Rprop_positions = [i for i, elem in enumerate(elements) if elem[1] == 'Rprop'or elem[1] == 'obj'] 
        
        
    if  len(cmp_positions)==1:
        cmp_element = elements[cmp_positions[0]][0]
        if "~" in elements[Rprop_positions[0]][0]:
            match = re.match(r"(-?\d+(\.\d+)?)(?:mm)?~(\+?\d+(\.\d+)?)(?:mm)?", elements[Rprop_positions[0]][0])
            if match:
                x = float(match.group(1))
                y = float(match.group(3)) 
                
                panduan = (x <= zhenshi - sheji <= y)
                
            else:
                panduan = False
        else:
            if cmp_element in ["不大于", "不宜大于", "不应大于", "小于等于", "应小于等于"]:
                cmp = "<="
            if cmp_element in ["不宜小于", "不小于", "不应低于", "不应小于","不应少于","大于等于","应不小于"]:
                cmp = ">="       
            if cmp_element in ["大于"]:
                cmp = ">"   
            if cmp_element in ["小于","应低于","应小于"]:
                cmp = "<"  
            if cmp_element in ["宜为","应以","是"]:
                cmp = "=="              
            cmp_element = elements[cmp_positions[0]][0]
            rprop_element = elements[Rprop_positions[0]][0]
            number_match = re.search(r"(-?\d+(\.\d+)?)", elements[Rprop_positions[0]][0])
            number = float(number_match.group()) if number_match else None           
            if "%" not in rprop_element and "‰" not in rprop_element:
                if sheji==None:
                    if cmp == "<=":
                        panduan = zhenshi <= number
                    elif cmp == ">=":
                        panduan = zhenshi >= number
                    elif cmp == ">":
                        panduan = zhenshi > number
                    elif cmp == "<":
                        panduan = zhenshi < number
                    elif cmp == "==":
                        panduan = zhenshi == number   
                else:
                    if re.search(r"l|h|L", rprop_element):
                        # 使用正则表达式来替换 l, l1, h, h1 等
                        formula = re.sub(r"(l\d*|h\d*|L\d*)", str(sheji), rprop_element).replace("mm", "")

                        # 计算表达式
                        
                        evaluated_number = eval(formula)   
                        if cmp == "<=":
                            panduan = zhenshi-sheji <= evaluated_number
                        elif cmp == ">=":
                            panduan = zhenshi-sheji >= evaluated_number
                        elif cmp == ">":
                            panduan = zhenshi-sheji > evaluated_number
                        elif cmp == "<":
                            panduan = zhenshi-sheji < evaluated_number
                        elif cmp == "==":
                            if evaluated_number>=0:
                                panduan=0<=zhenshi-sheji<=evaluated_number
                            else:
                                panduan=evaluated_number<=zhenshi-sheji<=0
                                
                    else:
                        if cmp == "<=":
                            panduan = zhenshi-sheji <= number
                        elif cmp == ">=":
                            panduan = zhenshi-sheji >= number
                        elif cmp == ">":
                            panduan = zhenshi-sheji > number
                        elif cmp == "<":
                            panduan = zhenshi-sheji < number
                        elif cmp == "==":
                            if  number>=0:
                                panduan=0<=zhenshi-sheji<=number
                            else:
                                panduan=number<=zhenshi-sheji<=0
                            
            else:
                if "%"  in rprop_element:
                    evaluated_number=number*0.01
                else:
                    evaluated_number=number*0.001
                if sheji==None:
                    if cmp == "<=":
                        panduan = zhenshi <= evaluated_number
                    elif cmp == ">=":
                        panduan = zhenshi >= evaluated_number
                    elif cmp == ">":
                        panduan = zhenshi > evaluated_number
                    elif cmp == "<":
                        panduan = zhenshi < evaluated_number
                    elif cmp == "==":
                        panduan = zhenshi == evaluated_number
                else:
                    if cmp == "<=":
                        panduan = zhenshi-sheji <= evaluated_number
                    elif cmp == ">=":
                        panduan = zhenshi-sheji >= evaluated_number
                    elif cmp == ">":
                        panduan = zhenshi-sheji > evaluated_number
                    elif cmp == "<":
                        panduan = zhenshi-sheji < evaluated_number
                    elif cmp == "==":
                        if evaluated_number>=0:
                            panduan=0<=zhenshi-sheji<=evaluated_number
                        else:
                            panduan=evaluated_number<=zhenshi-sheji<=0
                          
    else:
        results = []
        for  i in range(len(cmp_positions)):
            cmp_element = elements[cmp_positions[i]][0]

            
            if cmp_element in ["不大于", "不宜大于", "不应大于", "小于等于", "应小于等于"]:
                cmp = "<="
            if cmp_element in ["不宜小于", "不小于", "不应低于", "不应小于","不应少于","大于等于","应不小于"]:
                cmp = ">="       
            if cmp_element in ["大于"]:
                cmp = ">"   
            if cmp_element in ["小于","应低于","应小于"]:
                cmp = "<"  
            if cmp_element in ["宜为","应以","是"]:
                cmp = "=="              
            cmp_element = elements[cmp_positions[i]][0]
            rprop_element = elements[Rprop_positions[i]][0]
            number_match = re.search(r"(-?\d+(\.\d+)?)", elements[Rprop_positions[i]][0])
            number = float(number_match.group()) if number_match else None           
            if "%" not in rprop_element and "‰" not in rprop_element:
                if sheji==None:
                    if cmp == "<=":
                        panduan_temp = zhenshi <= number
                    elif cmp == ">=":
                        panduan_temp = zhenshi >= number
                    elif cmp == ">":
                        panduan_temp = zhenshi > number
                    elif cmp == "<":
                        panduan_temp = zhenshi < number
                    elif cmp == "==":
                        panduan_temp = zhenshi == number   
                else:
                    if re.search(r"l|h|L", rprop_element):
                        # 使用正则表达式来替换 l, l1, h, h1 等
                        formula = re.sub(r"(l\d*|h\d*|L\d*)", str(sheji), rprop_element).replace("mm", "")

                        # 计算表达式
                        
                        evaluated_number = eval(formula)   
                        if cmp == "<=":
                            panduan_temp = zhenshi-sheji <= evaluated_number
                        elif cmp == ">=":
                            panduan_temp = zhenshi-sheji >= evaluated_number
                        elif cmp == ">":
                            panduan_temp = zhenshi-sheji > evaluated_number
                        elif cmp == "<":
                            panduan_temp = zhenshi-sheji < evaluated_number
                        elif cmp == "==":
                            if evaluated_number>=0:
                                panduan_temp=0<=zhenshi-sheji<=evaluated_number
                            else:
                                panduan_temp=evaluated_number<=zhenshi-sheji<=0
                               
                    else:
                        if cmp == "<=":
                            panduan_temp = zhenshi-sheji <= number
                        elif cmp == ">=":
                            panduan_temp = zhenshi-sheji >= number
                        elif cmp == ">":
                            panduan_temp = zhenshi-sheji > number
                        elif cmp == "<":
                            panduan_temp = zhenshi-sheji < number
                        elif cmp == "==":
                            if  number>=0:
                                panduan_temp=0<=zhenshi-sheji<=number
                            else:
                                panduan_temp=number<=zhenshi-sheji<=0
                            
            else:
                if "%"  in rprop_element:
                    evaluated_number=number*0.01
                else:
                    evaluated_number=number*0.001
                if sheji==None:
                    if cmp == "<=":
                        panduan_temp = zhenshi <= evaluated_number
                    elif cmp == ">=":
                        panduan_temp = zhenshi >= evaluated_number
                    elif cmp == ">":
                        panduan_temp = zhenshi > evaluated_number
                    elif cmp == "<":
                        panduan_temp = zhenshi < evaluated_number
                    elif cmp == "==":
                        panduan_temp = zhenshi == evaluated_number
                else:
                    if cmp == "<=":
                        panduan_temp = zhenshi-sheji <= evaluated_number
                    elif cmp == ">=":
                        panduan_temp = zhenshi-sheji >= evaluated_number
                    elif cmp == ">":
                        panduan_temp = zhenshi-sheji > evaluated_number
                    elif cmp == "<":
                        panduan_temp = zhenshi-sheji < evaluated_number
                    elif cmp == "==":
                        if evaluated_number>=0:
                            panduan_temp=0<=zhenshi-sheji<=evaluated_number
                        else:
                            panduan_temp=evaluated_number<=zhenshi-sheji<=0
                          
            
            results.append(panduan_temp)
        panduan = all(results)
                                              
    return panduan
