"""Settings that decide who may register and how strict logins are."""

# Only these e-mail domains can be given an account. (An administrator must still create the
# account - the domain check alone never lets anyone in.)
APPROVED_EMAIL_DOMAINS = ("gridguard.demo", "electricityboard.in")

MIN_PASSWORD_LENGTH = 10
MAX_FAILED_LOGINS = 5      # wrong passwords allowed ...
LOCKOUT_SECONDS = 300      # ... within this many seconds, then a short wait is forced
