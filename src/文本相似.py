import torch
from transformers import BertTokenizer, BertModel
import numpy as np
import torch.nn as nn
import pandas as pd
import os
class BertZhTokenClassifier_(nn.Module):
    def __init__(self, n_labels, p_drop=0.1, bert_name='D:\\auto-rule-transform-main\\bert-base-chinese'):
        super(BertZhTokenClassifier_, self).__init__()
        self.bert = BertModel.from_pretrained(bert_name)
        self.dropout = nn.Dropout(p_drop)
        self.classifier = nn.Linear(self.bert.config.hidden_size, n_labels)
    
    def forward(self, input_ids, attention_mask=None):
        outputs = self.bert(input_ids, attention_mask=attention_mask)
        pooled_output = outputs[1]  # 池化层的输出
        pooled_output = self.dropout(pooled_output)
        logits = self.classifier(pooled_output)
        return logits, pooled_output

# 加载预训练的BERT分词器
tokenizer = BertTokenizer.from_pretrained('D:\\auto-rule-transform-main\\bert-base-chinese')

n_label = 15
model = BertZhTokenClassifier_(n_label, p_drop=0.1)
model_path = 'D:\\auto-rule-transform-main\\src\\models\\_BertZh1_best.pth'

# 将模型移到指定设备
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
model.to(device)

# 加载微调后的模型权重
model.load_state_dict(torch.load(model_path, map_location=device))
excel_file1 = 'D:\\陈高同（研究生）\\智能问答系统\\属性值名称.xlsx'  # 这里的 Excel 路径和列名对应本机导出的词表。
excel_file2 = 'D:\\陈高同（研究生）\\智能问答系统\\关系名称.xlsx'
excel_file3 = 'D:\\陈高同（研究生）\\智能问答系统\\节点名称.xlsx'
excel_file4 = 'D:\\陈高同（研究生）\\智能问答系统\\性质.xlsx'
df1 = pd.read_excel(excel_file1, engine='openpyxl')
df2 = pd.read_excel(excel_file2, engine='openpyxl')
df3 = pd.read_excel(excel_file3, engine='openpyxl')
df4 = pd.read_excel(excel_file4, engine='openpyxl')
phrases1 = df1['Name'].tolist()
phrases2 = df2['relationship_type'].tolist()
phrases3 = df3['name'].tolist()
phrases4 = df4['性质'].tolist()
def encode_phrases(phrases, tokenizer, model):
    embeddings = []
    model.eval()
    with torch.no_grad():
        for phrase in phrases:
            inputs = tokenizer.encode_plus(phrase, return_tensors='pt', truncation=True, padding='max_length', max_length=128)
            inputs = {key: value.to(device) for key, value in inputs.items()}
            # 移除不需要的键
            inputs.pop('token_type_ids', None)
            _, pooled_output = model(**inputs)
            # 使用池化输出表示句子
            cls_embedding = pooled_output.cpu().numpy()
            embeddings.append(cls_embedding.flatten())
    return np.array(embeddings)

# 编码所有词组
phrase_embeddings1 = encode_phrases(phrases1, tokenizer, model)
phrase_embeddings2 = encode_phrases(phrases2, tokenizer, model)
phrase_embeddings3 = encode_phrases(phrases3, tokenizer, model)
phrase_embeddings4 = encode_phrases(phrases4, tokenizer, model)

def cosine_similarity(a, b):
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))

def find_most_similar(input_phrase, phrases, phrase_embeddings, tokenizer, model):
    input_embedding = encode_phrases([input_phrase], tokenizer, model)[0]
    input_embedding = input_embedding.flatten()
    similarities = [cosine_similarity(input_embedding, emb) for emb in phrase_embeddings]
    most_similar_idx = np.argmax(similarities)
    most_similar_phrase = phrases[most_similar_idx]
    most_similar_score = similarities[most_similar_idx]
    return most_similar_phrase

np.save('phrase_embeddings1.npy', phrase_embeddings1)
np.save('phrase_embeddings2.npy', phrase_embeddings2)
np.save('phrase_embeddings3.npy', phrase_embeddings3)
np.save('phrase_embeddings4.npy', phrase_embeddings4)