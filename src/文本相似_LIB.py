import sentencepiece as spm
import os



import pandas as pd
import sentencepiece as spm
import torch
from transformers import BertTokenizer, BertModel
import numpy as np
import torch.nn as nn
import pandas as pd
import os
# Excel 路径和列名对应导出的节点词表。
excel_file1 = 'D:\\陈高同（研究生）\\智能问答系统\\节点名称.xlsx'
df1 = pd.read_excel(excel_file1, engine='openpyxl')
phrases1 = df1['name'].tolist()

vocab_list = phrases1

# 将词汇列表保存到临时文本文件
with open("vocab_list.txt", "w", encoding="utf-8") as f:
    for vocab in vocab_list:
        f.write(vocab + "\n")


# 设置SentencePiece模型参数
model_prefix = "lib_tokenizer"
vocab_size = 300

# 训练模型
spm.SentencePieceTrainer.train(input="vocab_list.txt", model_prefix=model_prefix, vocab_size=vocab_size, model_type="bpe")

# 加载训练好的模型
import sentencepiece as spm
from transformers import BertModel, BertTokenizer
import torch
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

# 加载自定义的SentencePiece模型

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
import sentencepiece as spm
from transformers import BertModel, BertTokenizer
import torch
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

# 加载自定义的SentencePiece模型
sp_model = spm.SentencePieceProcessor(model_file='lib_tokenizer.model')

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

def encode_phrases_with_sentencepiece(phrases, sp_model, tokenizer, model):
    embeddings = []
    model.eval()
    with torch.no_grad():
        for phrase in phrases:
            # 使用自定义的SentencePiece模型进行分词
            pieces = sp_model.encode_as_pieces(phrase)
            input_ids = tokenizer.convert_tokens_to_ids(pieces)
            inputs = tokenizer.encode_plus(input_ids, return_tensors='pt', truncation=True, padding='max_length', max_length=128)
            inputs = {key: value.to(device) for key, value in inputs.items()}
            # 移除不需要的键
            inputs.pop('token_type_ids', None)
            _, pooled_output = model(**inputs)
            # 使用池化输出表示句子
            cls_embedding = pooled_output.cpu().numpy()
            embeddings.append(cls_embedding.flatten())
    return np.array(embeddings)

def cosine_similarity(a, b):
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))

def find_most_similar(input_phrase, phrases, phrase_embeddings, sp_model, tokenizer, model):
    input_embedding = encode_phrases_with_sentencepiece([input_phrase], sp_model, tokenizer, model)[0]
    input_embedding = input_embedding.flatten()
    similarities = [cosine_similarity(input_embedding, emb) for emb in phrase_embeddings]
    most_similar_idx = np.argmax(similarities)
    most_similar_phrase = phrases[most_similar_idx]
    most_similar_score = similarities[most_similar_idx]
    return most_similar_phrase, most_similar_score

# 示例短语列表
excel_file1 = 'D:\\陈高同（研究生）\\智能问答系统\\节点名称.xlsx'

df1 = pd.read_excel(excel_file1, engine='openpyxl')
phrases1 = df1['name'].tolist()

# 编码所有短语
phrase_embeddings = encode_phrases_with_sentencepiece(phrases1, sp_model, tokenizer, model)

# 输入一个短语，找到最相似的短语
input_phrase = '柱'
most_similar_phrase, similarity_score = find_most_similar(input_phrase, phrases1, phrase_embeddings, sp_model, tokenizer, model)
print(f"The most similar phrase to '{input_phrase}' is '{most_similar_phrase}' with a similarity score of {similarity_score}")
