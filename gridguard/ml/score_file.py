"""Score a file from the command line:   python -m gridguard.ml.score_file path/to/file.csv [--out scores.csv]"""
import sys

from .analyze import analyze
from .ingest import UploadError, read_table
from .predictor import ModelNotReady, Predictor


def main(argv):
    if not argv:
        print("Usage: python -m gridguard.ml.score_file FILE [--out scores.csv]")
        return 2
    path = argv[0]
    try:
        predictor = Predictor()
        result = analyze(read_table(path, path), predictor)
    except (UploadError, ModelNotReady) as problem:
        print("Problem:", problem)
        return 1
    for e in result.report.errors:
        print("ERROR:  ", e)
    for w in result.report.warnings:
        print("WARNING:", w)
    if result.table is None:
        return 1
    t = result.table
    print(f"\nScored {len(t):,} customers. Suspicious (score >= {predictor.cutoff:.3f}): {int(t.is_suspicious.sum()):,}")
    print(t.head(10).to_string(index=False))
    if result.metrics_unseen or result.metrics:
        m = result.metrics_unseen or result.metrics
        which = "unseen customers" if result.metrics_unseen else "all customers in the file"
        print(f"\nBenchmark metrics on {which}: PR-AUC {m['pr_auc']:.3f}, precision {m['precision']:.3f}, "
              f"recall {m['recall']:.3f}, F1 {m['f1']:.3f}")
    if "--out" in argv:
        out = argv[argv.index("--out") + 1]
        t.to_csv(out, index=False)
        print("Saved", out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
