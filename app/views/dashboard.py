import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from lib import PALETTE, YEAR_COLORS, load_entries, sidebar_filters

st.title("Dashboard & map")
df = sidebar_filters(load_entries())
if df.empty:
    st.warning("No entry matches the current filters.")
    st.stop()

years = sorted(df.year.unique())
k = st.columns(5)
k[0].metric("Entries", f"{len(df):,}")
k[1].metric("Periodicals", f"{df.periodical_id.nunique():,}")
k[2].metric("Cities", f"{df.city_py.nunique():,}")
k[3].metric("Median founding year", f"{df.year_est.median():.0f}" if df.year_est.notna().any() else "–")
k[4].metric("Median circulation", f"{df.circulation.median():,.0f}" if df.circulation.notna().any() else "–")

norm = st.toggle("Show shares (%) within each edition instead of counts", value=False)
COLOR_YEAR = {str(y): c for y, c in YEAR_COLORS.items()}


def by_year(col, top=None, order=None):
    t = df.groupby(["year", col]).size().rename("n").reset_index()
    if top:
        keep = df[col].value_counts().index[:top]
        t[col] = np.where(t[col].isin(keep), t[col], "Other")
        t = t.groupby(["year", col], as_index=False).n.sum()
    if norm:
        t["n"] = 100 * t.n / t.groupby("year").n.transform("sum")
    t["year"] = t.year.astype(str)
    fig = px.bar(t, x=col, y="n", color="year", barmode="group", color_discrete_map=COLOR_YEAR,
                 category_orders={col: order or t.groupby(col).n.sum().sort_values(ascending=False).index.tolist()},
                 labels={"n": "% of edition" if norm else "Entries", "year": "Edition", col: ""})
    fig.update_layout(height=360, margin=dict(l=10, r=10, t=70, b=10),
                      legend=dict(orientation="h", y=1.0, yanchor="bottom", x=1, xanchor="right", title=""))
    return fig


tab_dist, tab_map, tab_time, tab_mat, tab_circ = st.tabs(
    ["Distributions", "Map", "Founding years", "Format & pages", "Circulation"])

with tab_dist:
    t = df.groupby("year").agg(entries=("entry_id", "size"), periodicals=("periodical_id", "nunique"),
                               cities=("city_py", "nunique")).reset_index()
    t["year"] = t.year.astype(str)
    c1, c2 = st.columns(2)
    fig = px.bar(t, x="year", y="entries", color="year", color_discrete_map=COLOR_YEAR, text="entries",
                 labels={"year": "Edition", "entries": "Entries"}, title="Entries per edition")
    fig.update_layout(height=360, showlegend=False, margin=dict(l=10, r=10, t=70, b=10),
                      xaxis=dict(type="category"))
    c1.plotly_chart(fig, width="stretch")
    c2.plotly_chart(by_year("language").update_layout(title="Language"), width="stretch")
    c1, c2 = st.columns(2)
    c1.plotly_chart(by_year("periodicity").update_layout(title="Periodicity"), width="stretch")
    c2.plotly_chart(by_year("format", order=["Broadsheet", "Compact", "Octavo", "Unknown"])
                    .update_layout(title="Format"), width="stretch")
    st.plotly_chart(by_year("province").update_layout(title="Province", height=420), width="stretch")
    st.plotly_chart(by_year("city_py", top=20).update_layout(title="Top 20 cities", height=420),
                    width="stretch")
    st.caption("Format and some languages/periodicities of the 1933 and 1937 editions are inferred "
               "(see *Data & method*).")

with tab_map:
    c1, c2, c3, c4 = st.columns([2, 2, 1, 1])
    base = c4.radio("Basemap", ["Tiles", "Plain"], help="'Plain' needs no tile server (works offline)")
    metric = c1.radio("Circle size", ["Number of entries", "Total declared circulation"], horizontal=True)
    mode = c2.radio("Editions", ["Combined", "Compare editions (animation)"], horizontal=True)
    scale = c3.slider("Max circle size", 20, 80, 50)
    g = (df.dropna(subset=["lat", "lon"])
         .groupby((["year"] if mode != "Combined" else []) + ["city_py", "city_zh", "province", "lat", "lon"])
         .agg(entries=("entry_id", "size"), circulation=("circulation", "sum"),
              chinese=("language", lambda s: (s == "Chinese").sum()),
              dailies=("periodicity", lambda s: (s == "Daily").sum()))
         .reset_index())
    size = "entries" if metric.startswith("Number") else "circulation"
    g = g[g[size] > 0]
    if mode != "Combined":
        # keep all cities in all frames so that animation is stable
        g = g.sort_values("year")
    common = dict(lat="lat", lon="lon", size=size, size_max=scale, color="province", hover_name="city_py",
                  hover_data={"city_zh": True, "entries": True, "circulation": ":,.0f", "dailies": True,
                              "chinese": True, "lat": False, "lon": False, "province": True},
                  animation_frame="year" if mode != "Combined" else None, height=650,
                  color_discrete_sequence=px.colors.qualitative.Safe + px.colors.qualitative.Pastel)
    if base == "Tiles":
        fig = px.scatter_map(g, zoom=3.4, center={"lat": 32, "lon": 113}, map_style="carto-positron", **common)
    else:
        fig = px.scatter_geo(g, projection="mercator", **common)
        fig.update_geos(lataxis_range=[18, 52], lonaxis_range=[98, 132], showcountries=True,
                        countrycolor="#999", showland=True, landcolor="#f3f1ea", showocean=True,
                        oceancolor="#e3edf2", showrivers=True, rivercolor="#c6d9e3", resolution=50)
    fig.update_traces(marker=dict(opacity=0.7, sizemin=3))
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), legend=dict(title="Province", itemsizing="constant"))
    st.plotly_chart(fig, width="stretch")
    st.caption("Circle area is proportional to the chosen measure. City coordinates are approximate "
               "(config/cities.csv). Circulation figures are mostly publishers' own statements.")
    st.dataframe(g.sort_values(size, ascending=False).drop(columns=["lat", "lon"]),
                 hide_index=True, width="stretch", height=260)

with tab_time:
    e = df.dropna(subset=["year_est"])
    c1, c2 = st.columns(2)
    fig = px.histogram(e, x="year_est", color=e.year.astype(str), barmode="overlay", nbins=60,
                       color_discrete_map=COLOR_YEAR, opacity=0.6,
                       labels={"year_est": "Year of establishment", "color": "Edition"},
                       title="Founding years of listed periodicals")
    fig.update_layout(height=380, margin=dict(l=10, r=10, t=40, b=10))
    c1.plotly_chart(fig, width="stretch")
    fig = px.box(e, x="periodicity", y="age", color="periodicity", points=False,
                 color_discrete_sequence=PALETTE, title="Age at time of edition, by periodicity",
                 labels={"age": "Age (years)", "periodicity": ""})
    fig.update_layout(height=380, showlegend=False, margin=dict(l=10, r=10, t=40, b=10))
    c2.plotly_chart(fig, width="stretch")
    # survival across editions
    pres = df.groupby("periodical_id").year.agg(lambda s: tuple(sorted(set(s)))).value_counts().head(15)
    pres = pres.rename_axis("editions").reset_index(name="periodicals")
    pres["editions"] = pres.editions.apply(lambda t: " · ".join(map(str, t)))
    fig = px.bar(pres, y="editions", x="periodicals", orientation="h",
                 title="Presence patterns across editions (linked periodicals)")
    fig.update_layout(height=420, yaxis=dict(autorange="reversed"), margin=dict(l=10, r=10, t=40, b=10))
    st.plotly_chart(fig, width="stretch")

with tab_mat:
    m = df.dropna(subset=["page_x", "page_y"])
    c1, c2 = st.columns(2)
    fig = px.scatter(m, x="page_x", y="page_y", color="format", symbol=m.year.astype(str),
                     hover_name="periodical_name", hover_data=["city_py", "year", "periodicity"],
                     labels={"page_x": "Width (inches)", "page_y": "Height (inches)", "symbol": "Edition"},
                     title="Page dimensions", color_discrete_sequence=PALETTE, opacity=0.6)
    fig.update_layout(height=420, margin=dict(l=10, r=10, t=40, b=10))
    c1.plotly_chart(fig, width="stretch")
    n = df.dropna(subset=["page_nbr_avg"])
    n = n[n.page_nbr_avg <= n.page_nbr_avg.quantile(0.98)]
    fig = px.box(n, x="periodicity", y="page_nbr_avg", color=n.year.astype(str),
                 color_discrete_map=COLOR_YEAR, points=False, title="Number of pages",
                 labels={"page_nbr_avg": "Pages", "color": "Edition", "periodicity": ""})
    fig.update_layout(height=420, margin=dict(l=10, r=10, t=40, b=10))
    c2.plotly_chart(fig, width="stretch")

with tab_circ:
    cdf = df.dropna(subset=["circulation"])
    cdf = cdf[cdf.circulation > 0]
    c1, c2 = st.columns(2)
    fig = px.box(cdf, x="language", y="circulation", color=cdf.year.astype(str), log_y=True,
                 color_discrete_map=COLOR_YEAR, points=False, title="Declared circulation (log scale)",
                 labels={"color": "Edition", "language": ""})
    fig.update_layout(height=420, margin=dict(l=10, r=10, t=40, b=10))
    c1.plotly_chart(fig, width="stretch")
    top = (cdf.sort_values("circulation", ascending=False).drop_duplicates("periodical_id").head(20))
    fig = px.bar(top, y="periodical_name", x="circulation", color="language", orientation="h",
                 hover_data=["city_py", "year", "audited", "title"], title="20 largest declared circulations",
                 color_discrete_sequence=PALETTE)
    fig.update_layout(height=520, yaxis=dict(autorange="reversed", title=""), margin=dict(l=10, r=10, t=40, b=10))
    c2.plotly_chart(fig, width="stretch")
    a = df.audited.fillna("Not stated").value_counts().rename_axis("basis").reset_index(name="entries")
    st.dataframe(a, hide_index=True)
    st.caption("Circulation is the figure given by the directory (usually a publisher's statement); "
               "for ranges the average is used.")
