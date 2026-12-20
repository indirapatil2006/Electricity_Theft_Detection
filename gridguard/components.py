"""Small reusable pieces: metric cards, empty states, tables and charts that follow the theme."""
import html

import altair as alt
import pandas as pd
import streamlit as st

from .theme import colours

_ICON = ('<svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke-width="1.6" '
         'stroke-linecap="round" stroke-linejoin="round"><path d="M4 20V10M10 20V4M16 20v-8M22 20H2"/></svg>')


def metric_card(label, value, hint="", tone="primary"):
    return (f'<div class="gg-card"><div class="gg-bar" style="background:var(--{tone})"></div>'
            f'<div class="gg-label">{html.escape(label)}</div><div class="gg-value">{html.escape(str(value))}</div>'
            f'<div class="gg-hint">{html.escape(hint)}</div></div>')


def card_row(items):
    """items = list of (label, value, hint, tone)."""
    for col, (label, value, hint, tone) in zip(st.columns(len(items)), items):
        col.markdown(metric_card(label, value, hint, tone), unsafe_allow_html=True)


def empty_state(title, text):
    st.markdown(f'<div class="gg-empty">{_ICON}<div class="gg-empty-title">{html.escape(title)}</div>'
                f'<div class="gg-empty-text">{html.escape(text)}</div></div>', unsafe_allow_html=True)


def section(title):
    st.markdown(f'<div class="gg-section">{html.escape(title)}</div>', unsafe_allow_html=True)


def html_table(df, empty_title="Nothing here yet", empty_text="", max_height=420):
    """A table drawn with plain HTML so it follows the light/dark theme exactly.

    Long tables scroll inside their own box (vertical scrollbar) and the header row stays fixed at the top.
    """
    if df is None or df.empty:
        return empty_state(empty_title, empty_text)
    head = "".join(f"<th>{html.escape(str(c))}</th>" for c in df.columns)
    rows = "".join("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in r) + "</tr>"
                   for r in df.itertuples(index=False))
    st.markdown(f'<div class="gg-card gg-scroll" style="max-height:{int(max_height)}px"><table class="gg-table">'
                f"<thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>", unsafe_allow_html=True)


def _style(chart, theme):
    c = colours(theme)
    return (chart.configure(background="transparent")
            .configure_view(strokeWidth=0)
            .configure_axis(labelColor=c["muted"], titleColor=c["muted"], gridColor=c["border"],
                            domainColor=c["border"], tickColor=c["border"])
            .configure_legend(labelColor=c["text"], titleColor=c["muted"]))


def donut(df, label, value, colour_map, theme):
    domain, rng = list(colour_map), [colours(theme)[v] for v in colour_map.values()]
    chart = (alt.Chart(df).mark_arc(innerRadius=58, stroke=colours(theme)["surface"], strokeWidth=2)
             .encode(theta=alt.Theta(f"{value}:Q"),
                     color=alt.Color(f"{label}:N", scale=alt.Scale(domain=domain, range=rng), title=None),
                     tooltip=[label, value])
             .properties(height=240, width="container"))
    st.altair_chart(_style(chart, theme), theme=None)


def bars(df, x, y, theme, colour="primary", horizontal=False):
    c = colours(theme)
    enc = dict(tooltip=[x, y])
    if horizontal:
        enc.update(y=alt.Y(f"{x}:N", sort=None, title=None), x=alt.X(f"{y}:Q", title=None))
    else:
        enc.update(x=alt.X(f"{x}:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
                   y=alt.Y(f"{y}:Q", title=None))
    chart = (alt.Chart(df).mark_bar(color=c[colour], cornerRadiusEnd=4).encode(**enc)
             .properties(height=240, width="container"))
    st.altair_chart(_style(chart, theme), theme=None)


def line(df, x, y, theme, colour="primary"):
    c = colours(theme)
    chart = (alt.Chart(df).mark_line(color=c[colour], strokeWidth=2.5, point=alt.OverlayMarkDef(color=c[colour]))
             .encode(x=alt.X(f"{x}:T", title=None), y=alt.Y(f"{y}:Q", title=None), tooltip=[x, y])
             .properties(height=260, width="container"))
    st.altair_chart(_style(chart, theme), theme=None)
