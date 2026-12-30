# Data-backed advisory intent routing
## Real public supervised training
[CLINC150, official repository](https://github.com/clinc/oos-eval), Larson et al., EMNLP 2019 ([paper](https://aclanthology.org/D19-1131/)). The publisher describes crowd workers paraphrasing phrases and responding to intent scenarios. This is real human-authored English intent data, not real appliance repair or Shramii calls.

`python train_intent.py` downloads the exact pinned 828f8093932c8fe6ca7936c3d2e52903b1c523de source and verifies SHA256, fits a TF-IDF + supervised SGD logistic classifier on 15,000 train rows, selects an abstention threshold on 3,000 held-out validation in-domain and 100 validation OOS utterances, then evaluates the untouched 4,500 in-domain / 1,000 OOS test. Raw text is downloaded from upstream; model weights are not rehosted. Dataset attribution and original splits preserved.

| Measured metric | Value |
|---|---:|
| 150-class in-domain top-1 | 90.53% |
| Macro F1 | 90.43% |
| In-domain accepted coverage at validation-selected threshold 0.475 | 72.04% |
| Precision among accepted in-domain intents | 98.46% |
| OOS false acceptance (1,000 samples) | 4.50% |
| Related-intent subset (330 rows) top-1 | 87.58% |

The acceptance threshold was chosen to maximize correct validation acceptance subject to <=10% OOS validation false acceptance. Validation OOS false acceptance was 7%. Accuracy is from the published English intent benchmark, not a claim of Hindi, telephony or repair-call accuracy. Details in [measured results](../results/intent_metrics.json).

## Agent use
The learned classifier is an advisory routing signal; an explicit DTMF or verified customer response is still required. Never map bare "no", a generic reservation intent, an uncertain model prediction or an OOS response directly to a booking change. Opt-out, urgency, capacity and organization-policy decisions are deterministic and remain authoritative. The assignment-specific [10 bilingual JSONL examples](../data/training_examples.jsonl) are illustrative structured targets, not a trained-on-real-customer dataset.

Optional: install `requirements-train.txt` and run training, then set `INTENT_MODEL_PATH=data_cache/intent_advisory.joblib` in a private local environment. Only load a model you trained yourself; joblib files are executable serialization. The public free-hosted sandbox does not load external weights. Use an independent consented domain dataset and human labels before training a production repair-specific router.
