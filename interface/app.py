"""
app.py — Interface web ImmoAsk IA (Streamlit)
Dashboard complet : recherche semantique, stats, annonces, synchronisation.

Installation : pip install streamlit plotly
Lancement    : streamlit run interface/app.py
"""
import sys
import os
import streamlit as st
import pandas as pd
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ── Config page ───────────────────────────────────────────────
st.set_page_config(
    page_title="ImmoAsk IA",
    page_icon="🏠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── CSS personnalise ──────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Syne:wght@400;600;700;800&family=Inter:wght@300;400;500&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

/* Fond principal */
.stApp {
    background: #0a0f1e;
    color: #e8eaf0;
}

/* Sidebar */
[data-testid="stSidebar"] {
    background: #0f1628 !important;
    border-right: 1px solid #1e2a4a;
}

/* Titres */
h1, h2, h3 {
    font-family: 'Syne', sans-serif !important;
    color: #ffffff !important;
}

/* Metric cards */
[data-testid="metric-container"] {
    background: linear-gradient(135deg, #111827, #1a2340);
    border: 1px solid #1e3a5f;
    border-radius: 12px;
    padding: 16px !important;
}

[data-testid="metric-container"] label {
    color: #7c8db0 !important;
    font-size: 0.75rem !important;
    text-transform: uppercase;
    letter-spacing: 0.1em;
}

[data-testid="metric-container"] [data-testid="stMetricValue"] {
    color: #60a5fa !important;
    font-family: 'Syne', sans-serif !important;
    font-size: 2rem !important;
    font-weight: 700 !important;
}

/* Boutons */
.stButton > button {
    background: linear-gradient(135deg, #1d4ed8, #2563eb) !important;
    color: white !important;
    border: none !important;
    border-radius: 8px !important;
    font-family: 'Syne', sans-serif !important;
    font-weight: 600 !important;
    padding: 0.5rem 1.5rem !important;
    transition: all 0.2s ease !important;
}
.stButton > button:hover {
    transform: translateY(-1px);
    box-shadow: 0 4px 15px rgba(37, 99, 235, 0.4) !important;
}

/* Inputs */
.stTextInput > div > div > input,
.stSelectbox > div > div,
.stNumberInput > div > div > input {
    background: #111827 !important;
    border: 1px solid #1e3a5f !important;
    border-radius: 8px !important;
    color: #e8eaf0 !important;
}

/* Cards annonces */
.annonce-card {
    background: linear-gradient(135deg, #111827, #1a2340);
    border: 1px solid #1e3a5f;
    border-radius: 14px;
    padding: 1.2rem 1.5rem;
    margin-bottom: 1rem;
    transition: all 0.2s ease;
    position: relative;
    overflow: hidden;
}
.annonce-card:before {
    content: '';
    position: absolute;
    top: 0; left: 0;
    width: 4px; height: 100%;
    background: linear-gradient(180deg, #2563eb, #7c3aed);
    border-radius: 4px 0 0 4px;
}
.annonce-card:hover {
    border-color: #2563eb;
    transform: translateY(-2px);
    box-shadow: 0 8px 25px rgba(37,99,235,0.15);
}
.annonce-titre {
    font-family: 'Syne', sans-serif;
    font-size: 1rem;
    font-weight: 700;
    color: #ffffff;
    margin-bottom: 0.4rem;
}
.annonce-meta {
    font-size: 0.8rem;
    color: #7c8db0;
    margin-bottom: 0.3rem;
}
.annonce-prix {
    font-family: 'Syne', sans-serif;
    font-size: 1.1rem;
    font-weight: 700;
    color: #34d399;
}
.badge {
    display: inline-block;
    padding: 2px 10px;
    border-radius: 20px;
    font-size: 0.7rem;
    font-weight: 600;
    margin-right: 4px;
    text-transform: uppercase;
    letter-spacing: 0.05em;
}
.badge-vente    { background: #1e3a5f; color: #60a5fa; }
.badge-location { background: #1a3a2a; color: #34d399; }
.badge-source   { background: #2a1a3a; color: #a78bfa; }
.score-bar {
    height: 4px;
    background: linear-gradient(90deg, #2563eb, #7c3aed);
    border-radius: 2px;
    margin-top: 8px;
}

/* Header */
.main-header {
    background: linear-gradient(135deg, #0f1628 0%, #111827 100%);
    border-bottom: 1px solid #1e3a5f;
    padding: 1.5rem 2rem;
    margin: -1rem -1rem 2rem -1rem;
}
.logo-text {
    font-family: 'Syne', sans-serif;
    font-size: 1.8rem;
    font-weight: 800;
    background: linear-gradient(135deg, #60a5fa, #a78bfa);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    display: inline-block;
}
.divider {
    height: 1px;
    background: linear-gradient(90deg, transparent, #1e3a5f, transparent);
    margin: 1.5rem 0;
}

/* Dataframe */
[data-testid="stDataFrame"] {
    background: #111827 !important;
    border-radius: 10px;
    border: 1px solid #1e3a5f;
}

/* Tabs */
.stTabs [data-baseweb="tab-list"] {
    background: #0f1628;
    border-radius: 10px;
    padding: 4px;
    gap: 4px;
}
.stTabs [data-baseweb="tab"] {
    background: transparent !important;
    color: #7c8db0 !important;
    border-radius: 8px !important;
    font-family: 'Syne', sans-serif !important;
    font-weight: 600 !important;
}
.stTabs [aria-selected="true"] {
    background: #1d4ed8 !important;
    color: white !important;
}

/* Scrollbar */
::-webkit-scrollbar { width: 6px; }
::-webkit-scrollbar-track { background: #0a0f1e; }
::-webkit-scrollbar-thumb { background: #1e3a5f; border-radius: 3px; }
</style>
""", unsafe_allow_html=True)


# ── Connexion DB ──────────────────────────────────────────────
@st.cache_resource
def get_db():
    from scrapers.database import Database
    return Database()

@st.cache_data(ttl=60)
def get_stats():
    db = get_db()
    return db.stats()

@st.cache_data(ttl=30)
def get_annonces(limit=500):
    db = get_db()
    annonces = db.get_all()
    return pd.DataFrame(annonces) if annonces else pd.DataFrame()

def recherche_semantique(requete: str, n: int = 10, **filtres):
    try:
        from vectorisation.vector_store import VectorStore
        from vectorisation.search import RechercheImmoAsk
        db = get_db()
        vs = VectorStore()
        moteur = RechercheImmoAsk(db=db, vector_store=vs)
        return moteur.rechercher(requete, n=n, **filtres)
    except Exception as e:
        st.error(f"Erreur recherche : {e}")
        return []


# ── SIDEBAR ───────────────────────────────────────────────────
with st.sidebar:
    st.markdown('<div class="logo-text">ImmoAsk IA</div>', unsafe_allow_html=True)
    st.markdown('<p style="color:#7c8db0;font-size:0.8rem;margin-top:-0.5rem;">Plateforme IA immobilier Togo</p>', unsafe_allow_html=True)
    st.markdown('<div class="divider"></div>', unsafe_allow_html=True)

    page = st.radio(
        "Navigation",
        ["🔍 Recherche", "📊 Dashboard", "📋 Annonces", "🔄 Synchronisation"],
        label_visibility="collapsed"
    )

    st.markdown('<div class="divider"></div>', unsafe_allow_html=True)

    # Stats rapides
    try:
        stats = get_stats()
        st.metric("Annonces en base", f"{stats['total']:,}")
        st.metric("A synchroniser", f"{stats['non_synced']:,}")
    except Exception:
        st.warning("Base non connectee")

    st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
    st.markdown('<p style="color:#7c8db0;font-size:0.7rem;text-align:center;">ImmoAsk IA v1.0 • Togo</p>', unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════
# PAGE : RECHERCHE SEMANTIQUE
# ══════════════════════════════════════════════════════════════
if page == "🔍 Recherche":
    st.markdown("## Recherche intelligente")
    st.markdown('<p style="color:#7c8db0;">Decrivez le bien que vous cherchez en langage naturel</p>', unsafe_allow_html=True)

    col1, col2 = st.columns([3, 1])
    with col1:
        requete = st.text_input(
            "Votre recherche",
            placeholder="Ex: villa 4 chambres avec jardin a louer a Lome pas cher...",
            label_visibility="collapsed"
        )
    with col2:
        n_resultats = st.selectbox("Resultats", [5, 10, 20], label_visibility="collapsed")

    # Filtres avances
    with st.expander("Filtres avances"):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            filtre_ville = st.selectbox("Ville", ["Toutes", "Lome", "Kara", "Sokode", "Atakpame", "Kpalime"])
        with c2:
            filtre_type = st.selectbox("Type", ["Tous", "maison", "appartement", "terrain", "bureau"])
        with c3:
            filtre_trans = st.selectbox("Transaction", ["Toutes", "vente", "location"])
        with c4:
            prix_max = st.number_input("Prix max (FCFA)", value=0, step=1000000)

    if requete:
        with st.spinner("Recherche en cours..."):
            filtres = {}
            if filtre_ville != "Toutes":    filtres["ville"]       = filtre_ville
            if filtre_type != "Tous":       filtres["type_bien"]   = filtre_type
            if filtre_trans != "Toutes":    filtres["transaction"] = filtre_trans
            if prix_max > 0:                filtres["prix_max"]    = float(prix_max)

            resultats = recherche_semantique(requete, n=n_resultats, **filtres)

        if resultats:
            st.markdown(f'<p style="color:#7c8db0;margin-bottom:1rem;">{len(resultats)} resultat(s) trouve(s)</p>', unsafe_allow_html=True)
            for r in resultats:
                score = r.get("score_similarite", 0)
                prix  = r.get("prix")
                trans = r.get("type_transaction") or r.get("transaction") or ""
                badge_trans = f'<span class="badge badge-{"vente" if trans=="vente" else "location"}">{trans}</span>'
                badge_src   = f'<span class="badge badge-source">{r.get("source","")}</span>'
                desc = (r.get("description") or "")[:150]
                url  = r.get("url", "#")

                st.markdown(f"""
                <div class="annonce-card">
                    <div class="annonce-titre">{r.get("titre","Sans titre")}</div>
                    <div class="annonce-meta">
                        {badge_trans} {badge_src}
                        &nbsp;📍 {r.get("quartier") or r.get("ville") or "?"}&nbsp;&nbsp;
                        🏠 {r.get("type_bien","?")} &nbsp;
                        {"📐 " + str(int(r.get("surface",0))) + "m²" if r.get("surface") else ""}
                        {"&nbsp; 🛏 " + str(r.get("nb_chambres")) + " ch." if r.get("nb_chambres") else ""}
                    </div>
                    <div class="annonce-prix">{f"{prix:,.0f} FCFA" if prix else "Prix N/A"}</div>
                    <div class="annonce-meta" style="margin-top:6px;">{desc}</div>
                    <div class="score-bar" style="width:{int(score*100)}%"></div>
                    <div style="margin-top:4px;">
                        <a href="{url}" target="_blank" style="color:#60a5fa;font-size:0.75rem;text-decoration:none;">
                            Voir l'annonce → &nbsp; Score: {score:.0%}
                        </a>
                    </div>
                </div>
                """, unsafe_allow_html=True)
        else:
            st.info("Aucun resultat. Lance d'abord la vectorisation.")


# ══════════════════════════════════════════════════════════════
# PAGE : DASHBOARD
# ══════════════════════════════════════════════════════════════
elif page == "📊 Dashboard":
    st.markdown("## Dashboard")

    try:
        stats = get_stats()
        df    = get_annonces()

        # KPIs
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Total annonces",   f"{stats['total']:,}")
        c2.metric("A synchroniser",   f"{stats['non_synced']:,}")
        c3.metric("Sources actives",  len(stats.get("par_source", {})))
        synced = stats["total"] - stats["non_synced"]
        c4.metric("Synchronisees",    f"{synced:,}")

        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)

        if not df.empty:
            import plotly.express as px
            import plotly.graph_objects as go

            COLORS = ["#2563eb", "#7c3aed", "#059669", "#dc2626", "#d97706"]
            LAYOUT = dict(
                paper_bgcolor="#111827",
                plot_bgcolor="#111827",
                font=dict(color="#7c8db0", family="Inter"),
                margin=dict(t=30, b=20, l=20, r=20),
            )

            col1, col2 = st.columns(2)

            # Graphe par source
            with col1:
                st.markdown("#### Par source")
                src = df["source"].value_counts().reset_index()
                src.columns = ["source", "count"]
                fig = px.pie(src, values="count", names="source",
                             color_discrete_sequence=COLORS, hole=0.6)
                fig.update_layout(**LAYOUT)
                fig.update_traces(textfont_color="white")
                st.plotly_chart(fig, use_container_width=True)

            # Graphe par type de bien
            with col2:
                st.markdown("#### Par type de bien")
                typ = df["type_bien"].value_counts().head(6).reset_index()
                typ.columns = ["type", "count"]
                fig2 = px.bar(typ, x="type", y="count",
                              color_discrete_sequence=["#2563eb"])
                fig2.update_layout(**LAYOUT)
                st.plotly_chart(fig2, use_container_width=True)

            col3, col4 = st.columns(2)

            # Top villes
            with col3:
                st.markdown("#### Top villes")
                villes = df[df["ville"].notna()]["ville"].value_counts().head(8).reset_index()
                villes.columns = ["ville", "count"]
                fig3 = px.bar(villes, x="count", y="ville", orientation="h",
                              color_discrete_sequence=["#7c3aed"])
                fig3.update_layout(**LAYOUT)
                st.plotly_chart(fig3, use_container_width=True)

            # Distribution prix
            with col4:
                st.markdown("#### Distribution des prix")
                df_prix = df[df["prix"].notna() & (df["prix"] > 0) & (df["prix"] < 500_000_000)]
                if not df_prix.empty:
                    fig4 = px.histogram(df_prix, x="prix", nbins=30,
                                        color_discrete_sequence=["#059669"])
                    fig4.update_layout(**LAYOUT)
                    st.plotly_chart(fig4, use_container_width=True)

    except Exception as e:
        st.error(f"Erreur dashboard : {e}")
        st.info("Lance d'abord : python main.py coinafrique --pages 3")


# ══════════════════════════════════════════════════════════════
# PAGE : ANNONCES
# ══════════════════════════════════════════════════════════════
elif page == "📋 Annonces":
    st.markdown("## Annonces")

    df = get_annonces()

    if df.empty:
        st.info("Aucune annonce en base.")
    else:
        # Filtres
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            sources = ["Toutes"] + list(df["source"].dropna().unique())
            src_f = st.selectbox("Source", sources)
        with c2:
            types = ["Tous"] + list(df["type_bien"].dropna().unique())
            type_f = st.selectbox("Type de bien", types)
        with c3:
            trans = ["Toutes", "vente", "location"]
            trans_f = st.selectbox("Transaction", trans)
        with c4:
            search_f = st.text_input("Rechercher dans les titres", placeholder="ex: duplex")

        # Appliquer filtres
        df_f = df.copy()
        if src_f   != "Toutes": df_f = df_f[df_f["source"]           == src_f]
        if type_f  != "Tous":   df_f = df_f[df_f["type_bien"]        == type_f]
        if trans_f != "Toutes": df_f = df_f[df_f["type_transaction"] == trans_f]
        if search_f:
            df_f = df_f[df_f["titre"].fillna("").str.contains(search_f, case=False)]

        st.markdown(f'<p style="color:#7c8db0;">{len(df_f)} annonce(s)</p>', unsafe_allow_html=True)

        # Tableau
        cols_affichage = ["titre", "type_bien", "type_transaction", "prix",
                          "ville", "quartier", "surface", "nb_chambres", "source"]
        cols_dispo = [c for c in cols_affichage if c in df_f.columns]
        st.dataframe(
            df_f[cols_dispo].head(200),
            use_container_width=True,
            hide_index=True,
            column_config={
                "prix": st.column_config.NumberColumn("Prix FCFA", format="%,.0f"),
                "surface": st.column_config.NumberColumn("Surface m²", format="%.0f"),
            }
        )

        # Export CSV
        csv = df_f[cols_dispo].to_csv(index=False, encoding="utf-8-sig")
        st.download_button(
            "Telecharger CSV",
            data=csv,
            file_name=f"annonces_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
            mime="text/csv",
        )


# ══════════════════════════════════════════════════════════════
# PAGE : SYNCHRONISATION
# ══════════════════════════════════════════════════════════════
elif page == "🔄 Synchronisation":
    st.markdown("## Synchronisation")

    try:
        stats = get_stats()
        c1, c2, c3 = st.columns(3)
        c1.metric("Total en base",    f"{stats['total']:,}")
        c2.metric("A synchroniser",   f"{stats['non_synced']:,}")
        c3.metric("Deja synced",      f"{stats['total'] - stats['non_synced']:,}")

        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)

        # Actions scraping
        st.markdown("#### Collecte de donnees")
        col1, col2, col3 = st.columns(3)

        with col1:
            st.markdown("**CoinAfrique**")
            pages_ca = st.slider("Pages", 1, 10, 3, key="ca")
            if st.button("Scraper CoinAfrique"):
                with st.spinner("Scraping CoinAfrique..."):
                    import subprocess
                    result = subprocess.run(
                        [sys.executable, "main.py", "coinafrique", "--pages", str(pages_ca)],
                        capture_output=True, text=True, cwd=os.path.dirname(os.path.dirname(__file__))
                    )
                    st.success("Termine !")
                    st.code(result.stdout[-2000:])
                    get_stats.clear()

        with col2:
            st.markdown("**Intendance.tg**")
            pages_int = st.slider("Pages", 1, 5, 2, key="int")
            if st.button("Scraper Intendance"):
                with st.spinner("Scraping Intendance..."):
                    import subprocess
                    result = subprocess.run(
                        [sys.executable, "main.py", "intendance", "--pages", str(pages_int)],
                        capture_output=True, text=True, cwd=os.path.dirname(os.path.dirname(__file__))
                    )
                    st.success("Termine !")
                    st.code(result.stdout[-2000:])
                    get_stats.clear()

        with col3:
            st.markdown("**ImmoAsk**")
            pages_im = st.slider("Pages", 1, 5, 3, key="im")
            if st.button("Scraper ImmoAsk"):
                with st.spinner("Scraping ImmoAsk..."):
                    import subprocess
                    result = subprocess.run(
                        [sys.executable, "main.py", "immoask", "--pages", str(pages_im)],
                        capture_output=True, text=True, cwd=os.path.dirname(os.path.dirname(__file__))
                    )
                    st.success("Termine !")
                    st.code(result.stdout[-2000:])
                    get_stats.clear()

        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)

        # Vectorisation
        st.markdown("#### Vectorisation (ChromaDB)")
        if st.button("Indexer les nouvelles annonces"):
            with st.spinner("Vectorisation en cours..."):
                try:
                    from vectorisation.vector_store import VectorStore
                    from vectorisation.search import RechercheImmoAsk
                    db = get_db()
                    vs = VectorStore()
                    moteur = RechercheImmoAsk(db=db, vector_store=vs)
                    stats_v = moteur.indexer_toutes()
                    st.success(f"Indexation terminee : {stats_v['indexees']} nouvelles | Total : {stats_v['total']}")
                except Exception as e:
                    st.error(f"Erreur : {e}")

        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)

        # Publication ImmoAsk
        st.markdown("#### Publication vers ImmoAsk.com")
        limit_pub = st.number_input("Nombre d'annonces a publier", min_value=1, max_value=100, value=10)
        if st.button("Publier sur ImmoAsk"):
            with st.spinner(f"Publication de {limit_pub} annonces..."):
                import subprocess
                result = subprocess.run(
                    [sys.executable, "api/immoask_publish.py", "--limit", str(limit_pub)],
                    capture_output=True, text=True, cwd=os.path.dirname(os.path.dirname(__file__))
                )
                st.success("Termine !")
                st.code(result.stdout[-2000:])
                get_stats.clear()

    except Exception as e:
        st.error(f"Erreur : {e}")
