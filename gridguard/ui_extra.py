"""Status badges and the customer timeline, plus the extra styling they need."""
import html

from .inspections import OUTCOMES, STATUS_LABELS

TONE = {"not_inspected": "muted", "pending": "warn", "assigned": "info", "in_progress": "info",
        "completed": "good", "cancelled": "muted", "reinspection_required": "bad"}
OUTCOME_TONE = {"theft_confirmed": "bad", "no_theft_found": "good", "inconclusive": "warn",
                "further_investigation": "warn"}
EVENT_LABELS = {"assigned": "Assigned", "reassigned": "Reassigned", "started": "Inspection started",
                "completed": "Inspection completed", "cancelled": "Inspection cancelled",
                "reinspection_requested": "Re-inspection requested", "reinspection_approved": "Re-inspection approved",
                "reinspection_rejected": "Re-inspection rejected", "reinspection_assigned": "Re-inspection assigned"}

EXTRA_CSS = """
.stApp .gg-badge { display: inline-block; padding: 1px 8px; border-radius: 4px; font-size: .8rem; font-weight: 600;
    border: 1px solid color-mix(in srgb, currentColor 45%, transparent); margin-right: 6px; }
.stApp .gg-badge.good { color: var(--good) !important; background: color-mix(in srgb, var(--good) 12%, transparent); }
.stApp .gg-badge.warn { color: var(--warn) !important; background: color-mix(in srgb, var(--signal) 18%, transparent); }
.stApp .gg-badge.bad { color: var(--bad) !important; background: color-mix(in srgb, var(--bad) 12%, transparent); }
.stApp .gg-badge.info { color: var(--primary) !important; background: color-mix(in srgb, var(--primary) 12%, transparent); }
.stApp .gg-badge.muted { color: var(--muted) !important; background: var(--surface2); }
.stApp .gg-timeline { border-left: 2px solid var(--border); margin: 6px 0 6px 8px; padding-left: 18px; }
.stApp .gg-event { position: relative; padding: 0 0 14px 0; }
.stApp .gg-event::before { content: ""; position: absolute; left: -25px; top: 5px; width: 10px; height: 10px; border-radius: 50%;
    background: var(--primary); border: 2px solid var(--bg); }
.stApp .gg-event-title { font-weight: 700; color: var(--text) !important; }
.stApp .gg-event-meta { color: var(--muted) !important; font-size: .8rem; }
.stApp .gg-event-text { color: var(--text) !important; font-size: .9rem; margin-top: 2px; white-space: pre-wrap; }
.stApp .gg-warnbox { background: var(--surface); border: 1px solid var(--border); border-left: 3px solid var(--bad);
    border-radius: 6px; padding: 10px 14px; font-size: .92rem; }
"""


def badge(text, tone="muted"):
    return f'<span class="gg-badge {tone}">{html.escape(str(text))}</span>'


def status_badge(status):
    return badge(STATUS_LABELS.get(status, status), TONE.get(status, "muted"))


def outcome_badge(outcome):
    return badge(OUTCOMES.get(outcome, outcome), OUTCOME_TONE.get(outcome, "muted")) if outcome else ""


def timeline_html(events):
    if not events:
        return '<div class="gg-event-meta">Nothing has happened for this customer yet.</div>'
    out = []
    for e in events:
        title = EVENT_LABELS.get(e["event_type"], e["event_type"].replace("_", " ").capitalize())
        who = f" · {html.escape(e['actor'])}" if e.get("actor") else ""
        ref = f" · inspection #{e['inspection_id']}" if e.get("inspection_id") else ""
        text = f'<div class="gg-event-text">{html.escape(e["details"])}</div>' if e.get("details") else ""
        out.append(f'<div class="gg-event"><div class="gg-event-title">{html.escape(title)}</div>'
                   f'<div class="gg-event-meta">{html.escape(e["at"])}{who}{ref}</div>{text}</div>')
    return '<div class="gg-timeline">' + "".join(out) + "</div>"


def inspected_banner(con, emp, customer_pk=None, external_id=None):
    """A red note at the top of a customer when an officer has inspected them before."""
    import streamlit as st
    from .inspections import previous_inspections
    past = previous_inspections(con, emp, customer_pk=customer_pk, external_id=external_id)
    if not past:
        return
    last = past[0]
    when = (last["completed_at"] or "")[:10]
    who = f" by {html.escape(last['officer'])}" if last["officer"] else ""
    remarks = f"<br>Officer's remarks: {html.escape(last['remarks'])}" if last["remarks"] else ""
    times = "once" if len(past) == 1 else f"{len(past)} times"
    st.markdown(f'<div class="gg-warnbox"><b>Previously inspected {times}.</b> Most recent: inspection '
                f'#{last["inspection_id"]} on {when}{who}: <b>{html.escape(OUTCOMES.get(last["outcome"], str(last["outcome"])))}</b>.'
                f'{remarks}</div>', unsafe_allow_html=True)


BENCHMARK_KEY = "benchmark"


def dataset_picker(con, key, benchmark_label, default="benchmark"):
    """A dataset drop-down. Returns {'kind': 'benchmark'} or {'kind': 'dataset', ...the dataset and its latest analysis}.
    If the dataset chosen earlier was removed, the SGCC benchmark is shown instead and the person is told."""
    import streamlit as st
    from . import datasets
    rows = {f"ds{r['dataset_id']}": r for r in datasets.active_datasets(con)}
    labels = {k: f"{r['name']} · {r['n_customers']:,} customers · analysed {str(r['run_at'])[:10]}" for k, r in rows.items()}
    options = ({BENCHMARK_KEY: benchmark_label} | labels) if default == "benchmark" else (labels | {BENCHMARK_KEY: benchmark_label})
    if st.session_state.get(key) not in (None, *options):
        st.session_state[key] = BENCHMARK_KEY
        st.info("The dataset you had selected was removed, so the SGCC benchmark is shown instead.")
    choice = st.selectbox("Dataset", list(options), format_func=options.get, key=key,
                          help="Choose which data this page shows. The SGCC benchmark is always available.")
    return {"kind": "benchmark"} if choice == BENCHMARK_KEY else {"kind": "dataset", **rows[choice]}


# ----------------------------------------------------------------- one-time messages that survive a redraw
def flash(message, kind="success"):
    import streamlit as st
    st.session_state["_flash"] = (kind, message)


def show_flash():
    import streamlit as st
    item = st.session_state.pop("_flash", None)
    if item:
        {"success": st.success, "warning": st.warning, "error": st.error}.get(item[0], st.info)(item[1])


def run_action(fn, *args, done="Done."):
    """Run a service action; show a plain message for any rule that stops it. Returns True on success."""
    import streamlit as st
    from .inspections import ActiveInspectionExists, InspectionError
    try:
        fn(*args)
    except ActiveInspectionExists as stop:
        st.warning(str(stop))
    except InspectionError as stop:
        st.error(str(stop))
    except PermissionError as stop:
        st.error(str(stop))
    else:
        flash(done)
        st.rerun()
    return False
