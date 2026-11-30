"""按节点、属性、关系和适用条件匹配图谱术语。"""
import json
import re
from dataclasses import asdict, dataclass
from functools import lru_cache
from threading import Lock


class MatchError(ValueError):
    def __init__(self, kind, text, candidates):
        self.kind, self.text, self.candidates = kind, text, candidates
        super().__init__(f"{kind} 词库中无法确定“{text}”" +
                         ("。候选为 " + "、".join(candidates) if candidates else ""))


@dataclass(frozen=True)
class TermMatch:
    kind: str
    input: str
    canonical: str
    method: str
    score: float

    def record(self):
        return asdict(self)


def relation_family(edge):
    """Keep graph thresholds in the full edge name. Match only the role of the edge."""
    if "检验方法" in edge or "检查方法" in edge or not re.search(r"\d", edge):
        return ""
    for direction in ("坡向", "朝向", "流向"):
        if direction in edge:
            return re.split(r"[\d应]", edge, maxsplit=1)[0] + direction
    if "允许" in edge:
        return edge.split("允许", 1)[0]
    return re.split(r"不宜|不应|不小于|不大于|应|是|大于|小于|[\d]", edge, maxsplit=1)[0]


class TermIndex:
    def __init__(self, entries):
        self.words = {k: set(v) for k, v in entries.items()}
        self.words["condition"].update(part for text in entries["condition"] for part in text.split("且"))
        self.families = {}
        for relation in entries["relation"]:
            family = relation_family(relation)
            if family:
                self.families.setdefault(family, []).append(relation)
        self.words["relation_family"] = set(self.families)
        self._models = {}
        self._lock = Lock()

    def match(self, kind, text):
        if not text or not text.strip() or not self.words[kind]:
            raise MatchError(kind, text, [])
        if text in self.words[kind]:
            return TermMatch(kind, text, text, "exact", 1.0)
        from fuzzychinese import FuzzyChineseMatch
        # Lock transform and score lookup together because the matcher caches its latest scores.
        with self._lock:
            if kind not in self._models:
                model = FuzzyChineseMatch(ngram_range=(3, 3), analyzer="stroke")
                model.fit(sorted(self.words[kind]))
                self._models[kind] = model
            model = self._models[kind]
            name = model.transform([text], n=1)[0, 0]
            score = model.get_similarity_score()[0, 0]
        return TermMatch(kind, text, str(name), "stroke", round(float(score), 4))


@lru_cache(maxsize=1)
def term_index():
    from data import ASSETS

    return TermIndex(json.loads((ASSETS / "terms.json").read_text(encoding="utf-8")))


if __name__ == "__main__":
    import pandas as pd
    from fuzzychinese import FuzzyChineseMatch
    import pickle
    excel_file1 = 'D:\\陈高同（研究生）\\智能问答系统\\属性值名称.xlsx'  # 这里的 Excel 路径和列名对应本机导出的词表。
    excel_file2 = 'D:\\陈高同（研究生）\\智能问答系统\\关系名称.xlsx'
    excel_file3 = 'D:\\陈高同（研究生）\\智能问答系统\\节点名称.xlsx'
    excel_file4 = 'D:\\陈高同（研究生）\\智能问答系统\\性质.xlsx'
    df1 = pd.read_excel(excel_file1, engine='openpyxl')
    df2 = pd.read_excel(excel_file2, engine='openpyxl')
    df3 = pd.read_excel(excel_file3, engine='openpyxl')
    df4 = pd.read_excel(excel_file4, engine='openpyxl')

    phrases1 = df1['Name'].tolist()
    test_dict1 =  pd.Series(phrases1)

    phrases2 = df2['relationship_type'].tolist()
    test_dict2 =  pd.Series(phrases2)

    phrases3 = df3['name'].tolist()
    test_dict3 =  pd.Series(phrases3)

    phrases4 = df4['性质'].tolist()
    test_dict4 =  pd.Series(phrases4)



    fcm_prop = FuzzyChineseMatch(ngram_range=(3, 3), analyzer='stroke')
    fcm_prop.fit(test_dict1)
    with open('fcm_prop.pkl', 'wb') as f:
        pickle.dump(fcm_prop, f)

    fcm_rel = FuzzyChineseMatch(ngram_range=(3, 3), analyzer='stroke')
    fcm_rel.fit(test_dict2)
    with open('fcm_rel.pkl', 'wb') as f:
        pickle.dump(fcm_rel, f)

    fcm_obj = FuzzyChineseMatch(ngram_range=(3, 3), analyzer='stroke')
    fcm_obj.fit(test_dict3)
    with open('fcm_obj.pkl', 'wb') as f:
        pickle.dump(fcm_obj, f)

    fcm_Arprop = FuzzyChineseMatch(ngram_range=(3, 3), analyzer='stroke')
    fcm_Arprop.fit(test_dict4)
    with open('fcm_Arprop.pkl', 'wb') as f:
        pickle.dump(fcm_Arprop, f)
