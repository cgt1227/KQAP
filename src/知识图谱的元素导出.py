from legacy_query_helpers import connect_graph
# 导出关系
from py2neo import Graph, Node, Relationship, NodeMatcher, RelationshipMatcher
import warnings
import pandas as pd

warnings.simplefilter(action='ignore', category=FutureWarning)

test_graph = connect_graph()

def fetch_relationships(graph):
    query = """
    MATCH (n)-[r]->(m)
    RETURN n AS start_node, r AS relationship, m AS end_node
    """
    result = graph.run(query)
    data = []
    for record in result:
        start_node = record["start_node"]
        relationship = record["relationship"]
        end_node = record["end_node"]
        data.append({
            "start_node_id": start_node.identity,
            "start_node_labels": list(start_node.labels),
            "start_node_properties": dict(start_node),
            "relationship_type": relationship.__class__.__name__,
            "relationship_properties": dict(relationship),
            "end_node_id": end_node.identity,
            "end_node_labels": list(end_node.labels),
            "end_node_properties": dict(end_node)
        })
    return data

def fetch_node_properties(graph):
    query = """
    MATCH (n)
    RETURN n
    """
    result = graph.run(query)
    data = []
    for record in result:
        node = record["n"]
        data.append({
            "node_id": node.identity,
            "node_labels": list(node.labels),
            "node_properties": list(node.keys())
        })
    return data

# 获取关系数据
relationships = fetch_relationships(test_graph)

# 获取节点属性数据
node_properties = fetch_node_properties(test_graph)

# 将关系数据转换为DataFrame并保存为Excel文件
df_relationships = pd.DataFrame(relationships)
df_relationships.to_excel('neo4j_relationships.xlsx', index=False)
# 导出属性名
from py2neo import Graph
import pandas as pd

test_graph = connect_graph()

def fetch_unique_property_keys(graph):
    query = """
    MATCH (n)
    UNWIND keys(n) AS key
    RETURN DISTINCT key
    """
    result = graph.run(query)
    property_keys = [record["key"] for record in result]
    return property_keys

# 获取所有节点的不同属性名
property_keys = fetch_unique_property_keys(test_graph)

df_property_keys = pd.DataFrame(property_keys, columns=['Property Name'])

df_property_keys.to_excel('neo4j_unique_property_keys.xlsx', index=False)

print("数据已成功导出到neo4j_unique_property_keys.xlsx文件")
# 导出节点及其属性
from py2neo import Graph, Node, Relationship, NodeMatcher, RelationshipMatcher
import warnings
import pandas as pd

warnings.simplefilter(action='ignore', category=FutureWarning)

test_graph = connect_graph()

def fetch_all_nodes_with_properties(graph):
    query = """
    MATCH (n)
    RETURN n
    """
    result = graph.run(query)
    nodes = []
    for record in result:
        node = record["n"]
        node_data = dict(node)
        node_data['id'] = node.identity
        node_data['labels'] = list(node.labels)
        nodes.append(node_data)
    return nodes

# 获取所有节点及其属性数据
nodes = fetch_all_nodes_with_properties(test_graph)

df_nodes = pd.DataFrame(nodes)

df_nodes.to_excel('neo4j_node_properties_values.xlsx', index=False)

print("数据已成功导出到neo4j_node_properties_values.xlsx文件")



