#!/usr/bin/env python3
#coding=utf-8

import torch
import torch.nn as nn
from pathlib import Path
from transformers import BertModel


class BertZhTokenClassifier_(nn.Module):
    def __init__(self, n_labels, p_drop=0.1, bert_name=None, bert_config=None):
        super().__init__()
        self.n_labels = n_labels
        if bert_config is None:
            bert_name = bert_name or str(Path(__file__).resolve().parents[1] / 'bert-base-chinese')
            self.bert = BertModel.from_pretrained(bert_name)
        else:
            self.bert = BertModel(bert_config)
        self.dropout = nn.Dropout(p_drop)
        in_features = self.bert.config.hidden_size
        self.classifier = nn.Linear(in_features, self.n_labels)

    def forward(self, inputs, att_mask):
        x = self.bert(inputs, attention_mask=att_mask)[0]
        x = self.dropout(x)

        x = self.classifier(x)
        return x
