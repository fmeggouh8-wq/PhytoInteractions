
import streamlit as st
import pandas as pd

st.set_page_config(
    page_title="PhytoInteractions",
    page_icon="🌿",
    layout="wide"
)

st.title("🌿 PhytoInteractions")
st.subheader("Base de données des interactions plantes médicinales – médicaments")

# Chargement des données
plantes = pd.read_csv("plantes.csv")
interactions = pd.read_csv("interactions.csv")

# Tableau de bord
col1, col2 = st.columns(2)

col1.metric("Plantes enregistrées", len(plantes))
col2.metric("Interactions enregistrées", len(interactions))

st.divider()

# Recherche
st.header("🔎 Recherche d'interactions")

terme = st.text_input(
    "Entrez le nom d'une plante ou d'un médicament"
)

if terme:
    mots = terme.strip().lower().split()

    resultat = interactions.copy()

    # Chaque mot doit être trouvé dans la plante OU le médicament
    for mot in mots:
        resultat = resultat[
            resultat["plante"].str.lower().str.contains(mot, na=False) |
            resultat["medicament"].str.lower().str.contains(mot, na=False)
        ]

    if resultat.empty:
        st.warning("Aucune interaction trouvée.")
    else:
        st.success(f"{len(resultat)} interaction(s) trouvée(s).")
        st.dataframe(resultat, use_container_width=True)

# Affichage de toutes les interactions
st.divider()
st.header("📋 Toutes les interactions")

st.dataframe(interactions, use_container_width=True)
