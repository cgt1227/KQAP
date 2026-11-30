from legacy_query_helpers import connect_graph
from py2neo import Graph, Node, Relationship, NodeMatcher
from py2neo.matching import RelationshipMatcher
from py2neo import Node, Relationship, Graph, NodeMatcher, RelationshipMatcher
test_graph = connect_graph()
import warnings

warnings.simplefilter(action='ignore', category=FutureWarning)

from flask import Flask, request, render_template_string
from py2neo import Graph, Node, Relationship
from legacy_query_helpers import *
import re
from train import *
import os
import pickle

# 从文件加载 FuzzyChineseMatch 实例
with open('fcm_prop.pkl', 'rb') as f:
    fcm_prop= pickle.load(f)
# 从文件加载 FuzzyChineseMatch 实例
with open('fcm_obj.pkl', 'rb') as f:
    fcm_obj = pickle.load(f)
# 从文件加载 FuzzyChineseMatch 实例
with open('fcm_rel.pkl', 'rb') as f:
    fcm_rel = pickle.load(f)
# 从文件加载 FuzzyChineseMatch 实例
with open('fcm_Arprop.pkl', 'rb') as f:
    fcm_Arprop = pickle.load(f)
    
input1 = os.getenv('INPUT')
input1="长 短 小 于 1 2 m 的 柱 子 的 长 度 允 许 偏 差 是 - 5 m m ~ + 5 m m"
clear_prediction_logs(is_test=True)
shuru(input1)
inference_script_path = 'inference.py'
with open(inference_script_path, 'r',encoding='utf-8') as file:
    exec(file.read())

with open('D:\\auto-rule-transform-main\\src\\logs\\predictions\\predictions-test1.log', 'r',encoding='utf-8') as file:
    text = file.read()     

#%%检查质量是否合格

import re
sobj = []
obj = []
Rprop=[]
#对extract_ARprop(text) 进行模糊处理
def process_dictionary(data_dict):
    new_dict = {}
    for key, value in data_dict.items():
        if key == "性质":
            transformed_value = fcm_Arprop.transform(pd.Series([value]), n=1)[0, 0]
            new_dict[key] = transformed_value
        else:
            transformed_key = fcm_prop.transform(pd.Series([key]), n=1)[0, 0]
            new_dict[transformed_key] = value
    return new_dict


   
elements = chouqu(text)
for e in elements:
    value, type = e
    if type == 'sobj':
        sobj.append(value)
    elif type == 'obj':
        obj.append(value)
    elif type == 'Rprop':
        Rprop.append(value)


from train import *
from inference import *  

     
    


if len(obj) == 1:
    if extract_weizhi(text):
        if len(sobj)==0:
            start_node_properties = process_dictionary(extract_ARprop(text))

            print( start_node_properties) 
            property_name =extract_shuxing(text)
            node_name = obj[0]
            node_name = fcm_obj.transform(pd.Series([node_name]), n=1)[0, 0]      
            node_name_label = f"`{node_name}`"

            # 构建匹配初始节点的Cypher查询，包括起始节点的名字和属性

            match_clause = f"MATCH (startNode:{node_name_label} {{name: $node_name"
            if start_node_properties:
                start_property_conditions = ", " + ", ".join([f"{key}: ${key}" for key in start_node_properties.keys()])
                match_clause += start_property_conditions
            match_clause += "})"
            
            query = f"{match_clause} RETURN startNode.{property_name}"

            # 添加返回特定属性值的部分
            property_name_with_deviation = property_name + "允许偏差"
            

            parameters = {"node_name": node_name}
            parameters.update(start_node_properties)
            # 尝试构建查询来检索新形成的属性名的值
            deviation_query = f"{match_clause} RETURN startNode.{property_name_with_deviation} AS deviationValue"

            deviation_result = test_graph.run(deviation_query, parameters=parameters)
            
            found_deviation = False           
            for record in deviation_result:
                             
                
                if record["deviationValue"] is not None:
                    result=record                  
                    found_deviation = True                    
                    break
                

            if found_deviation:
                # 如果存在“允许偏差”属性，提示用户输入计划值
                
                plan_value = os.getenv('plan_INPUT')
                if plan_value==None:
                    print("抱歉，请输入结构设计值")
                else:                
                    result = str(record)
                    result = result.strip("'")
                    clear_prediction_logs(is_test=True)
                    shuru(result)
                    inference_script_path = 'inference.py'
                    with open(inference_script_path, 'r',encoding='utf-8') as file:
                        exec(file.read())

                    with open('D:\\auto-rule-transform-main\\src\\logs\\predictions\\predictions-test1.log', 'r',encoding='utf-8') as file:
                        shiti = file.read()
                    QA=panduan(shiti,plan_value,Rprop[-1])   
                    if QA:
                        print('恭喜您，质量合格')
                    else:
                        print("抱歉，质量检验不合格")
                        print(property_name_with_deviation+result)
                                                                          
            else:
                # 如果不存在“允许偏差”属性，回退到原始属性名进行查询
                original_property_result = test_graph.run(query, parameters=parameters)
                
                for record in original_property_result:
                    # 注意这里的假设是property_name是原始属性名，不包含“允许偏差”
                    result = str(record)
                    result = result.strip("'")
                    clear_prediction_logs(is_test=True)
                    shuru(result)
                    inference_script_path = 'inference.py'
                    with open(inference_script_path, 'r',encoding='utf-8') as file:
                        exec(file.read())

                    with open('D:\\auto-rule-transform-main\\src\\logs\\predictions\\predictions-test1.log', 'r',encoding='utf-8') as file:
                        shiti = file.read()
                    QA=panduan(shiti,None,Rprop[-1])   
                    if QA:
                        print('恭喜您，质量合格')
                    else:
                        print("抱歉，质量检验不合格")
                        print(property_name+result)                    
        if len(sobj)==1:   
            start_node_properties = extract_ARprop(text)
            parent_node_properties = extract_SRprop(text)
            property_name =extract_shuxing(text)
            node_name = obj[0] 
            parent_node_name = sobj[0]
            node_name_label = f"`{node_name}`"
            parent_node_label = f"`{parent_node_name}`"
            parent_rel = "包含"

            # 构建针对父节点的匹配子句，手动添加父节点的name属性和其他属性

            match_clause = f"MATCH (parentNode:{parent_node_label} {{name: $parent_node_name"
            if parent_node_properties:
                parent_property_conditions = ", " + ", ".join([f"{key}: ${'parent_' + key}" for key in parent_node_properties.keys()])
                match_clause += parent_property_conditions
            match_clause += f"}})-[:{parent_rel}]->"

            # 构建针对起始节点的匹配子句，包括起始节点的名字和属性

            match_clause += f"(startNode:{node_name_label} {{name: $node_name"
            if start_node_properties:
                start_property_conditions = ", " + ", ".join([f"{key}: ${key}" for key in start_node_properties.keys()])
                match_clause += start_property_conditions
            match_clause += "})"
            query = f"{match_clause} RETURN startNode.{property_name}"

            # 添加返回特定属性值的部分
            property_name_with_deviation = property_name + "允许偏差"

            parameters = {"node_name": node_name,"parent_node_name":sobj[0]}
            parameters.update(start_node_properties)
            parameters.update({f"parent_{key}": value for key, value in parent_node_properties.items()})            
            # 尝试构建查询来检索新形成的属性名的值
            deviation_query = f"{match_clause} RETURN startNode.{property_name_with_deviation} AS deviationValue"

            deviation_result = test_graph.run(deviation_query, parameters=parameters)
            
            found_deviation = False           
            for record in deviation_result:
                             
                
                if record["deviationValue"] is not None:
                    result=record                  
                    found_deviation = True                    
                    break
                

            if found_deviation:
                # 如果存在“允许偏差”属性，提示用户输入计划值
                plan_value = os.getenv('plan_INPUT')
                if plan_value==None:
                    print("抱歉，请输入结构设计值")
                else:
                    result = str(record)
                    result = result.strip("'")
                    
                    clear_prediction_logs(is_test=True)
                    shuru(result)
                    inference_script_path = 'inference.py'
                    with open(inference_script_path, 'r',encoding='utf-8') as file:
                        exec(file.read())

                    with open('D:\\auto-rule-transform-main\\src\\logs\\predictions\\predictions-test1.log', 'r',encoding='utf-8') as file:
                        shiti = file.read()
                    QA=panduan(shiti,plan_value,Rprop[-1])   
                    if QA:
                        print('恭喜您，质量合格')
                    else:
                        print("抱歉，质量检验不合格")
                        print(property_name_with_deviation+result)
                                                                          
            else:
                # 如果不存在“允许偏差”属性，回退到原始属性名进行查询
                original_property_result = test_graph.run(query, parameters=parameters)
                
                for record in original_property_result:
                    # 注意这里的假设是property_name是原始属性名，不包含“允许偏差”
                    result = str(record)
                    result = result.strip("'")
                    clear_prediction_logs(is_test=True)
                    shuru(result)
                    inference_script_path = 'inference.py'
                    with open(inference_script_path, 'r',encoding='utf-8') as file:
                        exec(file.read())

                    with open('D:\\auto-rule-transform-main\\src\\logs\\predictions\\predictions-test1.log', 'r',encoding='utf-8') as file:
                        shiti = file.read()
                    QA=panduan(shiti,None,Rprop[-1])   
                    if QA:
                        print('恭喜您，质量合格')
                    else:
                        print("抱歉，质量检验不合格")
                        print(property_name+result)   
        if  len(sobj) == 2: 
            parent_node_name = sobj[0]
            intermediate_node_name =sobj[1] 
            property_name =extract_shuxing(text)
            node_name = obj[0] 
            parent_node_name = sobj[0]
            node_name_label = f"`{node_name}`"
            parent_node_label = f"`{parent_node_name}`"
            intermediate_node_label =f"`{intermediate_node_name}`"                     
            start_node_properties = extract_ARprop(text)
            parent_node_properties = extract_SRprop(text)
            parent_rel = "包含"  # 父节点到中间节点的关系
            intermediate_rel = "包含"  # 中间节点到起始节点的关系
            sobj_positions = [i for i, elem in enumerate(elements) if elem[1] == 'sobj']
            SRprop_positions = [i for i, elem in enumerate(elements) if elem[1] == 'SRprop']
            if SRprop_positions[0]<sobj_positions[0]:
                # 构建针对父节点的匹配子句，手动添加父节点的name属性和其他属性
                match_clause = f"MATCH (parentNode:{parent_node_label} {{name: $parent_node_name"
                if parent_node_properties:
                    parent_property_conditions = ", " + ", ".join([f"{key}: ${'parent_' + key}" for key in parent_node_properties.keys()])
                    match_clause += parent_property_conditions
                match_clause += f"}})-[:{parent_rel}]->"

                # 插入匹配中间节点的子句

                match_clause += f"(intermediateNode:{intermediate_node_label} {{name: $intermediate_node_name}})-[:{intermediate_rel}]->"


            else:
                intermediate_node_properties=parent_node_properties
                match_clause = f"MATCH (parentNode:{parent_node_label} {{name: $parent_node_name}})-[:{parent_rel}]->"

                # 插入匹配中间节点的子句，包括中间节点的名字
                match_clause += f"(intermediateNode:{intermediate_node_label} {{name: $intermediate_node_name"

                # 如果中间节点有额外的属性，将这些属性添加到匹配子句中
                if intermediate_node_properties:
                    intermediate_property_conditions = ", " + ", ".join([f"{key}: ${'intermediate_' + key}" for key in intermediate_node_properties.keys()])
                    match_clause += intermediate_property_conditions

                match_clause += f"}})-[:{intermediate_rel}]->"


                # 构建针对起始节点的匹配子句，包括起始节点的名字和属性
            match_clause += f"(startNode:{node_name_label} {{name: $node_name"
                                
            if start_node_properties:
                start_property_conditions = ", " + ", ".join([f"{key}: ${key}" for key in start_node_properties.keys()])
                match_clause += start_property_conditions
            match_clause += "})"
            query = f"{match_clause} RETURN startNode.{property_name}"

            # 添加返回特定属性值的部分
            property_name_with_deviation = property_name + "允许偏差"

            parameters = {"node_name": node_name,"parent_node_name":sobj[0], "intermediate_node_name": intermediate_node_name}
            parameters.update(start_node_properties)
            parameters.update({f"parent_{key}": value for key, value in parent_node_properties.items()})            
            # 尝试构建查询来检索新形成的属性名的值
            deviation_query = f"{match_clause} RETURN startNode.{property_name_with_deviation} AS deviationValue"

            deviation_result = test_graph.run(deviation_query, parameters=parameters)
            
            found_deviation = False           
            for record in deviation_result:
                             
                
                if record["deviationValue"] is not None:
                    result=record                  
                    found_deviation = True                    
                    break
                

            if found_deviation:
                # 如果存在“允许偏差”属性，提示用户输入计划值
                plan_value = os.getenv('plan_INPUT')
                if plan_value==None:
                    print("抱歉，请输入结构设计值")
                else:               
                    result = str(record)
                    result = result.strip("'")
                    clear_prediction_logs(is_test=True)
                    shuru(result)
                    inference_script_path = 'inference.py'
                    with open(inference_script_path, 'r',encoding='utf-8') as file:
                        exec(file.read())

                    with open('D:\\auto-rule-transform-main\\src\\logs\\predictions\\predictions-test1.log', 'r',encoding='utf-8') as file:
                        shiti = file.read()
                    QA=panduan(shiti,plan_value,Rprop[-1])   
                    if QA:
                        print('恭喜您，质量合格')
                    else:
                        print("抱歉，质量检验不合格")
                        print(property_name_with_deviation+result)
                                                                          
            else:
                # 如果不存在“允许偏差”属性，回退到原始属性名进行查询
                original_property_result = test_graph.run(query, parameters=parameters)
                
                for record in original_property_result:
                    # 注意这里的假设是property_name是原始属性名，不包含“允许偏差”
                    result = str(record)
                    result = result.strip("'")
                    clear_prediction_logs(is_test=True)
                    shuru(result)
                    inference_script_path = 'inference.py'
                    with open(inference_script_path, 'r',encoding='utf-8') as file:
                        exec(file.read())

                    with open('D:\\auto-rule-transform-main\\src\\logs\\predictions\\predictions-test1.log', 'r',encoding='utf-8') as file:
                        shiti = file.read()
                    QA=panduan(shiti,None,Rprop[-1])   
                    if QA:
                        print('恭喜您，质量合格')
                    else:
                        print("抱歉，质量检验不合格")
                        print(property_name+result) 
    else:
        start_node_properties = extract_SRprop(text)  
        property_name =extract_shuxing(text)
        node_name = sobj[0]
        node_name_label = f"`{node_name}`"
        

        # 构建匹配初始节点的Cypher查询，包括起始节点的名字和属性
        match_clause = f"MATCH (startNode:{node_name_label} {{name: $node_name"
        if start_node_properties:
            start_property_conditions = ", " + ", ".join([f"{key}: ${key}" for key in start_node_properties.keys()])
            match_clause += start_property_conditions
        match_clause += "})"
        
        query = f"{match_clause} RETURN startNode.{property_name}"

        # 添加返回特定属性值的部分
        property_name_with_deviation = property_name + "允许偏差"

        parameters = {"node_name": node_name}
        parameters.update(start_node_properties)
        # 尝试构建查询来检索新形成的属性名的值
        deviation_query = f"{match_clause} RETURN startNode.{property_name_with_deviation} AS deviationValue"

        deviation_result = test_graph.run(deviation_query, parameters=parameters)
        
        found_deviation = False           
        for record in deviation_result:
                            
            
            if record["deviationValue"] is not None:
                result=record                  
                found_deviation = True                    
                break
            

        if found_deviation:
            # 如果存在“允许偏差”属性，提示用户输入计划值
            plan_value = os.getenv('plan_INPUT')
            if plan_value==None:
                print("抱歉，请输入结构设计值")
            else:            
                result = str(record)
                result = result.strip("'")
                clear_prediction_logs(is_test=True)
                shuru(result)
                inference_script_path = 'inference.py'
                with open(inference_script_path, 'r',encoding='utf-8') as file:
                    exec(file.read())

                with open('D:\\auto-rule-transform-main\\src\\logs\\predictions\\predictions-test1.log', 'r',encoding='utf-8') as file:
                    shiti = file.read()
                QA=panduan(shiti,plan_value,Rprop[-1])   
                if QA:
                    print('恭喜您，质量合格')
                else:
                    print("抱歉，质量检验不合格")
                    print(property_name_with_deviation+result)
                                                                        
        else:
            # 如果不存在“允许偏差”属性，回退到原始属性名进行查询
            original_property_result = test_graph.run(query, parameters=parameters)
            
            for record in original_property_result:
                # 注意这里的假设是property_name是原始属性名，不包含“允许偏差”
                result = str(record)
                result = result.strip("'")
                clear_prediction_logs(is_test=True)
                shuru(result)
                inference_script_path = 'inference.py'
                with open(inference_script_path, 'r',encoding='utf-8') as file:
                    exec(file.read())

                with open('D:\\auto-rule-transform-main\\src\\logs\\predictions\\predictions-test1.log', 'r',encoding='utf-8') as file:
                    shiti = file.read()
                QA=panduan(shiti,None,Rprop[-1])   
                if QA:
                    print('恭喜您，质量合格')
                else:
                    print("抱歉，质量检验不合格")
                    print(property_name+result)  

if len(obj) == 2:
    if extract_weizhi(text):
        if len(sobj)==0:
            node_name1 = obj[0]
            node_name2 = obj[1]
            node_name1_label = f"`{node_name1}`"
            node_name2_label = f"`{node_name2}`"

            # 构建匹配这两个初始节点及其之间关系的Cypher查询
            match_clause = f"MATCH (startNode:{node_name1_label} {{name: $node_name1}})-[r]-(endNode:{node_name2_label} {{name: $node_name2}})"
            query = f"{match_clause} RETURN type(r)"
            parameters = {"node_name1": obj[0],"node_name2": obj[1]}
            
            result_found = test_graph.run(query, parameters=parameters)
            for record in result_found:                                                              
                result=record   
                print(result)                               
                break    
            result=str(result)
            result = result.strip("'")
            if "允许偏差"in result:               
                # 如果存在“允许偏差”属性，提示用户输入计划值
                plan_value = os.getenv('plan_INPUT')
                if plan_value==None:
                    print("抱歉，请输入结构设计值")
                else:               
                    clear_prediction_logs(is_test=True)
                    shuru(result)
                    inference_script_path = 'inference.py'
                    with open(inference_script_path, 'r',encoding='utf-8') as file:
                        exec(file.read())

                    with open('D:\\auto-rule-transform-main\\src\\logs\\predictions\\predictions-test1.log', 'r',encoding='utf-8') as file:
                        shiti = file.read()
                    QA=panduan(shiti,plan_value,Rprop[-1])   
                    if QA:
                        print('恭喜您，质量合格')
                    else:
                        print("抱歉，质量检验不合格")
                        print(node_name1+"和"+node_name2+"之间"+result)
        if len(sobj)==1:
            node_name1 = obj[0]
            node_name2 = obj[1]
            end_node_properties = extract_ARprop(text)  # 假设这里提取到的结束节点属性
            parent_node_properties = extract_SRprop(text)  # 假设这里提取到的父节点属性
            parent_node_name = sobj[0]
            parent_node_label = f"`{parent_node_name}`"
            node_name1_label = f"`{node_name1}`"
            node_name2_label = f"`{node_name2}`"

            # 定义父节点的关系类型
            parent_rel = "包含"

            # 构建针对父节点的匹配子句，包含父节点的name属性和其他可能的属性
            match_clause = f"MATCH (parentNode:{parent_node_label} {{name: $parent_node_name"
            if parent_node_properties:
                parent_property_conditions = ", " + ", ".join([f"{key}: ${'parent_' + key}" for key in parent_node_properties.keys()])
                match_clause += parent_property_conditions
            match_clause += f"}})-[:{parent_rel}]->"

            # 构建针对起始节点的匹配子句，包括起始节点的名字和属性
            match_clause += f"(startNode:{node_name1_label} {{name: $node_name1}})-[r]->(endNode:{node_name2_label} {{name: $node_name2}})"

            # 为结束节点添加可能的属性
            if end_node_properties:
                end_property_conditions = ", ".join([f"{key}: ${'end_' + key}" for key in end_node_properties.keys()])
                match_clause = match_clause.replace(f"{{name: $node_name2}}", f"{{name: $node_name2, {end_property_conditions}}}")
            query = f"{match_clause} RETURN type(r)"
            parameters = {"node_name1": obj[0],"node_name2": obj[1],"parent_node_name":sobj[0]}
            parameters.update(end_node_properties)
            parameters.update({f"parent_{key}": value for key, value in parent_node_properties.items()})      
     
            result_found = test_graph.run(query, parameters=parameters)
            for record in result_found:                                                              
                result=record   
                print(result)                               
                break    
            result=str(result)
            result = result.strip("'")
            

            if "允许偏差"in result:               
                # 如果存在“允许偏差”属性，提示用户输入计划值
                plan_value = os.getenv('plan_INPUT')
                if plan_value==None:
                    print("抱歉，请输入结构设计值")
                else:                
                    clear_prediction_logs(is_test=True)
                    shuru(result)
                    inference_script_path = 'inference.py'
                    with open(inference_script_path, 'r',encoding='utf-8') as file:
                        exec(file.read())

                    with open('D:\\auto-rule-transform-main\\src\\logs\\predictions\\predictions-test1.log', 'r',encoding='utf-8') as file:
                        shiti = file.read()
                    QA=panduan(shiti,plan_value,Rprop[-1])   
                    if QA:
                        print('恭喜您，质量合格')
                    else:
                        print("抱歉，质量检验不合格")
                        print(parent_node_name+"的"+node_name1+"和"+node_name2+"之间"+result)
    else:
        start_node_properties = extract_ARprop(text)
        parent_node_properties = extract_SRprop(text)
        property_name =extract_shuxing(text)
        node_name = obj[-1] 
        parent_node_name = sobj[0]
        parent_node_label = f"`{parent_node_name}`"
        node_name_label = f"`{node_name}`"
     
        parent_rel = "包含"

        # 构建针对父节点的匹配子句，手动添加父节点的name属性和其他属性
        match_clause = f"MATCH (parentNode:{parent_node_label} {{name: $parent_node_name"
        if parent_node_properties:
            parent_property_conditions = ", " + ", ".join([f"{key}: ${'parent_' + key}" for key in parent_node_properties.keys()])
            match_clause += parent_property_conditions
        match_clause += f"}})-[:{parent_rel}]->"

        # 构建针对起始节点的匹配子句，包括起始节点的名字和属性
        match_clause += f"(startNode:{node_name_label} {{name: $node_name"
        if start_node_properties:
            start_property_conditions = ", " + ", ".join([f"{key}: ${key}" for key in start_node_properties.keys()])
            match_clause += start_property_conditions
        match_clause += "})"
        query = f"{match_clause} RETURN startNode.{property_name}"

        # 添加返回特定属性值的部分
        property_name_with_deviation = property_name + "允许偏差"

        parameters = {"node_name": node_name,"parent_node_name":sobj[0]}
        parameters.update(start_node_properties)
        parameters.update({f"parent_{key}": value for key, value in parent_node_properties.items()})            
        # 尝试构建查询来检索新形成的属性名的值
        deviation_query = f"{match_clause} RETURN startNode.{property_name_with_deviation} AS deviationValue"

        deviation_result = test_graph.run(deviation_query, parameters=parameters)
        
        found_deviation = False           
        for record in deviation_result:
                            
            
            if record["deviationValue"] is not None:
                result=record                  
                found_deviation = True                    
                break
            

        if found_deviation:
            # 如果存在“允许偏差”属性，提示用户输入计划值
            plan_value = os.getenv('plan_INPUT')
            if plan_value==None:
                print("抱歉，请输入结构设计值")
            else:           
                result = str(record)
                result = result.strip("'")
                clear_prediction_logs(is_test=True)
                shuru(result)
                inference_script_path = 'inference.py'
                with open(inference_script_path, 'r',encoding='utf-8') as file:
                    exec(file.read())

                with open('D:\\auto-rule-transform-main\\src\\logs\\predictions\\predictions-test1.log', 'r',encoding='utf-8') as file:
                    shiti = file.read()
                QA=panduan(shiti,plan_value,Rprop[-1])   
                if QA:
                    print('恭喜您，质量合格')
                else:
                    print("抱歉，质量检验不合格")
                    print(property_name_with_deviation+result)
                                                                        
        else:
            # 如果不存在“允许偏差”属性，回退到原始属性名进行查询
            original_property_result = test_graph.run(query, parameters=parameters)
            
            for record in original_property_result:
                # 注意这里的假设是property_name是原始属性名，不包含“允许偏差”
                result = str(record)
                result = result.strip("'")
                clear_prediction_logs(is_test=True)
                shuru(result)
                inference_script_path = 'inference.py'
                with open(inference_script_path, 'r',encoding='utf-8') as file:
                    exec(file.read())

                with open('D:\\auto-rule-transform-main\\src\\logs\\predictions\\predictions-test1.log', 'r',encoding='utf-8') as file:
                    shiti = file.read()
                QA=panduan(shiti,None,Rprop[-1])   
                if QA:
                    print('恭喜您，质量合格')
                else:
                    print("抱歉，质量检验不合格")
                    print(property_name+result) 
        
 
 
 

# %%
