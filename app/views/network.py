from itertools import combinations

import networkx as nx
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from lib import PALETTE, load_entries, load_tokens, sidebar_filters

st.title("Title network")
st.markdown("Chinese titles are split into words (lexicon: `config/title_lexicon.csv`). Two words are "
            "connected when they appear in the same title; the network follows the sidebar filters. "
            "Each periodical is counted once (its most recent title).")
df = sidebar_filters(load_entries())
tok = load_tokens()

c1, c2, c3, c4 = st.columns(4)
min_freq = c1.slider("Minimum word frequency", 1, 20, 3)
drop_suffix = c2.checkbox("Hide generic suffixes (報, 日報, 週刊…)", value=False)
color_by = c3.radio("Colour", ["Lexicon category", "Community (Louvain)"])
labels = c4.checkbox("Show labels", value=True)

ent = df.sort_values("year").drop_duplicates("periodical_id", keep="last")
t = tok[tok.entry_id.isin(ent.entry_id)]
if drop_suffix:
    t = t[t.category != "SUFFIX"]
freq = t.groupby("token").entry_id.nunique()
keep = set(freq[freq >= min_freq].index)
t = t[t.token.isin(keep)]
cat = t.drop_duplicates("token").set_index("token").category

G = nx.Graph()
for tk in keep:
    G.add_node(tk, freq=int(freq[tk]), category=cat.get(tk, "OTHER"))
for _, g in t.groupby("entry_id"):
    for a, b in combinations(sorted(set(g.token)), 2):
        w = G[a][b]["weight"] + 1 if G.has_edge(a, b) else 1
        G.add_edge(a, b, weight=w)
G.remove_nodes_from([n for n in list(G) if G.degree(n) == 0])
if G.number_of_nodes() == 0:
    st.warning("No co-occurrence for these settings.")
    st.stop()

if color_by.startswith("Community"):
    comms = nx.community.louvain_communities(G, weight="weight", seed=1)
    group = {n: f"C{i + 1}" for i, c in enumerate(sorted(comms, key=len, reverse=True)) for n in c}
else:
    group = {n: G.nodes[n]["category"] for n in G}
groups = sorted(set(group.values()))
colors = {g: PALETTE[i % len(PALETTE)] for i, g in enumerate(groups)}

pos = nx.spring_layout(G, weight="weight", seed=7, k=1.2 / max(1, G.number_of_nodes()) ** 0.5, iterations=200)
fig = go.Figure()
wmax = max(d["weight"] for *_, d in G.edges(data=True))
for lo, hi, width in [(1, 1, 0.4), (2, 4, 1.2), (5, wmax, 2.5)]:
    xs, ys = [], []
    for a, b, d in G.edges(data=True):
        if lo <= d["weight"] <= hi:
            xs += [pos[a][0], pos[b][0], None]; ys += [pos[a][1], pos[b][1], None]
    fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(width=width, color="rgba(120,120,120,0.35)"),
                             hoverinfo="skip", showlegend=False))
for g in groups:
    ns = [n for n in G if group[n] == g]
    fig.add_trace(go.Scatter(
        x=[pos[n][0] for n in ns], y=[pos[n][1] for n in ns], name=g,
        mode="markers+text" if labels else "markers", text=ns, textposition="top center",
        textfont=dict(size=11),
        marker=dict(size=[6 + 3 * G.nodes[n]["freq"] ** 0.6 for n in ns], color=colors[g],
                    line=dict(width=0.5, color="white")),
        customdata=[[G.nodes[n]["freq"], G.degree(n),
                     ", ".join(sorted(G[n], key=lambda m: -G[n][m]["weight"])[:6])] for n in ns],
        hovertemplate="<b>%{text}</b><br>titles: %{customdata[0]}<br>neighbours: %{customdata[1]}"
                      "<br>top links: %{customdata[2]}<extra></extra>"))
fig.update_layout(height=720, xaxis=dict(visible=False), yaxis=dict(visible=False), plot_bgcolor="white",
                  margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h", y=-0.02))
st.plotly_chart(fig, width="stretch")
st.caption(f"{G.number_of_nodes()} words, {G.number_of_edges()} links, from {t.entry_id.nunique()} titles.")

st.markdown("#### Explore a word")
word = st.selectbox("Word", sorted(G, key=lambda n: -G.nodes[n]["freq"]))
nb = pd.DataFrame([(m, G[word][m]["weight"], group[m]) for m in G[word]], columns=["linked word", "co-occurrences", "group"]
                  ).sort_values("co-occurrences", ascending=False)
c1, c2 = st.columns([1, 2])
c1.dataframe(nb, hide_index=True, width="stretch", height=360)
ids = tok[tok.token == word].entry_id
c2.dataframe(ent[ent.entry_id.isin(ids)][["title_zh", "title", "title_en", "city_py", "year", "periodicity"]],
             hide_index=True, width="stretch", height=360)

edges = nx.to_pandas_edgelist(G).rename(columns={"source": "from", "target": "to"})
st.download_button("Download network edges (CSV)", edges.to_csv(index=False).encode("utf-8"),
                   "title_network_edges.csv", "text/csv")
