# -*- coding: utf-8 -*-
"""
Knowledge Graph Opinion Dashboard - Streamlit Web Version
Menggunakan Tailwind CSS untuk styling modern dan responsif.

Install:
    pip install streamlit pandas numpy scikit-learn networkx pyvis streamlit-agraph

Run:
    streamlit run app.py
"""

import re
import io
import json
from datetime import datetime
import streamlit as st
import pandas as pd
import numpy as np
import networkx as nx
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import KMeans
from sklearn.metrics.pairwise import cosine_similarity
from streamlit_agraph import agraph, Config
import plotly.graph_objects as go


# =========================================================
# CONFIG & CONSTANTS
# =========================================================
st.set_page_config(
    page_title="Knowledge Graph Opinion Dashboard",
    page_icon="▣",
    layout="wide",
    initial_sidebar_state="expanded",
)

APP_TITLE = "Knowledge Graph Opinion Dashboard"
PRIMARY = "#0f4c81"
SECONDARY = "#2563eb"
SUCCESS = "#22a857"
WARNING = "#f59e0b"
DANGER = "#e5252a"

STOPWORDS = {
    "the","a","an","and","or","of","to","in","for","on","with","at","by","from","is","are","was","were",
    "be","been","being","this","that","these","those","it","its","as","about","into","than","then","there",
    "their","his","her","our","your","you","i","we","they","he","she","them","us","me","my","mine","ours",
    "yours","not","no","do","does","did","done","can","could","will","would","should","may","might","must",
    "amp","https","http","rt","co","com","www","said","say","says","get","got","one","two","new","make",
    "yang","dan","di","ke","dari","untuk","pada","dengan","ini","itu","adalah","dalam","karena","sebagai",
    "atau","juga","tidak","bisa","akan","saya","kami","kita","mereka","dia","nya","lebih","kurang","sangat",
}

POSITIVE_WORDS = {
    "good","great","best","useful","easy","benefit","benefits","better","help","helps","helpful","success",
    "improve","improved","positive","love","like","excellent","effective","flexible","support","stable",
    "bagus","baik","mudah","bermanfaat","suka","membantu","efektif","positif","stabil","meningkat"
}

NEGATIVE_WORDS = {
    "bad","worse","worst","difficult","problem","problems","issue","issues","fail","failed","hate","slow",
    "poor","hard","crash","error","expensive","ruin","worries","missed","negative","cost","costly",
    "buruk","sulit","masalah","lambat","gagal","mahal","negatif","kendala"
}

NODE_COLORS = {
    "topic": "#2f6fdd",
    "entity": "#27ae60",
    "keyword": "#f5a623",
    "positive": "#22a857",
    "neutral": "#f5a623",
    "negative": "#e5252a",
}


# =========================================================
# SESSION STATE INITIALIZATION
# =========================================================
if "df" not in st.session_state:
    st.session_state.df = None
if "df_processed" not in st.session_state:
    st.session_state.df_processed = None
if "topic_df" not in st.session_state:
    st.session_state.topic_df = pd.DataFrame()
if "entities_df" not in st.session_state:
    st.session_state.entities_df = pd.DataFrame()
if "triples_df" not in st.session_state:
    st.session_state.triples_df = pd.DataFrame()
if "selected_topic_id" not in st.session_state:
    st.session_state.selected_topic_id = None
if "selected_topic_row" not in st.session_state:
    st.session_state.selected_topic_row = None
if "graph_built" not in st.session_state:
    st.session_state.graph_built = False
if "vectorizer" not in st.session_state:
    st.session_state.vectorizer = None
if "X_tfidf" not in st.session_state:
    st.session_state.X_tfidf = None
if "logs" not in st.session_state:
    st.session_state.logs = []


# =========================================================
# UTILITY FUNCTIONS
# =========================================================
def clean_text(text):
    """Clean and preprocess text."""
    text = "" if pd.isna(text) else str(text)
    text = re.sub(r"http\S+|www\S+", " ", text)
    text = re.sub(r"@\w+", " ", text)
    text = re.sub(r"#", " ", text)
    text = re.sub(r"&amp;", " ", text)
    text = re.sub(r"[^A-Za-zÀ-ÿ\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip().lower()
    words = [w for w in text.split() if len(w) > 2 and w not in STOPWORDS]
    return " ".join(words)


def sentiment_rule(text):
    """Determine sentiment using rule-based approach."""
    tokens = set(str(text).lower().split())
    p = len(tokens & POSITIVE_WORDS)
    n = len(tokens & NEGATIVE_WORDS)
    if p > n:
        return "Positive"
    if n > p:
        return "Negative"
    return "Neutral"


def title_case(text, max_words=5):
    """Convert text to title case."""
    words = str(text).replace("_", " ").split()
    return " ".join(w.capitalize() for w in words[:max_words])


def wrap_label(text, width=18, max_lines=3):
    """Wrap text for labels."""
    words = str(text).split()
    lines = []
    cur = ""
    for w in words:
        if len((cur + " " + w).strip()) <= width:
            cur = (cur + " " + w).strip()
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return "\n".join(lines[:max_lines])


def add_log(msg):
    """Add message to log."""
    timestamp = datetime.now().strftime("%H:%M:%S")
    st.session_state.logs.append(f"[{timestamp}] {msg}")


def sentiment_badge(sentiment):
    """Return HTML badge for sentiment."""
    colors = {
        "Positive": ("bg-green-100", "text-green-800", "☺️"),
        "Neutral": ("bg-yellow-100", "text-yellow-800", "☻️"),
        "Negative": ("bg-red-100", "text-red-800", "☹️"),
    }
    bg, text, icon = colors.get(sentiment, ("bg-gray-100", "text-gray-800", "•"))
    return f'<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold {bg} {text}">{icon} {sentiment}</span>'


# =========================================================
# TAILWIND CSS INJECTION
# =========================================================
def inject_tailwind():
    """Inject Tailwind CSS via CDN."""
    st.markdown("""
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Roboto', sans-serif; }
        .streamlit-container { max-width: 100%; padding: 0; }
        .stTabs [data-baseweb="tab-list"] { gap: 0; }
        .stTabs [data-baseweb="tab"] { padding: 0; border: 0; }
    </style>
    """, unsafe_allow_html=True)


# =========================================================
# HEADER
# =========================================================
def render_header():
    """Render header section."""
    st.markdown(f"""
    <div class="bg-gradient-to-r from-{PRIMARY} to-blue-700 text-white px-8 py-6 rounded-lg shadow-lg mb-6">
        <h1 class="text-4xl font-bold mb-2">{APP_TITLE}</h1>
        <p class="text-blue-100">Workflow: Upload Data → Topic Modeling → Lock Topic → Select Relations → Build Knowledge Graph</p>
        <p class="text-xs text-blue-200 mt-3">© Sulis Sandiwarno - 2026 | Streamlit Web Version</p>
    </div>
    """, unsafe_allow_html=True)


# =========================================================
# SIDEBAR CONTROLS
# =========================================================
def render_sidebar():
    """Render sidebar with controls."""
    st.sidebar.markdown("""
    <div class="mb-6">
        <h2 class="text-xl font-bold text-slate-900 mb-2">⚙️ KG Control Panel</h2>
        <p class="text-sm text-slate-600">Configure your Knowledge Graph parameters below</p>
    </div>
    """, unsafe_allow_html=True)

    # File upload
    st.sidebar.markdown("<p class='text-sm font-semibold text-slate-900 mt-4'>📤 Data Input</p>", unsafe_allow_html=True)
    uploaded_file = st.sidebar.file_uploader("Upload CSV File", type=["csv"], label_visibility="collapsed")

    # Text column selector
    if st.session_state.df is not None:
        text_col = st.sidebar.selectbox(
            "Select Text Column",
            options=st.session_state.df.columns,
            help="Column containing opinion text"
        )
    else:
        text_col = "full_text"

    # Parameters
    st.sidebar.markdown("<p class='text-sm font-semibold text-slate-900 mt-6'>🎛️ Parameters</p>", unsafe_allow_html=True)
    
    col1, col2 = st.sidebar.columns(2)
    with col1:
        n_topics = st.number_input("Num Topics", value=6, min_value=2, max_value=15, help="Number of topics to extract")
    with col2:
        max_rows = st.number_input("Max Rows", value=200, min_value=50, max_value=5000, help="Max rows to process")

    col1, col2 = st.sidebar.columns(2)
    with col1:
        visual_nodes = st.number_input("Visual Nodes", value=18, min_value=5, max_value=50, help="Number of nodes to visualize")
    with col2:
        min_sim = st.slider("Min Similarity", 0.0, 1.0, 0.25, 0.05, help="Minimum similarity threshold")

    # Graph relations
    st.sidebar.markdown("<p class='text-sm font-semibold text-slate-900 mt-6'>🔗 Graph Relations</p>", unsafe_allow_html=True)
    rel_topic_entity = st.sidebar.checkbox("Topic → Entity", value=True)
    rel_entity_keyword = st.sidebar.checkbox("Entity → Keyword", value=True)
    rel_keyword_sentiment = st.sidebar.checkbox("Keyword → Sentiment", value=True)
    rel_topic_sentiment = st.sidebar.checkbox("Topic → Sentiment", value=False)

    # Sentiment filter
    st.sidebar.markdown("<p class='text-sm font-semibold text-slate-900 mt-6'>🎭 Sentiment Filter</p>", unsafe_allow_html=True)
    sentiment_filter = st.sidebar.selectbox(
        "Select Sentiment",
        ["All Sentiments", "Positive", "Neutral", "Negative"],
        help="Filter graph by sentiment"
    )

    return {
        "uploaded_file": uploaded_file,
        "text_col": text_col,
        "n_topics": n_topics,
        "max_rows": max_rows,
        "visual_nodes": visual_nodes,
        "min_sim": min_sim,
        "rel_topic_entity": rel_topic_entity,
        "rel_entity_keyword": rel_entity_keyword,
        "rel_keyword_sentiment": rel_keyword_sentiment,
        "rel_topic_sentiment": rel_topic_sentiment,
        "sentiment_filter": sentiment_filter,
    }


# =========================================================
# DATA PROCESSING
# =========================================================
def process_upload(uploaded_file, text_col, max_rows):
    """Process uploaded CSV file."""
    if uploaded_file is None:
        return False

    try:
        df = pd.read_csv(uploaded_file)
        if df.empty:
            st.error("Dataset is empty.")
            return False

        if text_col not in df.columns:
            st.error(f"Column '{text_col}' not found.")
            return False

        limit = max(50, int(max_rows))
        st.session_state.df = df.head(limit).copy()
        add_log(f"✅ Data uploaded: {len(st.session_state.df)} rows")
        return True
    except Exception as e:
        st.error(f"Error uploading data: {str(e)}")
        return False


def run_topic_modeling(text_col, n_topics):
    """Execute topic modeling."""
    if st.session_state.df is None:
        st.error("Please upload data first.")
        return False

    try:
        with st.spinner("🔄 Running Topic Modeling..."):
            df = st.session_state.df.copy()
            df["clean_text"] = df[text_col].apply(clean_text)
            df["sentiment"] = df["clean_text"].apply(sentiment_rule)
            df = df[df["clean_text"].str.len() > 0].copy()

            if len(df) < 3:
                st.error("Not enough text data for topic modeling.")
                return False

            n_topics = min(max(2, int(n_topics)), len(df))
            vectorizer = TfidfVectorizer(max_features=900, ngram_range=(1, 2), stop_words=list(STOPWORDS))
            X = vectorizer.fit_transform(df["clean_text"])

            model = KMeans(n_clusters=n_topics, random_state=42, n_init=10)
            labels = model.fit_predict(X)
            df["topic_cluster"] = labels

            terms = np.array(vectorizer.get_feature_names_out())
            rows = []
            for c in sorted(np.unique(labels)):
                mask = labels == c
                subset = df[mask]
                scores = np.asarray(X[mask].mean(axis=0)).ravel()
                top_idx = scores.argsort()[::-1][:10]
                keywords = [terms[i] for i in top_idx if scores[i] > 0 and terms[i] not in STOPWORDS]
                label = make_topic_label(keywords)
                rows.append({
                    "topic": f"Topic {c + 1}",
                    "topic_label": label,
                    "keywords": ", ".join(keywords[:8]),
                    "jumlah_opini": len(subset),
                    "sentiment_dominan": subset["sentiment"].value_counts().idxmax()
                })

            st.session_state.df_processed = df
            st.session_state.vectorizer = vectorizer
            st.session_state.X_tfidf = X
            st.session_state.topic_df = pd.DataFrame(rows)
            add_log(f"✅ Topic Modeling completed: {n_topics} topics extracted")
            return True
    except Exception as e:
        st.error(f"Error in topic modeling: {str(e)}")
        return False


def make_topic_label(keywords):
    """Create topic label from keywords."""
    selected = []
    for k in keywords:
        parts = k.split()
        if len(parts) >= 2 or len(k) >= 6:
            cleaned = title_case(k, 4)
            if cleaned and cleaned not in selected:
                selected.append(cleaned)
        if len(selected) >= 3:
            break
    if not selected:
        selected = [title_case(k, 3) for k in keywords[:3]]
    return " ".join(selected[:2]) if selected else "Opinion Topic"


def lock_topic(selected_topic_idx):
    """Lock a topic for focused graph."""
    if st.session_state.topic_df.empty:
        st.error("No topics available. Run Topic Modeling first.")
        return False

    try:
        row = st.session_state.topic_df.iloc[selected_topic_idx]
        st.session_state.selected_topic_id = selected_topic_idx
        st.session_state.selected_topic_row = row
        extract_entities_and_triples(row)
        add_log(f"✅ Topic locked: {row['topic']} — {row['topic_label']}")
        return True
    except Exception as e:
        st.error(f"Error locking topic: {str(e)}")
        return False


def get_topic_subset(sentiment_filter="All Sentiments"):
    """Get data for selected topic."""
    if st.session_state.df_processed is None or st.session_state.selected_topic_id is None:
        return pd.DataFrame()

    df_topic = st.session_state.df_processed[
        st.session_state.df_processed["topic_cluster"] == st.session_state.selected_topic_id
    ].copy()

    if sentiment_filter != "All Sentiments":
        df_topic = df_topic[df_topic["sentiment"] == sentiment_filter].copy()

    return df_topic


def count_term(texts, term):
    """Count occurrences of term in texts."""
    return sum(1 for t in texts if str(term).lower() in str(t).lower())


def infer_keyword_sentiment(df_topic, keyword_name):
    """Infer sentiment for a keyword."""
    term = str(keyword_name).lower()
    subset = df_topic[df_topic["clean_text"].str.contains(re.escape(term.split()[0]), na=False)]
    if subset.empty:
        return df_topic["sentiment"].value_counts().idxmax()
    return subset["sentiment"].value_counts().idxmax()


def extract_entities_and_triples(row):
    """Extract entities and triples from topic."""
    df_topic = get_topic_subset()
    texts = df_topic["clean_text"].tolist()

    if not texts:
        return

    vectorizer = TfidfVectorizer(max_features=400, ngram_range=(1, 2), stop_words=list(STOPWORDS))
    X = vectorizer.fit_transform(texts)
    terms = np.array(vectorizer.get_feature_names_out())
    scores = np.asarray(X.mean(axis=0)).ravel()
    order = scores.argsort()[::-1]

    top_terms = [terms[i] for i in order if scores[i] > 0]
    entities_raw = []
    keywords_raw = []

    for t in top_terms:
        if len(entities_raw) < 4 and (len(t) >= 6 or " " in t):
            if not any(t in x or x in t for x in entities_raw):
                entities_raw.append(t)
        elif len(keywords_raw) < 7:
            if t not in keywords_raw and t not in entities_raw:
                keywords_raw.append(t)
        if len(entities_raw) >= 4 and len(keywords_raw) >= 7:
            break

    if len(entities_raw) < 4:
        entities_raw = top_terms[:4]
        keywords_raw = top_terms[4:11]

    rows = []
    for t in entities_raw:
        rows.append({
            "type": "Entity",
            "name": title_case(t, 3),
            "source_term": t,
            "jumlah_opini": count_term(texts, t)
        })
    for t in keywords_raw:
        rows.append({
            "type": "Keyword",
            "name": title_case(t, 3),
            "source_term": t,
            "jumlah_opini": count_term(texts, t)
        })

    st.session_state.entities_df = pd.DataFrame(rows)

    triples = []
    topic = row["topic_label"]
    entity_names = st.session_state.entities_df[st.session_state.entities_df["type"] == "Entity"]["name"].tolist()
    keyword_names = st.session_state.entities_df[st.session_state.entities_df["type"] == "Keyword"]["name"].tolist()

    for e in entity_names:
        triples.append({"subject": topic, "relation": "membahas", "object": e})
    for i, kw in enumerate(keyword_names):
        if entity_names:
            triples.append({
                "subject": entity_names[i % len(entity_names)],
                "relation": "memiliki",
                "object": kw
            })
    for kw in keyword_names:
        sent = infer_keyword_sentiment(df_topic, kw)
        triples.append({"subject": kw, "relation": "mengarah ke", "object": sent})

    st.session_state.triples_df = pd.DataFrame(triples)


# =========================================================
# GRAPH VISUALIZATION
# =========================================================
def build_graph_data(sentiment_filter, rel_topic_entity, rel_entity_keyword, rel_keyword_sentiment, rel_topic_sentiment):
    """Build graph structure."""
    df_topic = get_topic_subset(sentiment_filter)

    if df_topic.empty or st.session_state.entities_df.empty:
        return None, None, None

    entity_rows = st.session_state.entities_df[
        st.session_state.entities_df["type"] == "Entity"
    ].head(4).to_dict("records")

    keyword_rows = st.session_state.entities_df[
        st.session_state.entities_df["type"] == "Keyword"
    ].head(7).to_dict("records")

    sentiment_counts = df_topic["sentiment"].value_counts().to_dict()

    topic_text = wrap_label(f"Topic\n{st.session_state.selected_topic_row['topic_label']}", 22, 4)

    G = nx.DiGraph()
    nodes_data = []
    edges_data = []

    # Add topic node
    G.add_node(topic_text, node_type="topic")
    nodes_data.append({
        "id": topic_text,
        "label": topic_text,
        "type": "topic",
        "color": NODE_COLORS["topic"],
        "size": 40,
        "title": f"Topic: {st.session_state.selected_topic_row['topic_label']}"
    })

    # Add entity nodes
    entity_nodes = []
    for i, row in enumerate(entity_rows):
        node = wrap_label(f"{row['name']}\n({row['jumlah_opini']} opini)", 16, 3)
        G.add_node(node, node_type="entity")
        entity_nodes.append((node, row))
        nodes_data.append({
            "id": node,
            "label": node,
            "type": "entity",
            "color": NODE_COLORS["entity"],
            "size": 35,
            "title": f"Entity: {row['name']}"
        })

    # Add keyword nodes
    keyword_nodes = []
    for i, row in enumerate(keyword_rows):
        node = wrap_label(f"{row['name']}\n({row['jumlah_opini']} opini)", 15, 3)
        G.add_node(node, node_type="keyword")
        keyword_nodes.append((node, row, i % len(entity_nodes) if entity_nodes else 0))
        nodes_data.append({
            "id": node,
            "label": node,
            "type": "keyword",
            "color": NODE_COLORS["keyword"],
            "size": 30,
            "title": f"Keyword: {row['name']}"
        })

    # Add sentiment nodes
    sentiment_nodes = {}
    for sent in ["Positive", "Neutral", "Negative"]:
        if sent in sentiment_counts:
            node = wrap_label(f"{sent}\n({sentiment_counts[sent]} opini)", 15, 3)
            G.add_node(node, node_type="sentiment")
            sentiment_nodes[sent] = node
            color_key = sent.lower()
            nodes_data.append({
                "id": node,
                "label": node,
                "type": "sentiment",
                "color": NODE_COLORS.get(color_key, "#999"),
                "size": 32,
                "title": f"Sentiment: {sent}"
            })

    # Add edges
    if rel_topic_entity:
        for ent_node, _ in entity_nodes:
            G.add_edge(topic_text, ent_node, relation="membahas")
            edges_data.append({
                "from": topic_text,
                "to": ent_node,
                "label": "membahas",
                "color": {"color": "#111827"},
                "arrows": "to"
            })

    if rel_entity_keyword:
        for kw_node, _, parent_idx in keyword_nodes:
            if entity_nodes:
                parent = entity_nodes[parent_idx][0]
                G.add_edge(parent, kw_node, relation="memiliki")
                edges_data.append({
                    "from": parent,
                    "to": kw_node,
                    "label": "memiliki",
                    "color": {"color": "#475569"},
                    "arrows": "to"
                })

    if rel_keyword_sentiment:
        for kw_node, row, _ in keyword_nodes:
            sent = infer_keyword_sentiment(df_topic, row["source_term"])
            if sent in sentiment_nodes:
                G.add_edge(kw_node, sentiment_nodes[sent], relation="mengarah ke")
                edges_data.append({
                    "from": kw_node,
                    "to": sentiment_nodes[sent],
                    "label": "mengarah ke",
                    "color": {"color": "#64748b"},
                    "arrows": "to"
                })

    if rel_topic_sentiment:
        dominant = df_topic["sentiment"].value_counts().idxmax()
        if dominant in sentiment_nodes:
            G.add_edge(topic_text, sentiment_nodes[dominant], relation="dominan")
            edges_data.append({
                "from": topic_text,
                "to": sentiment_nodes[dominant],
                "label": "dominan",
                "color": {"color": "#0f766e"},
                "arrows": "to"
            })

    return G, nodes_data, edges_data


def render_pyvis_graph(nodes_data, edges_data):
    """Render interactive graph using Pyvis."""
    try:
        G = nx.DiGraph()

        # Add nodes
        for node in nodes_data:
            G.add_node(node["id"], label=node["label"], color=node["color"], size=node["size"])

        # Add edges
        for edge in edges_data:
            G.add_edge(edge["from"], edge["to"], label=edge["label"])

        # Configure Pyvis
        config = Config(
            directed=True,
            physics=True,
            smooth={"type": "continuous"},
            height=600,
            width="100%",
        )

        return agraph(
            nodes=nodes_data,
            edges=edges_data,
            config=config,
        )
    except Exception as e:
        st.error(f"Error rendering graph: {str(e)}")
        return None


# =========================================================
# TAB: DATA & CLEANING
# =========================================================
def tab_data_cleaning():
    """Data and Cleaning tab."""
    if st.session_state.df is None:
        st.info("📤 Upload CSV file from sidebar to get started.")
        return

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.markdown(f"""
        <div class="bg-blue-50 border-l-4 border-blue-400 p-4 rounded">
            <p class="text-xs text-blue-600 font-semibold">ROWS</p>
            <p class="text-2xl font-bold text-blue-900">{len(st.session_state.df)}</p>
        </div>
        """, unsafe_allow_html=True)
    with col2:
        st.markdown(f"""
        <div class="bg-green-50 border-l-4 border-green-400 p-4 rounded">
            <p class="text-xs text-green-600 font-semibold">COLUMNS</p>
            <p class="text-2xl font-bold text-green-900">{len(st.session_state.df.columns)}</p>
        </div>
        """, unsafe_allow_html=True)
    with col3:
        st.markdown(f"""
        <div class="bg-yellow-50 border-l-4 border-yellow-400 p-4 rounded">
            <p class="text-xs text-yellow-600 font-semibold">STATUS</p>
            <p class="text-lg font-bold text-yellow-900">✅ Loaded</p>
        </div>
        """, unsafe_allow_html=True)
    with col4:
        st.markdown(f"""
        <div class="bg-purple-50 border-l-4 border-purple-400 p-4 rounded">
            <p class="text-xs text-purple-600 font-semibold">FILE SIZE</p>
            <p class="text-lg font-bold text-purple-900">{st.session_state.df.memory_usage(deep=True).sum() / 1024:.1f} KB</p>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("#### 📊 Data Preview")
    st.dataframe(st.session_state.df.head(20), use_container_width=True, height=400)

    if st.session_state.df_processed is not None:
        st.markdown("#### 🧹 Cleaned Data")
        st.dataframe(
            st.session_state.df_processed[["clean_text", "sentiment", "topic_cluster"]].head(20),
            use_container_width=True,
            height=400
        )


# =========================================================
# TAB: TOPIC MODELING
# =========================================================
def tab_topic_modeling():
    """Topic Modeling tab."""
    if st.session_state.topic_df.empty:
        st.info("Run Topic Modeling from sidebar to extract topics.")
        return

    st.markdown("#### 📌 Extracted Topics")

    for idx, (_, row) in enumerate(st.session_state.topic_df.iterrows()):
        col1, col2 = st.columns([3, 1])
        with col1:
            st.markdown(f"""
            <div class="bg-white border border-gray-200 rounded-lg p-4 mb-3 hover:shadow-md transition">
                <div class="flex items-start justify-between mb-2">
                    <div>
                        <h3 class="font-bold text-slate-900">{row['topic']}</h3>
                        <p class="text-sm text-slate-600 font-semibold">{row['topic_label']}</p>
                    </div>
                    <span class="inline-block bg-blue-100 text-blue-800 px-3 py-1 rounded-full text-xs font-semibold">
                        {row['jumlah_opini']} opini
                    </span>
                </div>
                <p class="text-xs text-slate-500 mb-2">Keywords: {row['keywords']}</p>
                <div class="flex items-center gap-2">
                    <span class="text-xs text-slate-600">Sentiment Dominan:</span>
                    {sentiment_badge(row['sentiment_dominan'])}
                </div>
            </div>
            """, unsafe_allow_html=True)
        with col2:
            if st.button("🔒 Lock", key=f"lock_{idx}", use_container_width=True):
                if lock_topic(idx):
                    st.success(f"✅ {row['topic']} locked!")
                    st.rerun()


# =========================================================
# TAB: GRAPH VISUALIZATION
# =========================================================
def tab_graph_visualization(sentiment_filter, rel_topic_entity, rel_entity_keyword, rel_keyword_sentiment, rel_topic_sentiment):
    """Graph Visualization tab."""
    if st.session_state.selected_topic_id is None:
        st.info("🔒 Lock a topic from Topic Modeling tab first.")
        return

    if st.session_state.entities_df.empty:
        st.info("Extract entities by locking a topic first.")
        return

    G, nodes_data, edges_data = build_graph_data(
        sentiment_filter,
        rel_topic_entity,
        rel_entity_keyword,
        rel_keyword_sentiment,
        rel_topic_sentiment
    )

    if G is None:
        st.error("Cannot build graph with current settings.")
        return

    st.markdown("#### 🕸️ Interactive Knowledge Graph")
    render_pyvis_graph(nodes_data, edges_data)

    # Graph metrics
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("🟢 Nodes", G.number_of_nodes())
    with col2:
        st.metric("🔗 Edges", G.number_of_edges())
    with col3:
        st.metric("📊 Density", f"{nx.density(G):.3f}")
    with col4:
        st.metric("📝 Source Opinions", len(get_topic_subset(sentiment_filter)))


# =========================================================
# TAB: METRICS & INFO
# =========================================================
def tab_metrics_info():
    """Metrics and Info tab."""
    if st.session_state.selected_topic_id is None:
        st.info("Lock a topic to view metrics.")
        return

    df_topic = get_topic_subset()

    st.markdown("#### 📈 Knowledge Graph Metrics")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown(f"""
        <div class="bg-gradient-to-br from-blue-50 to-blue-100 border border-blue-200 rounded-lg p-4">
            <p class="text-xs text-blue-600 font-semibold uppercase">Locked Topic</p>
            <p class="text-lg font-bold text-blue-900 mt-1">{st.session_state.selected_topic_row['topic']}</p>
            <p class="text-xs text-blue-700 mt-1">{st.session_state.selected_topic_row['topic_label']}</p>
        </div>
        """, unsafe_allow_html=True)
    with col2:
        st.markdown(f"""
        <div class="bg-gradient-to-br from-green-50 to-green-100 border border-green-200 rounded-lg p-4">
            <p class="text-xs text-green-600 font-semibold uppercase">Entities Extracted</p>
            <p class="text-lg font-bold text-green-900 mt-1">
                {len(st.session_state.entities_df[st.session_state.entities_df['type'] == 'Entity'])}
            </p>
        </div>
        """, unsafe_allow_html=True)
    with col3:
        st.markdown(f"""
        <div class="bg-gradient-to-br from-purple-50 to-purple-100 border border-purple-200 rounded-lg p-4">
            <p class="text-xs text-purple-600 font-semibold uppercase">Keywords Extracted</p>
            <p class="text-lg font-bold text-purple-900 mt-1">
                {len(st.session_state.entities_df[st.session_state.entities_df['type'] == 'Keyword'])}
            </p>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("#### 🎭 Sentiment Distribution")
    sentiment_dist = df_topic["sentiment"].value_counts()
    col1, col2 = st.columns([2, 1])
    with col1:
        fig = go.Figure(data=[
            go.Bar(
                x=sentiment_dist.index,
                y=sentiment_dist.values,
                marker=dict(
                    color=["#22a857", "#f59e0b", "#e5252a"],
                    line=dict(color="white", width=2)
                ),
                text=sentiment_dist.values,
                textposition="auto",
            )
        ])
        fig.update_layout(
            xaxis_title="Sentiment",
            yaxis_title="Count",
            height=300,
            showlegend=False,
            hovermode="x unified",
        )
        st.plotly_chart(fig, use_container_width=True)
    with col2:
        st.markdown("**Breakdown:**")
        for sent, count in sentiment_dist.items():
            pct = (count / len(df_topic) * 100)
            st.markdown(f"{sentiment_badge(sent)} **{count}** ({pct:.1f}%)", unsafe_allow_html=True)

    st.markdown("#### 📋 Entities")
    entities = st.session_state.entities_df[st.session_state.entities_df["type"] == "Entity"]
    st.dataframe(entities, use_container_width=True)

    st.markdown("#### 🔑 Keywords")
    keywords = st.session_state.entities_df[st.session_state.entities_df["type"] == "Keyword"]
    st.dataframe(keywords, use_container_width=True)

    st.markdown("#### 🔗 Triples (RDF-like)")
    if not st.session_state.triples_df.empty:
        st.dataframe(st.session_state.triples_df, use_container_width=True)


# =========================================================
# TAB: LOGS
# =========================================================
def tab_logs():
    """System logs tab."""
    st.markdown("#### 📜 System Logs")

    if not st.session_state.logs:
        st.info("No logs yet. Start by uploading data.")
        return

    log_text = "\n".join(st.session_state.logs[-50:])
    st.markdown(f"""
    <div class="bg-slate-900 text-slate-100 p-4 rounded-lg font-mono text-xs overflow-auto" style="max-height: 500px;">
    <pre>{log_text}</pre>
    </div>
    """, unsafe_allow_html=True)

    if st.button("🗑️ Clear Logs", use_container_width=False):
        st.session_state.logs = []
        st.rerun()


# =========================================================
# MAIN APP
# =========================================================
def main():
    """Main application."""
    inject_tailwind()
    render_header()

    # Sidebar controls
    sidebar_controls = render_sidebar()

    # Process upload
    if sidebar_controls["uploaded_file"] is not None:
        if process_upload(
            sidebar_controls["uploaded_file"],
            sidebar_controls["text_col"],
            sidebar_controls["max_rows"]
        ):
            st.rerun()

    # Workflow buttons in sidebar
    st.sidebar.markdown("<p class='text-sm font-semibold text-slate-900 mt-8'>⚡ Quick Actions</p>", unsafe_allow_html=True)
    col1, col2 = st.sidebar.columns(2)
    with col1:
        if st.button("🚀 Topic Modeling", use_container_width=True):
            if run_topic_modeling(sidebar_controls["text_col"], sidebar_controls["n_topics"]):
                st.rerun()
    with col2:
        if st.button("🔨 Build Graph", use_container_width=True):
            if st.session_state.selected_topic_id is not None:
                st.session_state.graph_built = True
                add_log("✅ Knowledge Graph built successfully.")
                st.rerun()
            else:
                st.error("Lock a topic first!")

    # Main tabs
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "📊 Data & Cleaning",
        "📌 Topic Modeling",
        "🕸️ Graph Visualization",
        "📈 Metrics & Info",
        "📜 Logs"
    ])

    with tab1:
        tab_data_cleaning()

    with tab2:
        tab_topic_modeling()

    with tab3:
        if st.session_state.graph_built:
            tab_graph_visualization(
                sidebar_controls["sentiment_filter"],
                sidebar_controls["rel_topic_entity"],
                sidebar_controls["rel_entity_keyword"],
                sidebar_controls["rel_keyword_sentiment"],
                sidebar_controls["rel_topic_sentiment"]
            )
        else:
            st.info("📌 Lock a topic and click 'Build Graph' to visualize.")

    with tab4:
        tab_metrics_info()

    with tab5:
        tab_logs()


if __name__ == "__main__":
    main()
