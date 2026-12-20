"""Colours and styling for the light and dark themes.

Streamlit normally follows the computer's own light/dark setting for its text. That clashed with our
page colours (light text on a light page). So this file forces EVERY piece of text to use our colours,
and .streamlit/config.toml sets Streamlit's own base to light so the two agree.
Every colour pair below was checked for readable contrast (at least 4.5 to 1 for normal text).
"""
import streamlit as st

PALETTE = {
    "light": dict(bg="#F4F7FB", surface="#FFFFFF", surface2="#EEF3FA", text="#0B1F3A", muted="#5B6B82",
                  border="#DCE3EE", primary="#1F6FEB", on_primary="#FFFFFF", navy="#0B1F3A",
                  good="#12805C", warn="#9A6200", bad="#C53030", side="#0B1F3A", side_text="#E6EDF7",
                  shadow="rgba(11,31,58,0.08)"),
    "dark": dict(bg="#0A1428", surface="#111E3A", surface2="#16264A", text="#E6EDF7", muted="#9AA9C2",
                 border="#23355C", primary="#4C8DFF", on_primary="#06122B", navy="#0A1428",
                 good="#34D399", warn="#FBBF24", bad="#F87171", side="#0D1A33", side_text="#E6EDF7",
                 shadow="rgba(0,0,0,0.35)"),
}


def colours(theme):
    return PALETTE.get(theme, PALETTE["light"])


def _css(theme):
    c = colours(theme)
    variables = "".join(f"--{k.replace('_', '-')}:{v};" for k, v in c.items())
    return f"""
:root {{ {variables} color-scheme: {'dark' if theme == 'dark' else 'light'}; }}
html, body, .stApp, .stApp [data-testid="stAppViewContainer"], .stApp [data-testid="stMain"] {{
    background: var(--bg) !important; }}
.stApp [data-testid="stHeader"] {{ background: transparent !important; }}
.block-container {{ padding-top: 1.2rem; max-width: 1280px; }}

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
.stApp [data-testid="stSidebarNavLink"] {{ border-radius: 10px; transition: background .15s ease; }}
.stApp [data-testid="stSidebarNavLink"]:hover {{ background: rgba(255,255,255,0.08) !important; }}
.stApp [data-testid="stSidebarNavLink"][aria-current="page"] {{ background: rgba(76,141,255,0.25) !important; font-weight: 700; }}
.stApp [data-testid="stSidebar"] hr {{ border-color: rgba(255,255,255,0.15) !important; }}

/* ---- inputs, buttons, pop-ups, alerts ---- */
/* Streamlit 1.67 no longer uses BaseWeb, so we target its real test ids. Every box gets our surface colour. */
.stApp [data-testid="stTextInputRootElement"], .stApp [data-testid="stNumberInputContainer"],
.stApp [data-testid="stDateInputField"], .stApp [data-testid="stFileUploaderDropzone"],
.stApp [data-testid="stSelectbox"] div:has(> input), .stApp [data-testid="stMultiSelect"] div:has(> input),
.stApp [data-baseweb="input"], .stApp [data-baseweb="base-input"], .stApp [data-baseweb="select"] > div, .stApp [data-baseweb="textarea"] {{
    background: var(--surface2) !important; border: 1px solid var(--border) !important; border-radius: 10px !important; }}
.stApp [data-testid="stTextInputRootElement"]:focus-within, .stApp [data-testid="stNumberInputContainer"]:focus-within,
.stApp [data-testid="stDateInputField"]:focus-within, .stApp [data-testid="stSelectbox"] div:has(> input:focus) {{
    border-color: var(--primary) !important; box-shadow: 0 0 0 2px var(--shadow); }}
.stApp input, .stApp textarea {{ color: var(--text) !important; -webkit-text-fill-color: var(--text) !important; background: transparent !important; }}
.stApp [data-testid="stDateInputField"] *, .stApp [data-testid="stFileUploaderDropzone"] *,
.stApp [data-testid="stNumberInputContainer"] * {{ color: var(--text) !important; }}
.stApp [data-testid="stFileUploaderDropzone"] button {{ background: var(--surface) !important; border: 1px solid var(--border) !important; }}
.stApp [data-testid="stFileUploaderDropzoneInstructions"] * {{ color: var(--muted) !important; }}
.stApp [data-testid="stNumberInputStepDown"], .stApp [data-testid="stNumberInputStepUp"] {{ background: var(--surface) !important; }}
/* drop-down lists and the calendar pop-up are drawn outside the page, so no .stApp in front */
[data-testid="stSelectboxVirtualDropdown"], [data-testid="stMultiSelectDropdown"], [data-testid="stDateInputCalendar"],
[data-testid="stDateInputQuickSelectPopover"], [role="listbox"] {{
    background: var(--surface) !important; border: 1px solid var(--border) !important; border-radius: 12px !important; }}
[data-testid="stSelectboxVirtualDropdown"] *, [data-testid="stMultiSelectDropdown"] *, [data-testid="stDateInputCalendar"] *,
[data-testid="stDateInputQuickSelectPopover"] *, [role="listbox"] *, [role="option"] {{ color: var(--text) !important; }}
[role="option"]:hover, [role="option"][aria-selected="true"], [role="option"][data-focused="true"] {{ background: var(--surface2) !important; }}
.stApp [data-testid="stSliderThumbValue"] {{ color: var(--primary) !important; font-weight: 700; }}
.stApp [data-testid="stSliderTickBar"] * {{ color: var(--muted) !important; }}
.stApp [data-testid^="stBaseButton"], .stApp [data-testid="stPopoverButton"] {{
    background: var(--surface) !important; border: 1px solid var(--border) !important; border-radius: 10px !important;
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
    background: var(--surface) !important; border: 1px solid var(--border); border-radius: 12px; }}
.stApp [data-testid="stAlert"] {{ background: var(--surface2) !important; border: 1px solid var(--border); border-radius: 12px; }}
.stApp [data-testid="stForm"] {{ border: 1px solid var(--border); border-radius: 14px; background: var(--surface); }}

/* ---- our own cards and tables ---- */
.stApp .gg-brand {{ font-weight: 800; font-size: 1.35rem; color: var(--text) !important; letter-spacing: .2px; }}
.stApp .gg-brand b {{ color: var(--primary) !important; }}
.stApp .gg-page {{ color: var(--muted) !important; font-size: .95rem; margin-top: -2px; }}
.stApp .gg-card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 16px; padding: 16px 18px;
    box-shadow: 0 2px 10px var(--shadow); transition: transform .18s ease, box-shadow .18s ease; animation: ggfade .35s ease both; }}
.stApp .gg-card:hover {{ transform: translateY(-2px); box-shadow: 0 6px 18px var(--shadow); }}
.stApp .gg-label {{ color: var(--muted) !important; font-size: .78rem; font-weight: 700; text-transform: uppercase; letter-spacing: .6px; }}
.stApp .gg-value {{ color: var(--text) !important; font-size: 2rem; font-weight: 800; line-height: 1.2; }}
.stApp .gg-hint {{ color: var(--muted) !important; font-size: .8rem; }}
.stApp .gg-bar {{ height: 4px; border-radius: 4px; margin-bottom: 10px; }}
.stApp .gg-section {{ color: var(--text) !important; font-size: 1.05rem; font-weight: 700; margin: 6px 0 8px 0; }}
.stApp .gg-empty {{ background: var(--surface); border: 1px dashed var(--border); border-radius: 16px; padding: 26px 18px; text-align: center; animation: ggfade .35s ease both; }}
.stApp .gg-empty svg {{ stroke: var(--primary); margin-bottom: 8px; }}
.stApp .gg-empty-title {{ color: var(--text) !important; font-weight: 700; }}
.stApp .gg-empty-text {{ color: var(--muted) !important; font-size: .88rem; max-width: 420px; margin: 4px auto 0 auto; }}
.stApp .gg-scroll {{ overflow: auto; scrollbar-width: thin; scrollbar-color: var(--primary) var(--surface2); }}
.stApp .gg-scroll::-webkit-scrollbar {{ width: 10px; height: 10px; }}
.stApp .gg-scroll::-webkit-scrollbar-track {{ background: var(--surface2); border-radius: 8px; }}
.stApp .gg-scroll::-webkit-scrollbar-thumb {{ background: var(--primary); border-radius: 8px; border: 2px solid var(--surface2); }}
.stApp .gg-table {{ width: 100%; border-collapse: separate; border-spacing: 0; font-size: .9rem; }}
.stApp .gg-table th {{ position: sticky; top: 0; z-index: 2; background: var(--surface); text-align: left; color: var(--muted) !important; font-weight: 600; padding: 8px 10px; border-bottom: 2px solid var(--border); white-space: nowrap; }}
.stApp .gg-table td {{ color: var(--text) !important; padding: 8px 10px; border-bottom: 1px solid var(--border); }}
.stApp .gg-table tr:hover td {{ background: var(--surface2); }}
.stApp .gg-note {{ background: var(--surface2); border: 1px solid var(--border); border-left: 4px solid var(--warn);
    border-radius: 10px; padding: 10px 14px; color: var(--text) !important; font-size: .9rem; }}
.stApp .gg-hero {{ background: linear-gradient(135deg, #0B1F3A 0%, #12408F 100%); border-radius: 18px; padding: 22px 24px 18px 24px;
    text-align: center; box-shadow: 0 8px 28px var(--shadow); animation: ggfade .4s ease both; }}
.stApp .gg-hero, .stApp .gg-hero * {{ color: #FFFFFF !important; }}
.stApp .gg-hero .gg-hero-name {{ font-size: 1.9rem; font-weight: 800; letter-spacing: .3px; }}
.stApp .gg-hero .gg-hero-tag, .stApp .gg-hero .gg-hero-tag * {{ color: #BFD3F5 !important; font-size: .98rem; }}
@keyframes ggfade {{ from {{ opacity: 0; transform: translateY(6px); }} to {{ opacity: 1; transform: none; }} }}
@media (prefers-reduced-motion: reduce) {{ .stApp .gg-card, .stApp .gg-empty, .stApp .gg-hero {{ animation: none; transition: none; }} }}
@media (max-width: 768px) {{ .stApp .gg-value {{ font-size: 1.6rem; }} .block-container {{ padding-left: 1rem; padding-right: 1rem; }} }}
"""


def apply(theme):
    st.markdown(f"<style>{_css(theme)}</style>", unsafe_allow_html=True)
