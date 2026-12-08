# Stroke Risk Predictor



An interpretable machine learning pipeline for predicting stroke risk from synthetic electronic health record (EHR) data, with a leakage-free cohort design, model comparison, clinical benchmark validation, and an interactive Streamlit application.



**App:** run locally, see "Running the app" below.

**Live Tableau dashboard:** https://public.tableau.com/app/profile/oghenemaro.igbide/viz/StrokeRiskCohortAnalysis/Dashboard1



## Overview



This project builds a stroke risk model from raw synthetic patient records, generated using Synthea (https://synthea.mitre.org), an open-source synthetic patient generator. Rather than starting from a pre-built ML-ready dataset, the full pipeline - cohort definition, feature engineering, model training, interpretability, and clinical validation - was built from raw EHR-style data (conditions, medications, encounters).



## Key methodology



- Leakage-free labeling: each patient is assigned a cutoff date - the date of first stroke diagnosis for cases, or a randomly selected visit date for controls - and only events occurring before that date are used as features. This prevents the model from seeing post-outcome information (e.g. stroke recovery medications).

- Feature engineering: age at cutoff, presence of hypertension/atrial fibrillation/diabetes prior to cutoff, and total condition/medication counts, all computed directly from raw SNOMED/RxNorm-coded records.

- Model comparison: logistic regression vs. K-NN vs. XGBoost, all evaluated on the same 5-fold stratified cross-validation split (ROC-AUC and PR-AUC) due to severe class imbalance (\~0.5% positive rate). Logistic regression outperformed both, likely due to the limited number of positive cases relative to XGBoost's capacity to overfit.

- Interpretability: SHAP used to explain individual predictions, with features standardized first so SHAP magnitudes are comparable across features of different scales.

- Clinical validation: model performance compared against a simplified version of CHA2DS2-VASc, a real clinical stroke risk score, as a sanity-check benchmark.

- Population-level analysis: a Tableau dashboard covering age distribution, comorbidity prevalence by outcome group, model comparison, and a condition/medication scatter - complementing the patient-level Streamlit tool with cohort-wide patterns.



## Results

| Model | ROC-AUC | PR-AUC |
|---|---|---|
| Logistic Regression | 0.817 +/- 0.015 | 0.039 +/- 0.022 |
| XGBoost | 0.781 +/- 0.022 | 0.016 +/- 0.006 |
| K-NN (best, k=101) | 0.692 +/- 0.030 | 0.014 +/- 0.003 |
| Simplified CHA2DS2-VASc (benchmark) | 0.704 | 0.015 |
| Random guessing | 0.500 | 0.005 |

(5-fold stratified cross-validation, seed 42, on 23,102 synthetic patients with 120 stroke cases. Full table: `data/processed/model_comparison.csv`.)

Note: the Streamlit app (`app.py`) uses a logistic regression model trained on an earlier run with 5,747 patients (ROC-AUC 0.858). It is the same method, trained on less data.

## How to reproduce the results

Tested with Python 3.11+. From the repository root:

```bash
pip install -r requirements.txt
python src/03_train_and_evaluate.py
```

This starts from `data/processed/features.csv` (the exact table the models were trained on) and recreates `data/processed/model_comparison.csv`, the benchmark score, and all 10 figures in `figures/`. Every random step uses seed 42, so the numbers match the table above.

### What is in `data/`

| Folder / file | What it is |
|---|---|
| `data/processed/features.csv` | Final feature table: one row per patient, 6 features + label. Starting point for reproducing the results. |
| `data/processed/model_comparison.csv` | Cross-validated scores for every model. |
| `data/processed/stroke_model.pkl`, `feature_scaler.pkl`, `shap_background.csv` | Model files used by the app. |
| `data/processed/tableau_export.csv` | Data behind the Tableau dashboard. |
| `data/raw_sample100/` | A small sample of the raw Synthea output (140 patients, all 13 tables) so you can see what the raw EHR data looks like. |

### Rebuilding from raw data (optional)

The full raw Synthea output (\~23,000 patients) is several GB, too large for GitHub, so `data/raw/` is excluded (see `.gitignore`). To rebuild everything from scratch:

1. Generate patients with Synthea (https://github.com/synthetichealth/synthea) with `exporter.csv.export = true` in `config/synthea.properties`.
2. Put the CSVs in `data/raw/`.
3. Run the **ALL-IN-ONE** cell in `worker.ipynb` (it builds the leakage-free cohort and `features.csv`, then compares the models), then run `python src/03_train_and_evaluate.py`.

A new Synthea run creates different synthetic patients, so numbers from a rebuild will be close to, but not exactly, the table above. For an exact match, use the steps in "How to reproduce the results".

## Running the app

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Limitations



- Built on synthetic data - not validated on real patient records, and not a clinical decision tool.

- Small absolute number of positive cases (120 out of 23,102 patients), meaning PR-AUC estimates carry meaningful variance across cross-validation folds.

- Feature set is limited to condition/medication history; does not include lab values, imaging, or family history, which would likely improve performance.

