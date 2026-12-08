"""
03_train_and_evaluate.py
========================
Reproduces the model comparison, the clinical benchmark and every figure in
the report, starting from the saved feature table (no raw data needed).

Run from the repository root:
    python src/03_train_and_evaluate.py

Input:
    data/processed/features.csv   (23,102 patients, 120 strokes, made by the
                                   all-in-one cell in worker.ipynb)
Output:
    data/processed/model_comparison.csv
    figures/01_class_balance.png ... figures/10_lr_coefficients.png

Every random step uses SEED = 42, so the numbers match the README exactly.

Optional:
    python src/03_train_and_evaluate.py --update-app-model
        Also retrains the model the app uses (stroke_model.pkl,
        feature_scaler.pkl, shap_background.csv) on this same feature table.
"""

import argparse
import os

import matplotlib
matplotlib.use("Agg")  # save figures without needing a display
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (ConfusionMatrixDisplay, average_precision_score,
                             confusion_matrix, precision_recall_curve,
                             roc_auc_score, roc_curve)
from sklearn.model_selection import (StratifiedKFold, cross_val_predict,
                                     cross_validate)
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

SEED = 42
FEATURES_PATH = "data/processed/features.csv"
PROCESSED = "data/processed"
FIG_DIR = "figures"
FEATURES = ["age_at_cutoff", "has_hypertension", "has_afib", "has_diabetes",
            "n_conditions_total", "n_medications_total"]

parser = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--update-app-model", action="store_true",
                    help="also retrain the model files used by the app")
args = parser.parse_args()

if not os.path.exists(FEATURES_PATH):
    raise SystemExit(f"Can't find {FEATURES_PATH}. Run this script from the "
                     "repository root (the folder that contains README.md).")

np.random.seed(SEED)

# ---------------------------------------------------------------------
# 1) LOAD THE FEATURE TABLE
# ---------------------------------------------------------------------
cohort = pd.read_csv(FEATURES_PATH)
X = cohort[FEATURES]
y = cohort["label"]
n_pos = int(y.sum())
print(f"Cohort: {len(cohort):,} patients | {n_pos} strokes "
      f"({y.mean():.2%} positive) | {len(FEATURES)} features")

# ---------------------------------------------------------------------
# 2) MODELS - all evaluated on the SAME stratified 5-fold split
# ---------------------------------------------------------------------
cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
SCORING = {"roc_auc": "roc_auc", "pr_auc": "average_precision",
           "recall": "recall", "precision": "precision", "f1": "f1"}


def evaluate(name, model):
    s = cross_validate(model, X, y, cv=cv, scoring=SCORING)
    row = {"model": name}
    for key in SCORING:
        vals = s[f"test_{key}"]
        row[f"{key}_mean"], row[f"{key}_std"] = vals.mean(), vals.std()
    print(f"{name:<22} ROC-AUC {row['roc_auc_mean']:.3f} ± {row['roc_auc_std']:.3f} | "
          f"PR-AUC {row['pr_auc_mean']:.3f} ± {row['pr_auc_std']:.3f} | "
          f"Recall {row['recall_mean']:.3f}")
    return row


print("\n--- Model comparison (5-fold stratified CV) ---")
results = []

lr = Pipeline([("scale", StandardScaler()),
               ("lr", LogisticRegression(class_weight="balanced", max_iter=1000,
                                         random_state=SEED))])
results.append(evaluate("Logistic Regression", lr))

for k in [5, 15, 25, 51, 101]:
    knn = Pipeline([("scale", StandardScaler()),
                    ("knn", KNeighborsClassifier(n_neighbors=k, weights="distance"))])
    results.append(evaluate(f"K-NN (k={k})", knn))

xgb = XGBClassifier(n_estimators=100, max_depth=3, learning_rate=0.1,
                    scale_pos_weight=(len(y) - n_pos) / n_pos,
                    random_state=SEED, eval_metric="logloss")
results.append(evaluate("XGBoost", xgb))

results = pd.DataFrame(results)
results.to_csv(f"{PROCESSED}/model_comparison.csv", index=False)

# ---------------------------------------------------------------------
# 3) CLINICAL BENCHMARK: simplified CHA2DS2-VASc-style score
#    age 65-74 = +1, age 75+ = +2, hypertension +1, diabetes +1, female +1
# ---------------------------------------------------------------------
age = cohort["age_at_cutoff"]
clinical_score = (np.where(age >= 75, 2, np.where(age >= 65, 1, 0))
                  + cohort["has_hypertension"] + cohort["has_diabetes"]
                  + (cohort["GENDER"] == "F").astype(int))
print(f"{'Simplified CHA2DS2-VASc':<22} ROC-AUC {roc_auc_score(y, clinical_score):.3f}"
      f"         | PR-AUC {average_precision_score(y, clinical_score):.3f}")
print(f"PR-AUC baseline (random guessing) = {y.mean():.3f}")

# ---------------------------------------------------------------------
# 4) FIGURES
# ---------------------------------------------------------------------
os.makedirs(FIG_DIR, exist_ok=True)
sns.set_theme(style="whitegrid")


def save(name):
    plt.tight_layout()
    plt.savefig(f"{FIG_DIR}/{name}.png", dpi=200)
    plt.close("all")


# 1) Class balance
counts = y.value_counts().sort_index()
plt.figure(figsize=(5, 4))
bars = plt.bar(["No stroke (0)", "Stroke (1)"], counts.values, color=["#4C72B0", "#C44E52"])
for b, c in zip(bars, counts.values):
    plt.text(b.get_x() + b.get_width() / 2, c, f"{c:,}\n({c / len(y):.2%})",
             ha="center", va="bottom")
plt.ylabel("Patients")
plt.title("Class balance")
save("01_class_balance")

# 2) Age at cutoff by class
plt.figure(figsize=(6, 4))
sns.histplot(data=cohort, x="age_at_cutoff", hue="label", stat="density",
             common_norm=False, bins=40, element="step")
plt.xlabel("Age at cutoff (years)")
plt.title("Age distribution by class")
save("02_age_by_class")

# 3) Prior conditions by class
flags = ["has_hypertension", "has_afib", "has_diabetes"]
rates = cohort.groupby("label")[flags].mean().T * 100
rates.columns = ["No stroke", "Stroke"]
rates.plot(kind="bar", figsize=(6, 4), color=["#4C72B0", "#C44E52"], rot=0)
plt.ylabel("% of patients")
plt.title("Prior conditions by class")
save("03_condition_rates")

# 4) Count features by class
fig, axes = plt.subplots(1, 2, figsize=(9, 4))
for ax, col in zip(axes, ["n_conditions_total", "n_medications_total"]):
    sns.boxplot(data=cohort, x="label", y=col, ax=ax, showfliers=False)
    ax.set_yscale("symlog")
    ax.set_ylim(bottom=0)
    ax.set_xticks([0, 1], ["No stroke", "Stroke"])
    ax.set_xlabel("")
    ax.set_title(col)
save("04_count_features_by_class")

# 5) Correlation heatmap
plt.figure(figsize=(6, 5))
sns.heatmap(cohort[FEATURES + ["label"]].corr(), annot=True, fmt=".2f",
            cmap="coolwarm", vmin=-1, vmax=1)
plt.title("Feature correlation")
save("05_correlation_heatmap")

# 6) K-NN: effect of k
knn_rows = results[results["model"].str.startswith("K-NN")].copy()
knn_rows["k"] = knn_rows["model"].str.extract(r"k=(\d+)", expand=False).astype(int)
plt.figure(figsize=(6, 4))
plt.errorbar(knn_rows["k"], knn_rows["roc_auc_mean"], yerr=knn_rows["roc_auc_std"],
             marker="o", capsize=4)
plt.xlabel("k (number of neighbors)")
plt.ylabel("ROC-AUC (5-fold CV)")
plt.title("K-NN: ROC-AUC vs k")
save("06_knn_k_vs_auc")

# Out-of-fold probabilities: every patient is scored by a model that never saw them
best_k = int(knn_rows.sort_values("roc_auc_mean").iloc[-1]["k"])
best_knn = Pipeline([("scale", StandardScaler()),
                     ("knn", KNeighborsClassifier(n_neighbors=best_k, weights="distance"))])
models = {"Logistic Regression": lr, f"K-NN (k={best_k})": best_knn, "XGBoost": xgb}
oof = {name: cross_val_predict(m, X, y, cv=cv, method="predict_proba")[:, 1]
       for name, m in models.items()}

# 7) ROC curves
plt.figure(figsize=(5.5, 5))
for name, p in oof.items():
    fpr, tpr, _ = roc_curve(y, p)
    plt.plot(fpr, tpr, label=f"{name} (AUC {roc_auc_score(y, p):.3f})")
plt.plot([0, 1], [0, 1], "k--", label="Random (0.500)")
plt.xlabel("False positive rate")
plt.ylabel("True positive rate (recall)")
plt.title("ROC curves (out-of-fold)")
plt.legend()
save("07_roc_curves")

# 8) Precision-recall curves
plt.figure(figsize=(5.5, 5))
for name, p in oof.items():
    prec, rec, _ = precision_recall_curve(y, p)
    plt.plot(rec, prec, label=f"{name} (AP {average_precision_score(y, p):.3f})")
plt.axhline(y.mean(), color="k", linestyle="--", label=f"Random ({y.mean():.3f})")
plt.xlabel("Recall")
plt.ylabel("Precision")
plt.title("Precision-recall curves (out-of-fold)")
plt.legend()
save("08_pr_curves")

# 9) Confusion matrices at the default 0.5 threshold
fig, axes = plt.subplots(1, 3, figsize=(13, 4))
for ax, (name, p) in zip(axes, oof.items()):
    cm = confusion_matrix(y, (p >= 0.5).astype(int))
    ConfusionMatrixDisplay(cm, display_labels=["No stroke", "Stroke"]).plot(
        ax=ax, colorbar=False, values_format=",")
    ax.set_title(name)
save("09_confusion_matrices")

# 10) Logistic regression coefficients on standardized features
lr.fit(X, y)
coefs = pd.Series(lr.named_steps["lr"].coef_[0], index=FEATURES).sort_values()
plt.figure(figsize=(6, 4))
coefs.plot(kind="barh", color=["#C44E52" if c > 0 else "#4C72B0" for c in coefs])
plt.axvline(0, color="k", linewidth=0.8)
plt.xlabel("Coefficient (standardized features)")
plt.title("Logistic regression: feature effects")
save("10_lr_coefficients")
print("\nStandardized LR coefficients:\n", coefs.round(3).to_string())

print(f"\nSaved {PROCESSED}/model_comparison.csv and 10 figures to {FIG_DIR}/")

# ---------------------------------------------------------------------
# 5) OPTIONAL: retrain the model the app uses on this same data
# ---------------------------------------------------------------------
if args.update_app_model:
    import joblib

    scaler = StandardScaler().fit(X)
    X_scaled = pd.DataFrame(scaler.transform(X), columns=FEATURES)
    app_model = LogisticRegression(class_weight="balanced", max_iter=1000,
                                   random_state=SEED).fit(X_scaled, y)
    joblib.dump(app_model, f"{PROCESSED}/stroke_model.pkl")
    joblib.dump(scaler, f"{PROCESSED}/feature_scaler.pkl")
    X_scaled.sample(n=min(200, len(X_scaled)), random_state=SEED).to_csv(
        f"{PROCESSED}/shap_background.csv", index=False)
    print("Updated the app model: stroke_model.pkl, feature_scaler.pkl, shap_background.csv")
