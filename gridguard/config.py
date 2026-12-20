"""Settings that decide who may register, how strict logins are, and where the model files live."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Only these e-mail domains can be given an account. (An administrator must still create the
# account - the domain check alone never lets anyone in.)
APPROVED_EMAIL_DOMAINS = ("gridguard.demo", "electricityboard.in")

MIN_PASSWORD_LENGTH = 10
MAX_FAILED_LOGINS = 5      # wrong passwords allowed ...
LOCKOUT_SECONDS = 300      # ... within this many seconds, then a short wait is forced

# Model files. They can be pointed elsewhere with environment variables (used for testing).
MODELS_DIR = Path(os.environ.get("GRIDGUARD_MODELS") or ROOT / "models")
SRC_DIR = Path(os.environ.get("GRIDGUARD_SRC") or ROOT / "src")        # your original feature code
SGCC_CSV = Path(os.environ.get("GRIDGUARD_SGCC_CSV") or ROOT / "dataset" / "sgcc" / "data.csv")
MAX_UPLOAD_MB = 250
