"""中文 BERT 语义标注，支持原句问答和文件批量预测。"""
from functools import lru_cache
import os
from pathlib import Path
import re

import torch

from data import ROOT, Span

#加载分词器、加载好权重的模型、标签表
@lru_cache(maxsize=1)
def load_tagger():
    from transformers import BertConfig, BertTokenizer
    from model import BertZhTokenClassifier_
    directory = ROOT / "bert-base-chinese"
    weights = Path(os.environ.get("KQAP_BERT_WEIGHTS", ROOT / "src/models/_BertZh1_best.pth"))
    if not weights.is_file():
        raise FileNotFoundError(f"缺少微调 BERT 权重：{weights}。离线示例可使用随附的标注。")
    tags = (ROOT / "data/xiaofang/tags.txt").read_text(encoding="utf-8-sig").splitlines()
    tokenizer = BertTokenizer.from_pretrained(str(directory), do_lower_case=False, local_files_only=True)
    config = BertConfig.from_pretrained(str(directory), local_files_only=True)
    model = BertZhTokenClassifier_(len(tags), bert_config=config)
    model.load_state_dict(torch.load(weights, weights_only=True, map_location="cpu"), strict=True)
    return tokenizer, model.eval(), tags

#给成分打标签
@torch.inference_mode()
def annotate(text):
    from data import label_bio_to_iit
    tokenizer, model, tags = load_tagger()
    spaced = " ".join(character for character in text if not character.isspace())
    if not spaced:
        raise ValueError("请输入查询内容")
    batch = tokenizer(spaced, return_tensors="pt", return_special_tokens_mask=True)
    if batch.input_ids.shape[1] > 125:
        raise ValueError("查询超过当前 BERT 训练使用的 123 个有效 token，请按条文拆分")
    ids = batch.input_ids
    predictions = model(ids, batch.attention_mask).argmax(-1)[0]
    mask = ~batch.special_tokens_mask[0].bool()
    tokens = tokenizer.convert_ids_to_tokens(ids[0, mask].tolist())
    roles = [tags[i] for i in predictions[mask].tolist()]
    return [Span("".join(tokens[i:j]).replace("##", ""), tag)
            for i, j, tag in label_bio_to_iit(roles, tokens)]

#去掉问句，便于标注
def annotate_question(mode, question):
    if mode == "inspection":
        question = re.sub(r"(?:是什么|有哪些|是什么呢|是什么方法)[？?。!！\s]*$", "", question)
    return annotate(question)

#批量处理脚本
@torch.inference_mode()
def test():
    """对 test 目录的语句批量标注，并写入原有格式的预测日志。"""
    import platform

    from data import get_test_data_loader
    from legacy.bert_inference_helpers import clear_prediction_logs, log_predictions

    _, model, _ = load_tagger()
    batch_size = 4 if platform.system() == "Windows" else 32
    loader, corpus = get_test_data_loader(ROOT / "data" / "xiaofang", batch_size, max_sql=125)
    Path("logs/predictions").mkdir(parents=True, exist_ok=True)
    clear_prediction_logs(is_test=True)
    for inputs, attention in loader:
        predictions = model(inputs, attention).argmax(dim=-1)
        log_predictions(inputs, None, predictions, "test", is_test=True, corpus_=corpus)


if __name__ == "__main__":
    test()
