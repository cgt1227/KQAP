from flask import Flask, jsonify, render_template, request
from py2neo.errors import ConnectionUnavailable, ServiceUnavailable

from 文本相似_聚类 import MatchError
from 检验方法问询 import inquire
from 质量合规性检查 import diagnose

app = Flask(__name__)
app.json.ensure_ascii = False


@app.get("/")
def index():
    return render_template("index.html")


def submit(handler, **options):
    question = request.form.get("input", "").strip()
    if not question:
        return jsonify(message="未提供输入内容"), 400
    try:
        result = handler(question, **options)
    except MatchError as exc:
        return jsonify(message=str(exc), term=exc.text, candidates=exc.candidates), 422
    except ValueError as exc:
        return jsonify(message=str(exc)), 422
    except (ConnectionUnavailable, ServiceUnavailable):
        return jsonify(message="无法连接配置的 Neo4j 数据库"), 503
    except (FileNotFoundError, RuntimeError) as exc:
        return jsonify(message=str(exc)), 503
    return jsonify(result)


@app.post("/process")
def process_input():
    return submit(diagnose, design=request.form.get("plan_value"))


@app.post("/inquiry")
def inquiry():
    return submit(inquire)


if __name__ == "__main__":
    app.run(port=5001)
