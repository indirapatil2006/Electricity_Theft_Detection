"""
Holiday clues for the SGCC data. Two calendars are available: "china" and "india".

Idea: during a big holiday many customers use less electricity for an honest reason.
If a customer's holiday drop is similar to the typical customer's drop, that is normal.
If it is very different, that can be a useful clue. No theft labels are used.

The SGCC data (Jan 2014 - Oct 2016) comes from China, so the Chinese calendar is the one
that can really match its customers. The Indian calendar is included so the same code can
be used on Indian utility data later, and so we can test it here as a control.
"""
import numpy as np
import pandas as pd

EPS = 1e-6

# (festival dates, days before the festival day, days after it) that count as "holiday period"
CALENDARS = {
    "china": (["2014-01-31", "2015-02-19", "2016-02-08"], 3, 10),            # Spring Festival
    "india": (["2014-03-17", "2015-03-06", "2016-03-24",                      # Holi
               "2014-10-23", "2015-11-11", "2016-10-30"], 1, 3),              # Diwali
}


def holiday_clues(v, dates, calendar="china"):
    """v = cleaned usage table (customers x days), dates = the matching calendar dates."""
    festivals, before, after = CALENDARS[calendar]
    day = np.asarray((dates - dates[0]).days)
    median = np.median(v, axis=1) + EPS
    low = v < 0.5 * median[:, None]                 # a "low day" = under half the normal level
    in_holiday = np.zeros(len(day), dtype=bool)
    ratios = []
    for festival in festivals:
        rel = day - (pd.Timestamp(festival) - dates[0]).days   # days since the festival day
        holiday = (rel >= -before) & (rel <= after)
        normal = ((rel >= -35) & (rel <= -10)) | ((rel >= 25) & (rel <= 50))  # ordinary weeks around it
        if holiday.sum() == 0 or normal.sum() == 0:
            continue
        in_holiday |= holiday
        ratios.append(v[:, holiday].mean(axis=1) / (v[:, normal].mean(axis=1) + EPS))
    if not ratios:
        return pd.DataFrame(index=range(len(v)))
    R = np.vstack(ratios).T                         # one column per festival
    avg = R.mean(axis=1)
    p = calendar + "_"
    return pd.DataFrame({
        p + "holiday_ratio_mean": avg,
        p + "holiday_ratio_min": R.min(axis=1),
        p + "holiday_vs_typical": avg / (np.median(avg) + EPS),
        p + "holiday_low_day_share": low[:, in_holiday].mean(axis=1),
        p + "nonholiday_low_day_share": low[:, ~in_holiday].mean(axis=1),
    })
