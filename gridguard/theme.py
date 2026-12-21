"""Colours and styling for the light and dark themes.

Streamlit normally follows the computer's own light/dark setting for its text. That clashed with our
page colours (light text on a light page). So this file forces EVERY piece of text to use our colours,
and .streamlit/config.toml sets Streamlit's own base to light so the two agree.
Every colour pair below was checked for readable contrast (at least 4.5 to 1 for normal text).
"""
import streamlit as st

from .ui_extra import EXTRA_CSS

PALETTE = {
    # Mineral-grey ground, steel-blue ink. "signal" (amber) is kept for one meaning only: flagged by the model.
    "light": dict(bg="#EBEDEC", surface="#F8F9F8", surface2="#E2E6E5", text="#1A2630", muted="#505F6B",
                  border="#C9D0D3", primary="#1F4E79", on_primary="#FFFFFF", navy="#14212B",
                  good="#2B7A4B", warn="#9A5F00", bad="#B3261E", signal="#D79A00",
                  side="#14212B", side_text="#E4EAEE", shadow="rgba(20,33,43,0.10)"),
    "dark": dict(bg="#10181F", surface="#17222B", surface2="#1E2C37", text="#E3E9ED", muted="#9DAEBA",
                 border="#2C3D4A", primary="#7DB0E3", on_primary="#0B1620", navy="#10181F",
                 good="#5FC08A", warn="#F0B33A", bad="#F28B82", signal="#F0B33A",
                 side="#0C141B", side_text="#E4EAEE", shadow="rgba(0,0,0,0.40)"),
}


def colours(theme):
    return PALETTE.get(theme, PALETTE["light"])


def _css(theme):
    c = colours(theme)
    variables = "".join(f"--{k.replace('_', '-')}:{v};" for k, v in c.items())
    return f"""
@import url('https://fonts.googleapis.com/css2?family=Barlow+Semi+Condensed:wght@500;600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap');
:root {{ {variables} --font-body: "IBM Plex Sans", "Segoe UI", system-ui, sans-serif;
    --font-display: "Barlow Semi Condensed", "Arial Narrow", "Segoe UI", sans-serif; --r: 6px; color-scheme: {'dark' if theme == 'dark' else 'light'}; }}
html, body, .stApp, .stApp [data-testid="stAppViewContainer"], .stApp [data-testid="stMain"] {{
    background: var(--bg) !important; }}
.stApp [data-testid="stHeader"] {{ background: transparent !important; }}
.block-container {{ padding-top: 1.4rem; max-width: 1240px; }}

/* ---- type: one condensed face for headings and numbers, one plain face for reading ---- */
.stApp {{ font-family: var(--font-body) !important; }}
.stApp :is(p, li, label, td, th, input, textarea, button, [data-testid="stMarkdownContainer"]) {{ font-family: var(--font-body); }}
.stApp :is(h1, h2, h3, h4) {{ font-family: var(--font-display) !important; font-weight: 600 !important; letter-spacing: 0 !important; }}
.stApp h3 {{ font-size: 1.9rem !important; padding-bottom: .25rem !important; }}
.stApp h4 {{ font-size: 1.35rem !important; }}
.stApp :is(button, input, textarea, [role="tab"], [data-baseweb="select"]):focus-visible {{ outline: 2px solid var(--primary) !important; outline-offset: 2px; }}

/* ---- all text on the page uses our colour (this is what makes everything readable) ---- */
.stApp, .stApp :is(p, span, label, li, small, strong, em, a, h1, h2, h3, h4, h5, h6, legend, summary) {{
    color: var(--text) !important; }}
.stApp [data-testid="stHeader"] *, .stApp [data-testid="stToolbar"] * {{ color: var(--text) !important; }}
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] * {{ color: var(--muted) !important; }}
.stApp ::placeholder {{ color: var(--muted) !important; opacity: 1; }}
.stApp hr {{ border-color: var(--border) !important; }}

/* ---- sidebar: always dark navy with light text, in both themes ---- */
.stApp [data-testid="stSidebar"], .stApp [data-testid="stSidebar"] > div {{
    background: var(--side) !important; border-right: 1px solid var(--border); }}
.stApp [data-testid="stSidebar"] :is(p, span, label, li, small, strong, a, div, h1, h2, h3) {{
    color: var(--side-text) !important; }}
.stApp [data-testid="stSidebar"] [data-testid="stCaptionContainer"], .stApp [data-testid="stSidebar"] [data-testid="stCaptionContainer"] * {{
    color: #9FB2D3 !important; }}
.stApp [data-testid="stSidebarNavLink"] {{ border-radius: 4px; }}
.stApp [data-testid="stSidebarNavLink"]:hover {{ background: rgba(255,255,255,0.05) !important; }}
.stApp [data-testid="stSidebarNavLink"][aria-current="page"] {{ background: rgba(255,255,255,0.07) !important; font-weight: 600;
    box-shadow: inset 3px 0 0 var(--signal); }}
.stApp [data-testid="stSidebar"] hr {{ border-color: rgba(255,255,255,0.15) !important; }}

/* ---- inputs, buttons, pop-ups, alerts ---- */
/* Streamlit 1.67 no longer uses BaseWeb, so we target its real test ids. Every box gets our surface colour. */
.stApp [data-testid="stTextInputRootElement"], .stApp [data-testid="stNumberInputContainer"],
.stApp [data-testid="stDateInputField"], .stApp [data-testid="stFileUploaderDropzone"],
.stApp [data-testid="stSelectbox"] div:has(> input), .stApp [data-testid="stMultiSelect"] div:has(> input),
.stApp [data-baseweb="input"], .stApp [data-baseweb="base-input"], .stApp [data-baseweb="select"] > div, .stApp [data-baseweb="textarea"] {{
    background: var(--surface2) !important; border: 1px solid var(--border) !important; border-radius: 6px !important; }}
.stApp [data-testid="stTextInputRootElement"]:focus-within, .stApp [data-testid="stNumberInputContainer"]:focus-within,
.stApp [data-testid="stDateInputField"]:focus-within, .stApp [data-testid="stSelectbox"] div:has(> input:focus) {{
    border-color: var(--primary) !important; box-shadow: none; }}
.stApp input, .stApp textarea {{ color: var(--text) !important; -webkit-text-fill-color: var(--text) !important; background: transparent !important; }}
.stApp [data-testid="stDateInputField"] *, .stApp [data-testid="stFileUploaderDropzone"] *,
.stApp [data-testid="stNumberInputContainer"] * {{ color: var(--text) !important; }}
.stApp [data-testid="stFileUploaderDropzone"] button {{ background: var(--surface) !important; border: 1px solid var(--border) !important; }}
.stApp [data-testid="stFileUploaderDropzoneInstructions"] * {{ color: var(--muted) !important; }}
.stApp [data-testid="stNumberInputStepDown"], .stApp [data-testid="stNumberInputStepUp"] {{ background: var(--surface) !important; }}
/* drop-down lists and the calendar pop-up are drawn outside the page, so no .stApp in front */
[data-testid="stSelectboxVirtualDropdown"], [data-testid="stMultiSelectDropdown"], [data-testid="stDateInputCalendar"],
[data-testid="stDateInputQuickSelectPopover"], [role="listbox"] {{
    background: var(--surface) !important; border: 1px solid var(--border) !important; border-radius: 8px !important; }}
[data-testid="stSelectboxVirtualDropdown"] *, [data-testid="stMultiSelectDropdown"] *, [data-testid="stDateInputCalendar"] *,
[data-testid="stDateInputQuickSelectPopover"] *, [role="listbox"] *, [role="option"] {{ color: var(--text) !important; }}
[role="option"]:hover, [role="option"][aria-selected="true"], [role="option"][data-focused="true"] {{ background: var(--surface2) !important; }}
.stApp [data-testid="stSliderThumbValue"] {{ color: var(--primary) !important; font-weight: 700; }}
.stApp [data-testid="stSliderTickBar"] * {{ color: var(--muted) !important; }}
.stApp [data-testid^="stBaseButton"], .stApp [data-testid="stPopoverButton"] {{
    background: var(--surface) !important; border: 1px solid var(--border) !important; border-radius: 6px !important;
    transition: border-color .15s ease, box-shadow .15s ease; }}
.stApp [data-testid^="stBaseButton"], .stApp [data-testid^="stBaseButton"] *,
.stApp [data-testid="stPopoverButton"], .stApp [data-testid="stPopoverButton"] * {{ color: var(--text) !important; }}
.stApp [data-testid^="stBaseButton"]:hover, .stApp [data-testid="stPopoverButton"]:hover {{
    border-color: var(--primary) !important; box-shadow: 0 2px 10px var(--shadow); }}
.stApp [data-testid="stBaseButton-primary"], .stApp [data-testid$="FormSubmit"] {{
    background: var(--primary) !important; border-color: var(--primary) !important; }}
.stApp [data-testid="stBaseButton-primary"], .stApp [data-testid="stBaseButton-primary"] *,
.stApp [data-testid$="FormSubmit"], .stApp [data-testid$="FormSubmit"] * {{ color: var(--on-primary) !important; font-weight: 700; }}
.stApp [data-testid="stSidebar"] [data-testid^="stBaseButton"] {{ background: transparent !important; border: 1px solid rgba(255,255,255,0.3) !important; }}
.stApp [data-testid="stSidebar"] [data-testid^="stBaseButton"], .stApp [data-testid="stSidebar"] [data-testid^="stBaseButton"] * {{ color: var(--side-text) !important; }}
.stApp [data-testid="stSidebar"] [data-testid^="stBaseButton"]:hover {{ border-color: #7FB0FF !important; }}
.stApp [data-testid="stAppDeployButton"] {{ display: none !important; }}
.stApp [data-testid="stCheckbox"] label {{ gap: .5rem; }}
.stApp [data-testid="stPopoverBody"], .stApp [data-baseweb="popover"] > div {{
    background: var(--surface) !important; border: 1px solid var(--border); border-radius: 8px; }}
.stApp [data-testid="stAlert"] {{ background: var(--surface2) !important; border: 1px solid var(--border); border-radius: 8px; }}
.stApp [data-testid="stForm"] {{ border: 1px solid var(--border); border-radius: 8px; background: var(--surface); }}

/* ---- our own pieces ---- */
.stApp .gg-brand {{ font-family: var(--font-display); font-weight: 700; font-size: 1.55rem; color: var(--text) !important; line-height: 1.1; }}
.stApp .gg-brand::before {{ content: ""; display: inline-block; width: 6px; height: 1.05em; background: var(--signal); margin-right: 9px;
    vertical-align: -.14em; border-radius: 1px; }}
.stApp .gg-brand span {{ color: var(--muted) !important; font-weight: 500; }}
/* the readout: one panel, hairline dividers, condensed numerals (replaces a row of separate cards) */
.stApp .gg-readout {{ display: grid; grid-template-columns: repeat(var(--n, 4), 1fr); gap: 1px; background: var(--border);
    border: 1px solid var(--border); border-radius: var(--r); overflow: hidden; margin: 2px 0 10px 0; }}
.stApp .gg-cell {{ background: var(--surface); padding: 14px 18px 13px 18px; border-left: 3px solid transparent; }}
.stApp .gg-cell.warn {{ border-left-color: var(--signal); }}
.stApp .gg-cell.bad {{ border-left-color: var(--bad); }}
.stApp .gg-cap {{ color: var(--muted) !important; font-size: .88rem; font-weight: 500; }}
.stApp .gg-num {{ color: var(--text) !important; font-family: var(--font-display); font-size: 2.4rem; font-weight: 600; line-height: 1.12;
    font-variant-numeric: tabular-nums; }}
.stApp .gg-hint {{ color: var(--muted) !important; font-size: .8rem; }}
.stApp .gg-section {{ color: var(--text) !important; font-family: var(--font-display); font-size: 1.3rem; font-weight: 600; margin: 10px 0 6px 0; }}
.stApp .gg-card {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--r); padding: 0; }}
.stApp .gg-empty {{ background: var(--surface); border: 1px dashed var(--border); border-radius: var(--r); padding: 26px 18px; text-align: center; }}
.stApp .gg-empty svg {{ stroke: var(--muted); margin-bottom: 8px; }}
.stApp .gg-empty-title {{ color: var(--text) !important; font-weight: 600; }}
.stApp .gg-empty-text {{ color: var(--muted) !important; font-size: .88rem; max-width: 420px; margin: 4px auto 0 auto; }}
.stApp .gg-scroll {{ overflow: auto; scrollbar-width: thin; scrollbar-color: var(--border) var(--surface2); }}
.stApp .gg-scroll::-webkit-scrollbar {{ width: 10px; height: 10px; }}
.stApp .gg-scroll::-webkit-scrollbar-track {{ background: var(--surface2); }}
.stApp .gg-scroll::-webkit-scrollbar-thumb {{ background: var(--border); border-radius: 6px; border: 2px solid var(--surface2); }}
.stApp .gg-table {{ width: 100%; border-collapse: separate; border-spacing: 0; font-size: .9rem; font-variant-numeric: tabular-nums; }}
.stApp .gg-table th {{ position: sticky; top: 0; z-index: 2; background: var(--surface2); text-align: left; color: var(--muted) !important;
    font-weight: 600; font-size: .82rem; padding: 9px 14px; border-bottom: 1px solid var(--border); white-space: nowrap; }}
.stApp .gg-table td {{ color: var(--text) !important; padding: 9px 14px; border-bottom: 1px solid var(--border); }}
.stApp .gg-table tr:last-child td {{ border-bottom: none; }}
.stApp .gg-table tr:hover td {{ background: var(--surface2); }}
.stApp .gg-note {{ background: var(--surface); border: 1px solid var(--border); border-left: 3px solid var(--signal);
    border-radius: var(--r); padding: 10px 14px; color: var(--text) !important; font-size: .9rem; }}
/* sign-in screen */
.stApp .gg-login-mark {{ width: 44px; height: 4px; background: var(--signal); margin: 40px 0 18px 0; }}
.stApp .gg-login-name {{ font-family: var(--font-display); font-weight: 700; font-size: 2.6rem; line-height: 1.05; }}
.stApp .gg-login-line {{ color: var(--muted) !important; margin: 8px 0 22px 0; max-width: 34ch; }}
@media (max-width: 768px) {{ .stApp .gg-readout {{ grid-template-columns: repeat(2, 1fr); }} .stApp .gg-num {{ font-size: 1.9rem; }}
    .block-container {{ padding-left: 1rem; padding-right: 1rem; }} }}
"""


def apply(theme):
    st.markdown(f"<style>{_css(theme)}{EXTRA_CSS}</style>", unsafe_allow_html=True)
