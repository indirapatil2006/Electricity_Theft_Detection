# Electricity Theft Detection: Suspicious Consumption Screening

A machine learning prototype that ranks electricity customers from most to least suspicious, so inspectors can visit the highest-risk ones first. It targets commercial establishments (shops, supermarkets, hotels, malls) and is validated on a public benchmark dataset.

> **Important:** A high score means "suspicious consumption pattern", not proof of theft. Results below come from a public benchmark (SGCC, China), not from Indian commercial customers.

---

## What this project does

1. Downloads and cleans a public, labelled electricity theft dataset (SGCC).
2. Turns each customer's daily usage history into 46 numeric clues (features).
3. Trains and compares four models: Logistic Regression, Random Forest, XGBoost and Isolation Forest.
4. Evaluates them on customers the models never saw during training.
5. Shows a ranked inspection list in a Streamlit dashboard.

## Results (SGCC benchmark, 12,711 unseen test customers)

About 8.5% of customers are thieves, so a model with no skill scores a PR-AUC of about 0.085.

| Model | PR-AUC | ROC-AUC |
|---|---|---|
| XGBoost (main model) | 0.362 | 0.801 |
| Random Forest | 0.341 | 0.776 |
| Logistic Regression (baseline) | 0.248 | 0.741 |
| Isolation Forest (no labels) | 0.089 | 0.548 |

If inspectors can visit only the riskiest 10% of customers, XGBoost finds about 43% of the thieves, and about 37% of the flagged customers are real thieves. That is roughly 4 times better than picking at random.

Note: F1 and precision/recall depend on a single cutoff and vary by about ±0.02 between runs and machines. PR-AUC and ROC-AUC are more stable, so they are used to compare models.

## Project structure

```
Electricity_Theft_Detection/
├── dashboard/
│   ├── app.py              # old rule-based dashboard (10-day demo data)
│   └── app_sgcc.py         # main dashboard (SGCC scores)
├── dataset/
│   └── sgcc/               # created by prepare_sgcc.py (not uploaded to Git)
├── src/
│   ├── main.py                       # original rule-based baseline
│   ├── prepare_sgcc.py               # downloads and joins the SGCC dataset
│   ├── sgcc_features.py              # builds the 46 clues per customer
│   ├── sgcc_train.py                 # first comparison (19 clues)
│   ├── sgcc_train_v2.py              # improved comparison (46 clues)
│   ├── sgcc_feature_experiments.py   # tests which clue groups help
│   └── sgcc_export.py                # trains XGBoost and saves scores
├── requirements.txt
└── README.md
```

## How to run

Requires Python 3 (developed on Python 3.14) and about 1 GB of free disk space.

```powershell
# 1. Create and activate a virtual environment (Windows PowerShell)
python -m venv venv
.\venv\Scripts\Activate.ps1

# 2. Install libraries
pip install -r requirements.txt

# 3. Download and prepare the dataset (about 52 MB download)
python src/prepare_sgcc.py

# 4. Compare the four models
python src/sgcc_train_v2.py

# 5. Create scores for the dashboard
python src/sgcc_export.py

# 6. Start the dashboard
streamlit run dashboard/app_sgcc.py
```

Run all commands from the project root folder.

## Dashboard

- **Ranked inspection list:** customers sorted by suspicion score, with a slider for how many you can afford to inspect.
- **Customer detail:** weekly usage against the customer's own normal level, plus the clues that raised the score.
- **Comparison chart:** the model against random picking.
- **Model comparison table and About page:** results and limits.

By default the dashboard shows only customers the model never saw in training. If you include training customers, precision looks far higher (about 88%) because the model has memorised them. That number is misleading and is shown only to demonstrate why test data must stay unseen.

The "SGCC label" column exists only to show accuracy. A real inspector would not know it.

## Dataset

**SGCC (State Grid Corporation of China):** real daily electricity consumption of 42,372 customers over 1,035 days (January 2014 to October 2016), with about 3,615 customers identified as thieves. About 25% of readings are missing.

If you use this dataset, cite: Z. Zheng, Y. Yang, X. Niu, H.-N. Dai, Y. Zhou, "Wide and Deep Convolutional Neural Networks for Electricity-Theft Detection to Secure Smart Grids", IEEE Transactions on Industrial Informatics, vol. 14, no. 4, pp. 1606-1615, 2018.

## Method summary

- **Cleaning:** date columns are sorted into calendar order, missing days are filled by interpolation, extreme spikes are capped, and customers with no usable readings are dropped.
- **Clues (46):** overall level, how steady usage is, recent drop versus the customer's own normal, monthly and weekly patterns, streaks of zero usage, comparison with typical customers, and weekday patterns.
- **Splitting:** customers are split into train, validation and test sets, so test customers are never seen during training. The cutoff for each model is tuned on the validation set only.
- **Metrics:** PR-AUC and ROC-AUC as the main scores. Accuracy is not used, because theft is rare and accuracy looks high even for a useless model.

## Limitations

- **Not Indian, not confirmed commercial.** SGCC comes from China, and its customer types (homes, shops, factories) are not documented. Results do not automatically carry over to Indian commercial customers.
- **No Indian theft labels.** I found no public Indian dataset with confirmed theft labels. Utilities keep such records private. This is the main research gap.
- **A flag is not proof.** The model finds unusual patterns. Closed days, holidays, shop renovations or genuine business changes can look like theft, so every flag needs a human inspection.
- **Modest accuracy.** The best models are far from perfect. Most flagged customers are false alarms and many thieves are missed.
- **Isolation Forest performed poorly.** It works without labels, but here it was barely better than guessing.
- **Unstable single-cutoff metrics.** The validation set has only about 500 thieves, so F1 varies from run to run.
- **Missing-reading clue left off.** The share of missing readings raises scores, but it may reflect how the dataset was assembled rather than theft, so it is disabled by default.
- **No calendar features.** Holidays and closed days are not modelled.

## Future work

- Obtain anonymised data from an Indian electricity utility, ideally with customer-type information.
- Compare each customer only with peers of the same type (supermarkets with supermarkets).
- Add holiday and closed-day features to reduce false alarms.
- Try deeper models (CNN, LSTM) and compare their cost and explainability.
- Add a search box and full customer list to the dashboard.

## Author

Indira Patil
