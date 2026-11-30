"""Compatibility imports and log writers for the original file-based inference scripts."""
import argparse
from datetime import datetime
from glob import glob
import os
import pathlib
import platform
import shutil
import socket
import time

import pandas as pd
import torch
import torch.nn as nn

from data import get_test_data_loader
from model import BertZhTokenClassifier_
from utils import get_elapsed_time


def clear_prediction_logs(is_test=False):
    def _fn_flag(fn_dir_, fn_):
        if not os.path.isfile(os.path.join(fn_dir_, fn_)):
            return False

        if is_test:
            return '-test' in fn_.lower()
        else:
            return '-train' in fn_.lower() or '-val' in fn_.lower()

    pathlib.Path('./logs/predictions').mkdir(exist_ok=True)
    pathlib.Path('./logs/predictions/bak').mkdir(exist_ok=True)

    log_dir = './logs/predictions/'
    log_bak_dir = log_dir + 'bak/'

    for fn in os.listdir(log_bak_dir):
        if _fn_flag(log_bak_dir, fn):
            os.remove(log_bak_dir + fn)

    for fn in os.listdir(log_dir):
        if _fn_flag(log_dir, fn):
            shutil.move(log_dir + fn, log_bak_dir + fn)


def log_predictions(inputs, labels, preds, comment='train', is_test=False, corpus_=None):
    """inputs: shape: [bs, sql]; labels: shape: [bs*sql]"""
    bs = inputs.shape[0]
    preds = preds.view(bs, -1)
    if labels is not None:
        labels = labels.view(bs, -1)

    is_print = is_test or args.verbose >= 3
    is_log = is_test or args.verbose >= 1
    if corpus_ is None:
        corpus_ = corpus

    for i in range(bs):
        seq = inputs[i]
        label = labels[i] if labels is not None else None
        pred = preds[i]
        label_str, pred_str, seq_str = corpus_.render_seq_labels(seq, label, pred)
        label_str = label_str.replace('##','') if label_str else label_str
        pred_str = pred_str.replace('##','')
        seq_str = seq_str.replace('##','')

        if is_log:
            with open(f"./logs/predictions/predictions-{comment}.log", 'a+', encoding='utf8') as fp:
                fp.write(f'seq:   {seq_str}\n')
                if not is_test:
                    fp.write(f'label: {label_str}\n')
                fp.write(f'pred:  {pred_str}\n\n')
            if is_test:
                with open(f"./logs/predictions/predictions-{comment}1.log", 'a+', encoding='utf8') as fp:
                    fp.write(f'{pred_str}\n')
    pred_str_list = []
    for i in range(bs):
        pred_str_list.append(pred_str)

    return pred_str_list


def log(msg, end='\n'):
    c = ''
    c = '' if c == '0' else c

    print(msg, end=end)
    with open(f'./logs/train{c}.log', 'a+') as f_:
        f_.write(msg)
        f_.write(end)
