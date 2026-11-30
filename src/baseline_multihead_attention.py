from pathlib import Path

import torch
from torch.utils.data import Dataset, DataLoader
from sklearn.model_selection import train_test_split
import torch.nn as nn
import torch.optim as optim
import pandas as pd
from torch.optim.lr_scheduler import StepLR

pd.set_option('display.max_rows', 1000)

DATA_DIR = Path(__file__).resolve().parents[1] / 'data' / 'xiaofang'
tag_file_path = DATA_DIR / 'tag.txt'
label_file_path = DATA_DIR / 'label.txt'

with open(tag_file_path, 'r', encoding='utf-8') as file:
    lines = file.readlines()

# 用 [词/角色] 中的语义角色表示句子。
annotated_sentences = []
for line in lines:
    elements = []
    parts = line.split('[')
    for part in parts:
        if ']' in part:
            element = part.split(']')[0]
            if '/' in element:
                element = element.rsplit('/', 1)[-1]
            elements.append(element)
    annotated_sentences.append(elements)

with open(label_file_path, 'r', encoding='utf-8') as label_file:
    labels = label_file.readlines()

labels = [int(label.strip()) - 1 for label in labels]  # 将标签从 1-4 转换为 0-3

# 构建词汇表
vocab = {"<PAD>": 0, "<UNK>": 1}
index = 2
for sentence in annotated_sentences:
    for word in sentence:
        if word not in vocab:
            vocab[word] = index
            index += 1

max_length = 50

class AnnotatedDataset(Dataset):
    def __init__(self, annotated_sentences, labels, vocab, max_length):
        self.annotated_sentences = annotated_sentences
        self.labels = labels
        self.vocab = vocab
        self.max_length = max_length
    
    def __len__(self):
        return len(self.annotated_sentences)
    
    def __getitem__(self, idx):
        sentence = self.annotated_sentences[idx]
        label = self.labels[idx]
        encoded_sentence = [self.vocab.get(word, self.vocab["<UNK>"]) for word in sentence]
        padded_sentence = encoded_sentence + [self.vocab["<PAD>"]] * (self.max_length - len(encoded_sentence))
        return {
            'input_ids': torch.tensor(padded_sentence[:self.max_length], dtype=torch.long),
            'label': torch.tensor(label, dtype=torch.long)
        }

class MultiLayerAttention(nn.Module):
    def __init__(self, vocab_size, embed_dim, hidden_dim, num_classes, num_layers=3, attention_heads=4):
        super(MultiLayerAttention, self).__init__()
        self.embedding = nn.Embedding(vocab_size, embed_dim, padding_idx=0)
        self.lstm = nn.LSTM(embed_dim, hidden_dim, num_layers=num_layers, bidirectional=True, batch_first=True)
        
        # 多头注意力
        self.attention_heads = attention_heads
        self.attention_layers = nn.ModuleList([
            nn.Linear(hidden_dim * 2, 1) for _ in range(attention_heads)
        ])
        self.attention_fc = nn.Linear(hidden_dim * 2 * attention_heads, num_classes)
    
    def forward(self, input_ids):
        embedded = self.embedding(input_ids)
        lstm_output, _ = self.lstm(embedded)
        
        # 对每一个注意力头进行操作
        head_outputs = []
        for i in range(self.attention_heads):
            attention_weights = torch.softmax(self.attention_layers[i](lstm_output), dim=1)
            head_output = torch.sum(attention_weights * lstm_output, dim=1)
            head_outputs.append(head_output)
        
        # 将所有注意力头的输出拼接
        context_vector = torch.cat(head_outputs, dim=1)
        
        # 最终分类
        logits = self.attention_fc(context_vector)
        return logits


def train(model, data_loader, loss_fn, optimizer, device):
    model = model.train()
    total_loss = 0
    total_correct = 0
    total_samples = 0

    for data in data_loader:
        input_ids = data['input_ids'].to(device)
        labels = data['label'].to(device)
        optimizer.zero_grad()
        outputs = model(input_ids)
        loss = loss_fn(outputs, labels)
        loss.backward()
        optimizer.step()
        
        total_loss += loss.item()
        _, preds = torch.max(outputs, dim=1)
        total_correct += torch.sum(preds == labels).item()
        total_samples += labels.size(0)
    
    avg_loss = total_loss / len(data_loader)
    accuracy = total_correct / total_samples
    return avg_loss, accuracy

def eval_model(model, data_loader, loss_fn, device):
    model = model.eval()
    total_loss = 0
    total_correct = 0

    with torch.no_grad():
        for data in data_loader:
            input_ids = data['input_ids'].to(device)
            labels = data['label'].to(device)
            outputs = model(input_ids)
            loss = loss_fn(outputs, labels)
            total_loss += loss.item()
            _, preds = torch.max(outputs, dim=1)
            total_correct += torch.sum(preds == labels).item()
    
    avg_loss = total_loss / len(data_loader)
    accuracy = total_correct / len(data_loader.dataset)
    return avg_loss, accuracy

# 划分数据集
train_sentences, val_sentences, train_labels, val_labels = train_test_split(
    annotated_sentences, labels, test_size=0.2, random_state=42
)

from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix

def eval_model_metrics_with_confusion(model, data_loader, device):
    model = model.eval()
    all_preds = []
    all_labels = []

    with torch.no_grad():
        for data in data_loader:
            input_ids = data['input_ids'].to(device)
            labels = data['label'].to(device)
            outputs = model(input_ids)
            _, preds = torch.max(outputs, dim=1)

            all_preds.extend(preds.cpu().numpy())
            all_labels.extend(labels.cpu().numpy())

    # 计算每个类别的指标
    accuracy = accuracy_score(all_labels, all_preds)
    precision_per_class = precision_score(all_labels, all_preds, average=None)
    recall_per_class = recall_score(all_labels, all_preds, average=None)
    f1_per_class = f1_score(all_labels, all_preds, average=None)

    # 计算总体指标（宏平均）
    precision_macro = precision_score(all_labels, all_preds, average='macro')
    recall_macro = recall_score(all_labels, all_preds, average='macro')
    f1_macro = f1_score(all_labels, all_preds, average='macro')

    # 计算总体指标（加权平均）
    precision_weighted = precision_score(all_labels, all_preds, average='weighted')
    recall_weighted = recall_score(all_labels, all_preds, average='weighted')
    f1_weighted = f1_score(all_labels, all_preds, average='weighted')

    cm = confusion_matrix(all_labels, all_preds)

    return accuracy, precision_per_class, recall_per_class, f1_per_class, precision_macro, recall_macro, f1_macro, precision_weighted, recall_weighted, f1_weighted, cm



# 数据加载
train_dataset = AnnotatedDataset(train_sentences, train_labels, vocab, max_length)
val_dataset = AnnotatedDataset(val_sentences, val_labels, vocab, max_length)

train_loader = DataLoader(train_dataset, batch_size=2, shuffle=True)
val_loader = DataLoader(val_dataset, batch_size=2)

# 模型初始化
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
vocab_size = len(vocab)
embed_dim = 256
hidden_dim = 256
num_classes = 4
model = MultiLayerAttention(vocab_size, embed_dim, hidden_dim, num_classes, attention_heads=4)
model = model.to(device)


# 训练参数
loss_fn = nn.CrossEntropyLoss().to(device)
optimizer = optim.Adam(model.parameters(), lr=1e-3)

scheduler = StepLR(optimizer, step_size=50, gamma=0.1)

num_epochs = 250

for epoch in range(num_epochs):
    train_loss, train_acc = train(model, train_loader, loss_fn, optimizer, device)
    print(f"Epoch {epoch + 1}, Training Loss: {train_loss}, Training Accuracy: {train_acc:.4f}")

    eval_loss, eval_acc = eval_model(model, val_loader, loss_fn, device)
    print(f"Epoch {epoch + 1}, Eval Loss: {eval_loss}, Eval Accuracy: {eval_acc:.4f}")

    print(f"Current learning rate: {scheduler.get_last_lr()[0]}")

    scheduler.step()

# 在最后的epoch后计算每个类别的指标以及混淆矩阵
# 在最后的epoch后计算每个类别的指标以及混淆矩阵
(accuracy, precision_per_class, recall_per_class, f1_per_class,
 precision_macro, recall_macro, f1_macro,
 precision_weighted, recall_weighted, f1_weighted, cm) = eval_model_metrics_with_confusion(model, val_loader, device)

print("\nFinal Evaluation Metrics:")
print(f"Overall Accuracy: {accuracy:.4f}")
for i in range(len(precision_per_class)):
    print(f"Class {i}: Precision: {precision_per_class[i]:.4f}, Recall: {recall_per_class[i]:.4f}, F1-Score: {f1_per_class[i]:.4f}")

print(f"\nMacro Average Precision: {precision_macro:.4f}, Recall: {recall_macro:.4f}, F1-Score: {f1_macro:.4f}")
print(f"Weighted Average Precision: {precision_weighted:.4f}, Recall: {recall_weighted:.4f}, F1-Score: {f1_weighted:.4f}")

print("\nConfusion Matrix:")
print(cm)