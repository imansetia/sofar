"""SoFar web app. Run: streamlit run app.py"""
import streamlit as st

from sofar import GRAPH, STORE, ask, connect, context, max_pos

st.set_page_config(page_title="SoFar: ask without spoilers", layout="wide")
conn = connect()  # Relate connections belong to one thread; Streamlit reruns the script per interaction

st.title("SoFar")
st.caption("Ask about *Botchan* by Natsume Sōseki. Answers only use what you have read so far.")
pos = st.slider("I have read up to chapter", 1, max_pos(conn), 1)

left, right = st.columns([3, 2])

with right:
    st.subheader(f"Who knows whom, by chapter {pos}")
    rows = conn.execute(GRAPH, {"pos": pos}).fetchall()
    dot = ["digraph { rankdir=LR; node [shape=box, style=rounded, fontname=Helvetica]; edge [fontsize=9]"]
    dot += [f'"{r["a"]}" -> "{r["b"]}" [label="{r["kind"].lower().replace("_", " ")}"]' for r in rows]
    st.graphviz_chart("\n".join(dot) + "}", use_container_width=True)
    st.caption(f"{len(rows)} relationships · Relate store: `{STORE.name}`")

with left:
    # Keep the last question so moving the slider re-answers it: the same question, more chapters read.
    if q := st.chat_input("Who is Red Shirt? What happened so far?"):
        st.session_state.question = q
    question = st.session_state.get("question")
    if question:
        st.chat_message("user").write(question)
        st.chat_message("assistant").markdown(ask(conn, question, pos))
        with st.expander("Graph facts used (all filtered to pos ≤ %d)" % pos):
            st.json(context(conn, question, pos))
