# KQAP file index

For graph setup, the eight web examples and model training commands, see the [README](README.md).

## Web app and eight examples

| File | Purpose |
| --- | --- |
| [src/app.py](src/app.py) | Serves the Flask page and routes requests to quality diagnosis (`/process`) or inspection-method lookup (`/inquiry`). |
| [src/质量合规性检查.py](src/质量合规性检查.py) | Uses templates A1.1–A1.4 to retrieve a rule, annotates the rule with BERT and checks the reported measurement against it. |
| [src/检验方法问询.py](src/检验方法问询.py) | Uses templates A2.1–A2.4 to retrieve the inspection methods for the specified component and conditions. |
| [src/inference.py](src/inference.py) | Loads the fine-tuned BERT tagger and returns labeled spans from questions and retrieved rules. |
| [src/legacy_query_helpers.py](src/legacy_query_helpers.py) | Connects both query handlers to Neo4j, selects the query function by template ID and builds parameterized Cypher. |
| [src/文本相似_聚类.py](src/文本相似_聚类.py) | Matches terms within a graph category. It tries the exact spelling first, then selects the closest Chinese character stroke-trigram match. |
| [src/templates/index.html](src/templates/index.html) | Defines the two Chinese web forms and displays the answer returned for each question. |
| [src/static/R.jpg](src/static/R.jpg) | Image shown above the two forms on the web page. |
| [examples/templates.json](examples/templates.json) | Contains the eight Chinese inputs, their semantic annotations, expected template IDs and any required design values. |
| [examples/show_templates.py](examples/show_templates.py) | Runs the eight examples. It prints the selected template and Cypher offline and retrieves the answers when run with `--graph`. |

## Graph and model files

| File | Purpose |
| --- | --- |
| [data/neo4j/neo4j.dump](data/neo4j/neo4j.dump) | Neo4j snapshot of the original graph used for the web examples (250 nodes and 571 relationships). |
| [src/build_knowledge_graph.py](src/build_knowledge_graph.py) | Builds Neo4j nodes, properties and directed relationships from the 765 annotated rules in the script. |
| [src/知识图谱的元素导出.py](src/知识图谱的元素导出.py) | Exports graph relationships, property keys and node property values to Excel workbooks. |
| [data/kqap/terms.json](data/kqap/terms.json) | Lists the canonical node names, properties, relationships and conditions used in term matching. |
| [data/kqap/template_models.pt](data/kqap/template_models.pt) | Stores the weights, role vocabularies and template IDs for the diagnosis and inspection classifiers. |
| `src/models/_BertZh1_best.pth` | Local checkpoint for the BERT tagger used on questions and retrieved rules. See the README for the release download. |

## Training and evaluation scripts

| File | Purpose |
| --- | --- |
| [src/train.py](src/train.py) | Fine-tunes the BERT tagger over five folds (30 epochs per fold by default) and saves the checkpoints and validation metrics. |
| [src/model.py](src/model.py) | Defines the Chinese BERT encoder and the layer that predicts a BIO label for each token. |
| [src/data.py](src/data.py) | Reads the BIO corpus, groups sentences into folds, aligns labels with WordPieces and builds semantic-role sequences for template prediction. |
| [src/train_template_classifier.py](src/train_template_classifier.py) | Trains and evaluates the two AB-BiLSTM classifiers. At query time it loads their weights and predicts the template from the semantic roles. |
| [src/绘制混淆矩阵.py](src/绘制混淆矩阵.py) | Records out-of-fold token predictions and generates the counts, row proportions and plot for Figure 8. |
| [src/训练集划分.py](src/训练集划分.py) | Runs the split-only mode of `train.py` to generate the BERT fold assignments. |
| [src/check_bio_corpus.py](src/check_bio_corpus.py) | Uses the same split-only entry point to check the BIO corpus and report invalid annotations by source line. |
| [src/utils.py](src/utils.py) | Provides reusable classes for recording training history, computing metrics and writing logs. |

## Corpora and labels

| File | Purpose |
| --- | --- |
| [data/xiaofang/bert_bio.txt](data/xiaofang/bert_bio.txt) | Character-level BIO training corpus, one annotated Chinese sentence per line. |
| [data/xiaofang/tags.txt](data/xiaofang/tags.txt) | Defines the BIO label order used by the BERT tagger during training and inference. |
| [data/xiaofang/bert_folds_seed2020.json](data/xiaofang/bert_folds_seed2020.json) | Records the five validation folds reconstructed with seed 2020 and the checksum of the corpus. |
| [data/xiaofang/template_labels.csv](data/xiaofang/template_labels.csv) | Links clauses to template IDs and to their source rows in the original worksheet. |
| [data/xiaofang/tag.txt](data/xiaofang/tag.txt) | Bracket-annotated quality-diagnosis clauses used in the classification experiments. |
| [data/xiaofang/label.txt](data/xiaofang/label.txt) | Diagnosis template IDs paired line by line with `tag.txt`. |
| [data/xiaofang/tag_jianyan.txt](data/xiaofang/tag_jianyan.txt) | Bracket-annotated questions about inspection methods. |
| [data/xiaofang/label_jianyan.txt](data/xiaofang/label_jianyan.txt) | Inspection template IDs paired line by line with `tag_jianyan.txt`. |
| [data/xiaofang/annotated_sentences.csv](data/xiaofang/annotated_sentences.csv) | Stores comma-separated sequences of semantic roles for the diagnosis clauses. |
| [data/xiaofang/sentences_all.json](data/xiaofang/sentences_all.json) | Stores clause text, span offsets and semantic labels in JSON. |
| [data/xiaofang/sentences.txt](data/xiaofang/sentences.txt) | Four English building-rule examples in bracketed annotation format. |

## Chinese BERT configuration and tokenizer

| File | Purpose |
| --- | --- |
| [bert-base-chinese/config.json](bert-base-chinese/config.json) | Architecture settings used to instantiate the Chinese BERT encoder. |
| [bert-base-chinese/vocab.txt](bert-base-chinese/vocab.txt) | WordPiece vocabulary mapping tokens to the IDs expected by Chinese BERT. |
| [bert-base-chinese/tokenizer_config.json](bert-base-chinese/tokenizer_config.json) | Tokenizer settings, including case handling and maximum sequence length. |
| [bert-base-chinese/tokenizer.json](bert-base-chinese/tokenizer.json) | Serialized tokenizer containing the WordPiece model and its text-processing rules. |
| [bert-base-chinese/README.md](bert-base-chinese/README.md) | Model card for the pretrained Chinese BERT model. |
| [bert-base-chinese/gitattributes](bert-base-chinese/gitattributes) | Copy of the Git LFS file patterns distributed with the pretrained model. |

## Comparison experiments

| File | Purpose |
| --- | --- |
| [src/baseline_cnn.py](src/baseline_cnn.py) | Classifies role sequences with convolutions of several kernel sizes and max pooling. |
| [src/baseline_dcnn.py](src/baseline_dcnn.py) | Tests a deeper classifier with stacked one-dimensional convolutional layers. |
| [src/baseline_lstm.py](src/baseline_lstm.py) | Classifies each role sequence from the final output of a unidirectional LSTM. |
| [src/baseline_capsule.py](src/baseline_capsule.py) | Tests a classifier with a bidirectional LSTM and capsule layers. |
| [src/baseline_multihead_attention.py](src/baseline_multihead_attention.py) | Tests multiple attention heads over the output of a bidirectional LSTM. |
| [src/baseline_bilstm_attention.py](src/baseline_bilstm_attention.py) | Trains a bidirectional LSTM with a single attention layer as a classification baseline. |
| [src/baseline_one_hot.py](src/baseline_one_hot.py) | Tests one-hot role vectors as inputs to the attention-based BiLSTM. |
| [src/baseline_skip_gram.py](src/baseline_skip_gram.py) | Tests an attention-based BiLSTM with frozen Skip-Gram role embeddings. |
| [src/bilstm_attention_experiment.py](src/bilstm_attention_experiment.py) | Runs a separate BiLSTM attention experiment and reports classification metrics and a confusion matrix. |
| [src/文本相似.py](src/文本相似.py) | Compares graph terms using Chinese BERT embeddings and cosine similarity. |
| [src/文本相似_LIB.py](src/文本相似_LIB.py) | Trains a SentencePiece tokenizer on a term list and compares BERT term vectors by cosine similarity. |

## Earlier query and rule-parsing scripts

| File | Purpose |
| --- | --- |
| [src/legacy/检验方法问询.py](src/legacy/检验方法问询.py) | Keeps the original command-line entry point. It calls the current inspection query and prints one method per line. |
| [src/legacy/质量合规性检查.py](src/legacy/质量合规性检查.py) | Reads file-based annotations and queries Neo4j for the applicable quality rule. |
| [src/legacy/质量合规性检查（模糊查询）.py](src/legacy/质量合规性检查（模糊查询）.py) | Variant of the earlier diagnosis script that loads four saved term matchers before querying the graph. |
| [src/legacy_ner_inference.py](src/legacy_ner_inference.py) | Earlier batch BERT inference script for token labeling from files. |
| [src/legacy/bert_inference_helpers.py](src/legacy/bert_inference_helpers.py) | Writes and clears token prediction logs for the earlier file-based inference scripts. |
| [src/ruleparse.py](src/ruleparse.py) | Earlier parser that uses NLTK and ANTLR to turn labeled clauses into rule-check trees. |
| [src/fcm_obj.pkl](src/fcm_obj.pkl) | Saved stroke-based matcher for node names in the earlier fuzzy query. |
| [src/fcm_prop.pkl](src/fcm_prop.pkl) | Saved stroke-based matcher for property names in the earlier fuzzy query. |
| [src/fcm_rel.pkl](src/fcm_rel.pkl) | Saved stroke-based matcher for relationship names in the earlier fuzzy query. |
| [src/fcm_Arprop.pkl](src/fcm_Arprop.pkl) | Saved stroke-based matcher for applicability conditions in the earlier fuzzy query. |

## Tests

| File | Purpose |
| --- | --- |
| [tests/test_kqap.py](tests/test_kqap.py) | Checks template selection, term matching and graph queries. With live tests enabled it checks all eight answers through Flask and Neo4j. |
| [tests/test_bert_folds.py](tests/test_bert_folds.py) | Checks fold coverage, grouping of repeated sentences, learning-rate updates and per-fold checkpoints. |
| [tests/test_bert_confusion.py](tests/test_bert_confusion.py) | Checks WordPiece alignment, semantic label grouping and counts for the Figure 8 confusion matrix. |
| [tests/test_template_holdout.py](tests/test_template_holdout.py) | Checks that related questions stay together in the split, augmentation uses only training clauses and test questions stay held out. |

## Repository files

| File | Purpose |
| --- | --- |
| [README.md](README.md) | Explains how to restore the graph, start the web app, try the eight examples and train the models. |
| [TRAINING_GUIDE.md](TRAINING_GUIDE.md) | Indexes the source, data, model files and tests. |
| [requirements.txt](requirements.txt) | Lists the Python dependencies for the web app, examples, training and graph access. |
| [.gitignore](.gitignore) | Defines Git exclusions for local weights, logs, caches and generated outputs. |
| [LICENSE](LICENSE) | Contains the MIT license and Yucheng Zhou's copyright notice. |
