import streamlit as st

from lib import load_csv

st.title("Essays")
st.markdown("Related essays published on the research blog "
            "[*Advertising History*](https://advertisinghistory.hypotheses.org/) (Hypothèses / OpenEdition). "
            "The list is kept in `config/essays.csv`: add a line to add an essay.")
es = load_csv("essays.csv").sort_values("date")
topics = sorted({t for ts in es.topics.dropna() for t in ts.split(";")})
pick = st.multiselect("Topics", topics)
if pick:
    es = es[es.topics.fillna("").apply(lambda s: any(p in s.split(";") for p in pick))]
for _, r in es.iterrows():
    with st.container(border=True):
        st.markdown(f"**[{r.title}]({r.url})**  \n<small>{r.date} · {r.topics.replace(';', ' · ')}</small>",
                    unsafe_allow_html=True)
        st.markdown(r.summary)
