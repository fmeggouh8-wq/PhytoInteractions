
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
st.markdown("""
### 🎨 Légende des niveaux de gravité

<span style="background-color:#ffcccc; padding:5px 10px;">
Gravité élevée
</span>

<span style="background-color:#ffe5b4; padding:5px 10px;">
Gravité modérée
</span>

<span style="background-color:#d4edda; padding:5px 10px;">
Gravité faible
</span>

<span style="background-color:#e0e0e0; padding:5px 10px;">
Gravité à déterminer
</span>
""", unsafe_allow_html=True)
terme = st.text_input(
    "Entrez le nom d'une plante ou d'un médicament"
)

# Filtre par gravité
st.subheader("Filtrer par gravité")

gravites = ["Toutes", "Élevée", "Modérée", "Faible"]

gravite_choisie = st.selectbox(
    "Choisir un niveau de gravité",
    gravites
)

# Préparation des données
resultat = interactions.copy()

# Application du filtre de gravité
if gravite_choisie != "Toutes":
    resultat = resultat[
        resultat["gravite"]
        .astype(str)
        .str.contains(gravite_choisie, case=False, na=False)
    ]

# Recherche par plante ou médicament
if terme:
    mots = terme.strip().lower().split()

    # Recherche des noms scientifiques correspondant au nom commun
    plantes_trouvees = plantes[
        plantes["nom_commun"].astype(str).str.lower().str.contains(
            terme.strip(), na=False, regex=False
        )
        |
        plantes["nom_scientifique"].astype(str).str.lower().str.contains(
            terme.strip(), na=False, regex=False
        )
    ]

    noms_scientifiques = (
        plantes_trouvees["nom_scientifique"]
        .astype(str)
        .str.lower()
        .tolist()
    )

    # Recherche dans les interactions
    for mot in mots:
        resultat = resultat[
            resultat["plante"].astype(str).str.lower().str.contains(
                mot, na=False, regex=False
            )
            |
            resultat["medicament"].astype(str).str.lower().str.contains(
                mot, na=False, regex=False
            )
            |
            resultat["plante"].astype(str).str.lower().isin(
                noms_scientifiques
            )
        ]

# Couleurs selon la gravité
def colorer_gravite(ligne):
    gravite = str(ligne["gravite"]).lower()

    if "élevée" in gravite or "elevee" in gravite:
        couleur = "background-color: #ffcccc"
    elif "modérée" in gravite or "moderee" in gravite:
        couleur = "background-color: #ffe5b4"
    elif "faible" in gravite:
        couleur = "background-color: #d4edda"
    elif "déterminer" in gravite or "determiner" in gravite:
        couleur = "background-color: #e0e0e0"
    else:
        couleur = ""

    return [couleur] * len(ligne)

# Affichage des résultats
if terme or gravite_choisie != "Toutes":
    if resultat.empty:
        st.warning("Aucune interaction trouvée.")
    else:
        st.success(f"{len(resultat)} interaction(s) trouvée(s).")

        st.dataframe(
            resultat.style.apply(colorer_gravite, axis=1),
            use_container_width=True
        )

# Affichage de toutes les interactions
st.divider()
st.header("📋 Toutes les interactions")

# Fiches détaillées des interactions
st.subheader("📚 Fiches détaillées des interactions")

for index, ligne in resultat.iterrows():

    with st.expander(
        f"🌿 {ligne['plante']} — 💊 {ligne['medicament']}"
    ):

        st.write("**Type d'interaction :**", ligne["type_interaction"])

        st.write("**Mécanisme :**", ligne["mecanisme"])

        st.write("**Effet possible :**", ligne["effet"])

        st.write("**Gravité :**", ligne["gravite"])

        st.write("**Niveau de preuve :**", ligne["niveau_preuve"])

        st.write("**Référence scientifique :**", ligne["reference"])
