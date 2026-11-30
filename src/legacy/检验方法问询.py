"""从旧命令行入口逐行输出查到的检验方法。"""
import sys
from pathlib import Path


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from legacy_query_helpers import read_question
    from 检验方法问询 import query_methods

    methods, _ = query_methods(read_question().question)
    for method in methods:
        print(method)
