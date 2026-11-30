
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

    # Recherche dans les plantes et les médicaments
    masque_plante = (
        interactions["plante"].str.lower().apply(
            lambda x: all(mot in x for mot in mots)
        )
    )

    masque_medicament = (
        interactions["medicament"].str.lower().apply(
            lambda x: all(mot in x for mot in mots)
        )
    )

    # Recherche combinée plante + médicament
    masque = masque_plante | masque_medicament

    resultat = interactions[masque]

    if resultat.empty:
        st.warning("Aucune interaction trouvée.")
    else:
        st.success(f"{len(resultat)} interaction(s) trouvée(s).")
        st.dataframe(resultat, use_container_width=True)

# Affichage de toutes les interactions
st.divider()
st.header("📋 Toutes les interactions")

st.dataframe(interactions, use_container_width=True)
