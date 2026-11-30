from pathlib import Path

import torch
from torch.utils.data import Dataset, DataLoader
from sklearn.model_selection import train_test_split
import torch.nn as nn
import torch.optim as optim
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix
from torch.optim.lr_scheduler import StepLR
import pandas as pd
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix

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

labels = [int(label.strip()) - 1 for label in labels]

# 构建词汇表
vocab = {"<PAD>": 0, "<UNK>": 1}
index = 2
for sentence in annotated_sentences:
    for word in sentence:
        if word not in vocab:
            vocab[word] = index
            index += 1

# 最大句子长度
max_length = 50

# 自定义数据集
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

# DCNN 模型
class DCNN_Text(nn.Module):
    def __init__(self, vocab_size, embed_dim, num_classes):
        super(DCNN_Text, self).__init__()
        self.embedding = nn.Embedding(vocab_size, embed_dim, padding_idx=0)

        # Dynamic Convolutional Neural Network
        self.conv1 = nn.Sequential(
          nn.Conv1d(embed_dim, 128, kernel_size=7, stride=1, padding=3),
          nn.ReLU(),
          nn.MaxPool1d(kernel_size=3, stride=3, padding=0)
        )

        self.conv2 = nn.Sequential(
          nn.Conv1d(128, 256, kernel_size=7, stride=1, padding=3), 
          nn.ReLU(),
          nn.MaxPool1d(kernel_size=3, stride=3, padding=0)
        )

        self.conv3 = nn.Sequential(
          nn.Conv1d(256, 256, kernel_size=3, stride=1, padding=1),
          nn.ReLU()
        )

        self.conv4 = nn.Sequential(
          nn.Conv1d(256, 256, kernel_size=3, stride=1, padding=1),
          nn.ReLU()
        )

        self.conv5 = nn.Sequential(
          nn.Conv1d(256, 256, kernel_size=3, stride=1, padding=1),
          nn.ReLU()
        )

        self.conv6 = nn.Sequential(
          nn.Conv1d(256, 256, kernel_size=3, stride=1, padding=1),
          nn.ReLU(),
          nn.MaxPool1d(kernel_size=3, stride=3, padding=0)
        )

        self.fc1 = nn.Linear(256, 1024)
        self.fc2 = nn.Linear(1024, 1024)
        self.fc3 = nn.Linear(1024, num_classes)

    def forward(self, x):
        # x: [batch_size, seq_length]
        x = self.embedding(x)  # [batch_size, seq_length, embed_dim]
        x = x.permute(0, 2, 1)  # [batch_size, embed_dim, seq_length]

        x = self.conv1(x) 
        x = self.conv2(x)
        x = self.conv3(x)
        x = self.conv4(x)
        x = self.conv5(x)
        x = self.conv6(x)

        # collapse
        x = x.view(x.size(0), -1)
        x = self.fc1(x)
        x = self.fc2(x)
        x = self.fc3(x)

        return x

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
def eval_model_metrics(model, data_loader, device):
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

    # 计算宏平均和加权平均
    precision_macro = precision_score(all_labels, all_preds, average='macro')
    recall_macro = recall_score(all_labels, all_preds, average='macro')
    f1_macro = f1_score(all_labels, all_preds, average='macro')

    precision_weighted = precision_score(all_labels, all_preds, average='weighted')
    recall_weighted = recall_score(all_labels, all_preds, average='weighted')
    f1_weighted = f1_score(all_labels, all_preds, average='weighted')

    return (accuracy, precision_per_class, recall_per_class, f1_per_class,
            precision_macro, recall_macro, f1_macro,
            precision_weighted, recall_weighted, f1_weighted)

# 划分数据集
train_sentences, val_sentences, train_labels, val_labels = train_test_split(
    annotated_sentences, labels, test_size=0.2, random_state=42
)

# 数据加载
train_dataset = AnnotatedDataset(train_sentences, train_labels, vocab, max_length)
val_dataset = AnnotatedDataset(val_sentences, val_labels, vocab, max_length)

train_loader = DataLoader(train_dataset, batch_size=2, shuffle=True)
val_loader = DataLoader(val_dataset, batch_size=2)

# 模型初始化
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
vocab_size = len(vocab)  
embed_dim = 256
num_classes = 4

model = DCNN_Text(vocab_size, embed_dim, num_classes)
model = model.to(device)

# 训练参数 
loss_fn = nn.CrossEntropyLoss().to(device)
optimizer = optim.Adam(model.parameters(), lr=1e-3)
scheduler = StepLR(optimizer, step_size=50, gamma=0.1)

# 训练
num_epochs = 50
for epoch in range(num_epochs):
    train_loss, train_acc = train(model, train_loader, loss_fn, optimizer, device)
    print(f"Epoch {epoch + 1}, Training Loss: {train_loss:.4f}, Training Accuracy: {train_acc:.4f}")

    val_loss, val_acc = eval_model(model, val_loader, loss_fn, device)
    print(f"Epoch {epoch + 1}, Validation Loss: {val_loss:.4f}, Validation Accuracy: {val_acc:.4f}")
    scheduler.step()

print("Training complete!")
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