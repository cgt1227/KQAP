# KQAP

KQAP answers two kinds of questions about quality management in prefabricated construction. It checks whether a reported measurement meets a requirement and retrieves the inspection method for a component. It identifies components, conditions, properties and relationships in Chinese text and uses them to build a Cypher query for Neo4j.

The repository implements the core methods described by Gaotong Chen et al. in *Knowledge graph-driven question answering for prefabricated building quality management through natural language processing and transfer learning*, published in *Engineering, Construction and Architectural Management*. [Paper (DOI)](https://doi.org/10.1108/ECAM-02-2025-0298)

Example 6 asks how to check the length tolerance of a welded solid-web steel beam. Template A2.2 selects a beam that satisfies both conditions, `端部有凸缘支座板` (a flanged bearing plate at the end) and `焊接实腹` (welded solid web). It then follows the relationship `长度允许偏差检验方法是` to retrieve `钢尺` (steel ruler). [Example inputs](examples/templates.json) · [Inspection-method queries](src/检验方法问询.py)

[File index](TRAINING_GUIDE.md)

## Restore the graph and start the web app on Windows

These instructions use Python 3.9, Java 21 and Neo4j Community 5.15.0. The commands assume the repository is in `D:\KQAP-GitHub`. Substitute your own path if you extracted it elsewhere.

The web app loads its fine-tuned BERT weights from `src/models/_BertZh1_best.pth`. If the file is already there, continue to the database setup. For a GitHub source download, open **Releases**, download `_BertZh1_best.pth` from the matching release's **Assets**, and place it in `src/models/`. Create the `models` folder if needed.

### Restore and start Neo4j

For a fresh installation, run these commands in PowerShell from Neo4j's `bin` directory. Set `--from-path` to the folder containing `neo4j.dump`. The original graph contains 250 nodes and 571 relationships. [Graph dump](data/neo4j/neo4j.dump)

```powershell
.\neo4j-admin.bat database load neo4j "--from-path=D:\KQAP-GitHub\data\neo4j"
.\neo4j.bat console
```

Sign in with the default username and password (both `neo4j`) and set a new password. Run `MATCH (n) RETURN count(n) AS nodes` to verify that the graph has `250` nodes. [Neo4j Browser](http://localhost:7474/)

### Start the web app

In a second PowerShell window, run the following commands and enter your Neo4j password when prompted.

```powershell
Set-Location 'D:\KQAP-GitHub'
python -m pip install -r .\requirements.txt
$env:NEO4J_PASSWORD = Read-Host 'Local Neo4j password'
python .\src\app.py
```

Use the left panel, **质量诊断** (quality diagnosis), for measurements and optional design values. Use the right panel, **检验方法问询** (inspection-method inquiry), for inspection questions. [Open the web app](http://127.0.0.1:5001/)

### Try the eight examples in the web app

Copy the entire Chinese sentence from the table into the **请输入查询语言** field in the indicated panel. On the left, fill in **设计值（可选）** (design value) as shown. Clear the previous design value before trying example 4. On the right, enter only the question. Click **提交** (Submit) in the same panel and compare the answer with the last column.

| Example (appendix template) | Web panel | Chinese input to copy | Design value | Expected result from the original graph |
|---|---|---|---|---|
| 1 (A1.1) | Left · Quality diagnosis | 钢平台的平台支柱的弯曲矢高是20mm | `18mm` | `质量合格（依据：不大于+5mm）` |
| 2 (A1.2) | Left · Quality diagnosis | 多节柱的铣平面至第一安装孔距离是300mm | `300mm` | `质量合格（依据：是-1mm~+1mm）` |
| 3 (A1.3) | Left · Quality diagnosis | 端部高度大于2000mm的焊接实腹钢梁的端部高度是2500mm | `2500mm` | `质量合格（依据：是-3mm~+3mm）` |
| 4 (A1.4) | Left · Quality diagnosis | 卫生间的地面坡度应以1%坡向地漏 | Leave blank | `质量合格（依据：坡度1%坡向应以）` |
| 5 (A2.1) | Right · Inspection method | 钢平台的平台支柱弯曲矢高允许偏差的检验方法是什么 | N/A | 拉线、钢尺 |
| 6 (A2.2) | Right · Inspection method | 端部有凸缘支座板的焊接实腹钢梁的长度允许偏差的检验方法是什么 | N/A | 钢尺 |
| 7 (A2.3) | Right · Inspection method | 牛腿端孔到柱轴线的距离大于1000mm的多节钢柱，牛腿的翘曲允许偏差如何检验？ | N/A | 拉线、直角尺、钢尺 |
| 8 (A2.4) | Right · Inspection method | 多节柱的铣平面至第一安装孔距离允许偏差的检验方法是什么 | N/A | 尺量、观察 |

The paper illustrates A2.3 with the end height of a steel beam. Example 7 uses the same template with a provision in the original graph for a corbel on a multi-section steel column. For each inspection question, the table lists all methods returned by the original graph. [Example sentences and semantic annotations](examples/templates.json)

## Run the eight examples from the command line

After installing the dependencies, run these commands from the repository root. By default, the examples use the supplied semantic annotations and graph vocabulary to generate queries offline. The examples were tested with Python 3.9, PyTorch 2.6 (CPU) and Transformers 4.57.

```bash
python examples/show_templates.py --case 6
python examples/show_templates.py
python examples/show_templates.py --term node 钢粱
python -m unittest discover -s tests -v
```

Each example prints the question, semantic annotations, predicted template ID, input and matched terms, Cypher query and query parameters. Once it has built the query, the program checks its prediction against `expected_template`. Add `--bert` to annotate the original question with the fine-tuned BERT model.

With Neo4j running, use `--graph` to retrieve answers from the original graph. For quality diagnosis, the local fine-tuned BERT model also annotates the rule retrieved from the graph. The `output` field contains the diagnosis or the inspection methods. Add `--case 7` to run only example 7.

```powershell
$env:NEO4J_PASSWORD = Read-Host 'Local Neo4j password'
python examples/show_templates.py --graph
```

## Five-fold BERT fine-tuning for semantic annotation

The training script reconstructs five folds from the BIO corpus in this repository, keeping identical sentences together. BERT trains on four folds and validates on the fifth, with **30 epochs per fold** by default. Validation scores refer to this corpus and split. [BIO corpus](data/xiaofang/bert_bio.txt) · [Default fold assignments](data/xiaofang/bert_folds_seed2020.json)

To inspect the fold assignments, run `python src/train.py --split-only`.

Each fold starts from pretrained Chinese BERT weights and uses a newly initialized classification layer, optimizer and learning-rate scheduler. The following command downloads the pretrained model and tokenizer on first use. Training runs on the CPU by default. Add `--device cuda` to use a CUDA GPU. [Pretrained model files](https://huggingface.co/google-bert/bert-base-chinese/tree/main)

```bash
python src/train.py --model google-bert/bert-base-chinese
```

If you have a complete local copy, use `python src/train.py --model "D:\models\bert-base-chinese"`. The model directory must contain the configuration, tokenizer and pretrained weights (`model.safetensors` or `pytorch_model.bin`).

Each run creates a directory under `src/logs/bert_cv`. Use `--output` to select a different parent directory. Each of `fold-1` through `fold-5` contains per-epoch metrics in `history.csv`, the checkpoint with the highest weighted validation F1 in `best.pth`, and its metrics in `metrics.json`. The run-level `summary.json` reports the mean and sample standard deviation across folds. It also reports accuracy and weighted precision, recall and F1 for the pooled validation predictions. Padding and special tokens are excluded.

The default batch size is **16** and the initial learning rate is `3e-5`. Use `--epochs` and `--batch-size` to change the number of epochs per fold and the batch size. Section 4.3 specifies `ReduceLROnPlateau` but leaves the monitored metric, patience and reduction factor unspecified. This implementation monitors validation loss in each fold and uses the PyTorch defaults `patience=10` and `factor=0.1`.

After 11 consecutive epochs without sufficient improvement in validation loss, the learning rate for the next epoch drops to one tenth of its previous value. In `history.csv`, `val_loss` is validation loss, `lr` is the rate used for the current epoch and `next_lr` is the rate for the next epoch. The scheduler settings are recorded in `summary.json` under `settings.lr_scheduler`. To use the earlier schedules, pass `--step 0` for a constant learning rate or `--step N` for `StepLR`, which adjusts the rate every `N` epochs (a positive integer).

### Validation confusion matrix

The confusion matrix follows the format of Figure 8 in the paper. Its values come from the current run. The script pools the validation predictions from the epoch with the highest weighted validation F1 in each fold and normalizes each row by its reference-class total. The plot combines `B-` and `I-` tags for the same role. The reported metrics use the full BIO labels. [Plotting script](src/绘制混淆矩阵.py)

The run directory contains the token predictions (`oof_predictions.csv`), counts (`figure8_counts.csv`) and row proportions (`figure8_proportions.csv`). To redraw the PNG, SVG and PDF from these predictions, pass the run directory to the script.

```bash
python src/绘制混淆矩阵.py "path/to/training/run"
```

## Template classification and term matching

Quality diagnosis uses templates 1–4. Inspection-method questions use templates 5–8. For an inspection clause, the answer is removed before classification. The classifier predicts the template from the sequence of semantic roles in the input. The system fills the selected template with the components, properties and conditions to generate Cypher. [Semantic role processing](src/data.py) · [Template prediction](src/train_template_classifier.py)

### Training and test data

Clauses with unambiguous template IDs are grouped by question. About 80% go into training and 20% into testing. Only training clauses are augmented, using component or property names from the training set. The only original clause for template 4 is in training, so the default test set covers the other seven templates. [Clauses and template IDs](data/xiaofang/template_labels.csv) · [Split and augmentation code](src/train_template_classifier.py)

### Train the template classifiers

Section 3.3.2 represents semantic roles with Word2Vec and classifies them with a bidirectional LSTM with attention (AB-BiLSTM). Section 4.4.2 specifies 250 epochs, a batch size of 2, 256 hidden units, dropout of 0.2, cross-entropy loss, Adam with an initial learning rate of `1e-3`, and `ReduceLROnPlateau`. The implementation uses the archived script's Skip-Gram encoding. The scheduler monitors mean training loss per epoch. The held-out original clauses are used for evaluation after training. [Classifier training](src/train_template_classifier.py)

Run the command below to inspect the configuration and data split. Add `--train` to train the classifiers and export predictions for the test clauses.

```bash
python src/train_template_classifier.py
```

| Comparison experiments | Source |
|---|---|
| Classifiers | [CNN](src/baseline_cnn.py) · [DCNN](src/baseline_dcnn.py) · [LSTM](src/baseline_lstm.py) · [Capsule network](src/baseline_capsule.py) · [Multi-head attention](src/baseline_multihead_attention.py) · [BiLSTM with attention](src/baseline_bilstm_attention.py) |
| Encodings | [One-hot encoding](src/baseline_one_hot.py) · [Skip-Gram](src/baseline_skip_gram.py) |

The four term lists come from the original FuzzyChineseMatch files. After deduplication, they contain 181 node names, 131 property names, 129 relationship names and 45 condition terms. The matcher first looks for an exact match within the corresponding list. For an unfamiliar spelling, it compares Chinese character stroke trigrams and selects the term with the highest similarity. For example, `钢粱` matches the graph term `钢梁` (steel beam). The graph supplies the specified limits, and the user supplies the measured and design values. [Term matching](src/文本相似_聚类.py)

## Query the graph from Chinese input

The web app and command-line scripts connect to `bolt://localhost:7687` by default. The default username and database name are both `neo4j`. Set `NEO4J_URI`, `NEO4J_USER` and `NEO4J_DATABASE` to override these values. Supply the password through `NEO4J_PASSWORD`.

The web endpoint `/process` accepts `input` and an optional `plan_value`. The `/inquiry` endpoint takes `input`. The response's `output` field contains the answer shown in the web app, and `trace` contains the classification, term matches and query that ran. A diagnosis response also includes the rule text and its BERT tags in `trace.rule_annotations`. For example, `是-3mm~+3mm` is tagged `[是/cmp][-3mm~+3mm/Rprop]`. To check a tolerance, the system subtracts the design value from the measured value and compares the difference with the limit. It requests a missing design value when needed and returns the original rule for review if it cannot interpret it.

With the same graph and BERT configuration, you can also run either query script directly.

```bash
python src/质量合规性检查.py "钢平台的平台支柱的弯曲矢高是20mm" --design 18mm
python src/检验方法问询.py "端部有凸缘支座板的焊接实腹钢梁的长度允许偏差的检验方法是什么"
```

The default tests check the templates, term matches, and the queries and parameters that the web app sends to the database. After restoring the original graph and configuring Neo4j and the fine-tuned BERT weights, set `KQAP_LIVE_TESTS` to `1` and rerun the tests to check all eight answers through the two web endpoints. If you use `python src/build_knowledge_graph.py` to rebuild the graph in a separate empty database, the test for example 1 uses the rule for platform-column deflection stored in that database. [Web endpoint tests](tests/test_kqap.py)
