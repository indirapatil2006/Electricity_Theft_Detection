"""Run once:  python -m gridguard.ml.make_reference"""
from .reference import REFERENCE_PATH, build_reference

r = build_reference()
print(f"Saved {REFERENCE_PATH()}")
print(f"{r['n_customers']} customers, {r['n_days']} days from {r['start_date']}, "
      f"{r['n_weeks']} weeks, {len(r['train_ids'])} training customers remembered.")
