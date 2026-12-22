"""Crow's Newspaper Directories of China (1931-1937) - Streamlit entry point.

Run locally:   streamlit run app/streamlit_app.py
"""
import streamlit as st

st.set_page_config(page_title="Crow's Newspaper Directories of China, 1931–1937",
                   page_icon="📰", layout="wide")

# keep filter widgets' state when switching pages (Streamlit drops the state of
# widgets that are not rendered; re-assigning makes it persistent)
for k in list(st.session_state.keys()):
    if k.startswith("f_"):
        st.session_state[k] = st.session_state[k]

pages = [
    st.Page("views/home.py", title="About", icon="🏠", default=True),
    st.Page("views/dashboard.py", title="Dashboard & map", icon="📊"),
    st.Page("views/titles.py", title="Titles", icon="📋"),
    st.Page("views/periodical.py", title="Periodical in context", icon="🔎"),
    st.Page("views/network.py", title="Title network", icon="🕸️"),
    st.Page("views/essays.py", title="Essays", icon="📝"),
    st.Page("views/data.py", title="Data & method", icon="⚙️"),
]
st.navigation(pages).run()
