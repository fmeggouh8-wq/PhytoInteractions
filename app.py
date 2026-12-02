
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
# =====================================
# RECHERCHE SCIENTIFIQUE EN LIGNE
# SUPP.AI
# =====================================

import requests

st.divider()
st.header("🌐 Recherche scientifique en ligne")
st.caption("Recherche dans la base de données SUPP.AI")

recherche_web = st.text_input(
    "Rechercher une plante ou un médicament",
    key="recherche_supp_ai"
)

if st.button("🔎 Rechercher sur SUPP.AI"):
    if recherche_web.strip():

        with st.spinner("Recherche scientifique en cours..."):
            try:
                url = "https://supp.ai/api/agent/search"

                response = requests.get(
                    url,
                    params={"q": recherche_web.strip()},
                    timeout=20
                )

                response.raise_for_status()
                donnees = response.json()

                resultats_web = donnees.get("results", [])

                if resultats_web:
                    st.success(
                        f"{len(resultats_web)} résultat(s) trouvé(s)"
                    )

                    for agent in resultats_web:
                        st.markdown("---")
                        st.subheader(
                            agent.get("preferred_name", "Nom inconnu")
                        )

                        st.write(
                            "**Type :**",
                            agent.get("ent_type", "Non précisé")
                        )

                        st.write(
                            "**Synonymes :**",
                            ", ".join(agent.get("synonyms", []))
                        )

                        st.write(
                            "**Interactions recensées :**",
                            agent.get("interacts_with_count", 0)
                        )

                        st.write("**Identifiant :**", agent.get("cui"))

                else:
                    st.info("Aucun résultat trouvé.")

            except requests.exceptions.RequestException as erreur:
                st.error(f"Erreur de connexion : {erreur}")

    else:
        st.warning("Entrez un nom pour commencer.")

st.divider()

st.subheader("🔬 Interactions détaillées SUPP.AI")

plante_choisie = st.text_input(
    "Nom de la plante à rechercher",
    value="Ginkgo biloba",
    key="plante_interactions_supp_ai"
)

if st.button("Voir les interactions de cette plante"):
    if not plante_choisie.strip():
        st.warning("Entrez le nom d'une plante.")
    else:
        try:
            with st.spinner("Recherche de la plante dans SUPP.AI..."):
                url_recherche = "https://supp.ai/api/agent/search"

                reponse_recherche = requests.get(
                    url_recherche,
                    params={"q": plante_choisie.strip()},
                    timeout=20
                )
                reponse_recherche.raise_for_status()

                donnees_recherche = reponse_recherche.json()
                resultats = donnees_recherche.get("results", [])

            if not resultats:
                st.warning("Aucun résultat trouvé dans SUPP.AI.")
            else:
                agent_trouve = resultats[0]
                cui = agent_trouve.get("cui")

                if not cui:
                    st.warning("Identifiant introuvable dans le résultat.")
                else:
                    url_interactions = (
                        f"https://supp.ai/api/agent/{cui}/interactions?p=1"
                    )

                    with st.spinner("Récupération des interactions..."):
                        reponse_interactions = requests.get(
                            url_interactions,
                            timeout=20
                        )
                        reponse_interactions.raise_for_status()
                        donnees_interactions = reponse_interactions.json()

                    st.success("Données récupérées !")

                    liste_interactions = donnees_interactions.get(
                        "interactions", []
                    )

                    if liste_interactions:
                        for numero, interaction in enumerate(
                            liste_interactions, start=1
                        ):
                            agent = interaction.get("agent", {})
                            nom = agent.get(
                                "preferred_name",
                                "Substance inconnue"
                            )

                            with st.expander(
                                f"Interaction {numero} : {nom}"
                            ):
                                st.write(
                                    "**Identifiant :**",
                                    interaction.get(
                                        "interaction_id", "Non précisé"
                                    )
                                )
                                st.write("**Nom :**", nom)
                                st.write(
                                    "**Synonymes :**",
                                    ", ".join(agent.get("synonyms", []))
                                )

                                
                                st.markdown("### Données scientifiques détaillées")

                                etudes = interaction.get("evidence", [])

                                
                                if etudes:
                                    for numero_etude, etude in enumerate(
                                        etudes, start=1
                                    ):
                                        article = etude.get("paper", {})
                                        st.markdown(
                                            f"#### Étude {numero_etude} : "
                                            f"{article.get('year', 'Année inconnue')}"
                                        )

                                        
                                        pmid = article.get("pmid")
                                        resume_pubmed = ""

                                        resume_pubmed = ""

                                        
                                        resume_pubmed = ""

                                        if pmid:
                                            try:
                                                reponse_pubmed = requests.get(
                                                    "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
                                                    params={
                                                        "db": "pubmed",
                                                        "id": pmid,
                                                        "rettype": "abstract",
                                                        "retmode": "text"
                                                    },
                                                    timeout=15
                                                )
                                                reponse_pubmed.raise_for_status()
                                                resume_pubmed = reponse_pubmed.text.strip()

                                            except requests.RequestException as erreur:
                                                st.warning(
                                                    f"Erreur PubMed : {erreur}"
                                                )
                                                resume_pubmed = ""

                                            try:
                                                reponse_pubmed = requests.get(
                                                    "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
                                                    params={
                                                        "db": "pubmed",
                                                        "id": pmid,
                                                        "rettype": "abstract",
                                                        "retmode": "text"
                                                    },
                                                    timeout=15
                                                )
                                                reponse_pubmed.raise_for_status()
                                                resume_pubmed = reponse_pubmed.text.strip()

                                        except requests.RequestException as erreur:
                                                st.warning(
                                                    f"Erreur PubMed : {erreur}"
                                                )
                                                resume_pubmed = ""

                                        texte_detection = article.get("title", "")

                                        texte_detection += " " + resume_pubmed


                                        texte_detection += " " + resume_pubmed

                                        for phrase in etude.get("sentences", []):
                                            morceaux = phrase.get("spans", [])
                                            texte_phrase = "".join(
                                                m.get("text", "")
                                                for m in morceaux
                                            )
                                            texte_detection += " " + texte_phrase

                                        texte_detection = texte_detection.lower()

                                        mots_in_vitro = [
                                            "in vitro",
                                            "cell culture",
                                            "cell cultures",
                                            "cultured cells",
                                            "endothelial cells",
                                            "macrophages",
                                            "ecv304",
                                            "cell line",
                                            "cell lines",
                                            "primary cells",
                                            "isolated cells",
                                            "cellular model",
                                            "culture cellulaire",
                                            "cultures cellulaires",
                                            "cellules endothéliales",
                                            "cellules cultivées"
                                        ]

                                        etude_in_vitro = any(
                                            mot in texte_detection
                                            for mot in mots_in_vitro
                                        )

                                        st.write(
                                            "**Étude in vitro :**",
                                            "Probable" if etude_in_vitro
                                            else "Non détectée"
                                        )

                                        st.write(
                                            "**Titre :**",
                                            article.get("title", "Non précisé")
                                        )

                                        st.write(
                                            "**Revue :**",
                                            article.get("venue", "Non précisée")
                                        )

                                        texte_resume = resume_pubmed.lower()

                                        texte_complet = (
                                            article.get("title", "")
                                            + " "
                                            + resume_pubmed
                                            + " "
                                            + " ".join(
                                                "".join(
                                                    m.get("text", "")
                                                    for m in phrase.get("spans", [])
                                                )
                                                for phrase in etude.get("sentences", [])
                                            )
                                        ).lower()

                                        mots_cellules = [
                                            "in vitro",
                                            "cell culture",
                                            "cell cultures",
                                            "cultured cells",
                                            "cell line",
                                            "cell lines",
                                            "ecv304",
                                            "hUVEC",
                                            "endothelial cells",
                                            "macrophages",
                                            "isolated cells",
                                            "primary cells",
                                            "cellular model",
                                            "culture cellulaire",
                                            "cellules cultivées"
                                        ]

                                        mots_animaux = [
                                            "rats",
                                            "rat model",
                                            "mice",
                                            "mouse",
                                            "mice model",
                                            "rabbits",
                                            "rabbit",
                                            "dogs",
                                            "dogs model",
                                            "animals",
                                            "animal model",
                                            "in vivo rats",
                                            "in vivo mice"
                                        ]

                                        mots_humains = [
                                            "patients",
                                            "patient",
                                            "human subjects",
                                            "healthy volunteers",
                                            "human volunteers",
                                            "clinical trial",
                                            "clinical study",
                                            "randomized controlled trial",
                                            "participants",
                                            "hospitalized patients"
                                        ]

                                        detection_cellules = any(
                                            mot.lower() in texte_complet
                                            for mot in mots_cellules
                                        )

                                        detection_animaux = any(
                                            mot in texte_complet
                                            for mot in mots_animaux
                                        )

                                        detection_humains = any(
                                            mot in texte_complet
                                            for mot in mots_humains
                                        )

                                        humain = (
                                            "Non"
                                            if detection_cellules and not detection_humains
                                            else "Oui probable"
                                            if detection_humains
                                            else "Non renseigné"
                                        )

                                        animal = (
                                            "Oui probable"
                                            if detection_animaux
                                            else "Non renseigné"
                                        )

                                        clinique = (
                                            "Oui probable"
                                            if any(
                                                mot in texte_complet
                                                for mot in [
                                                    "clinical trial",
                                                    "randomized controlled trial",
                                                    "clinical study"
                                                ]
                                            )
                                            else "Non renseigné"
                                        )

                                        st.write(
                                            "**Étude chez l'humain :**",
                                            humain
                                        )

                                        st.write(
                                            "**Étude animale :**",
                                            animal
                                        )

                                        st.write(
                                            "**Étude clinique :**",
                                            clinique
                                        )

                                        if detection_cellules:
                                            st.info(
                                                "Type d'étude : présence d'indices "
                                                "d'une expérience in vitro."
                                            )

                                        if detection_animaux:
                                            st.info(
                                                "Type d'étude : présence d'indices "
                                                "d'une expérimentation animale."
                                            )

                                        if detection_humains:
                                            st.info(
                                                "Type d'étude : présence d'indices "
                                                "de recherche chez l'humain."
                                            )

                                        if not any([
                                            detection_cellules,
                                            detection_animaux,
                                            detection_humains
                                        ]):
                                            st.info(
                                                "Type d'étude : indéterminé "
                                                "avec les informations disponibles."
                                            )


                                        if article.get("retraction"):
                                            st.error(
                                                "⚠️ Attention : cet article "
                                                "est signalé comme rétracté."
                                            )


                                            st.markdown(
                                                f"[🔗 Consulter l'article sur PubMed](https://pubmed.ncbi.nlm.nih.gov/{pmid}/)"
                                            )

                                            try:
                                                reponse_pubmed = requests.get(
                                                    "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
                                                    params={
                                                        "db": "pubmed",
                                                        "id": pmid,
                                                        "rettype": "abstract",
                                                        "retmode": "text"
                                                    },
                                                    timeout=15
                                                )

                                                reponse_pubmed.raise_for_status()

                                                resume_pubmed = reponse_pubmed.text.strip()

                                                if resume_pubmed:
                                                    st.write(
                                                        "**Résumé scientifique PubMed :**"
                                                    )
                                                    st.write(resume_pubmed)
                                                else:
                                                    st.info(
                                                        "Aucun résumé PubMed disponible."
                                                    )

                                            except requests.RequestException:
                                                st.warning(
                                                    "Impossible de récupérer "
                                                    "le résumé PubMed pour le moment."
                                                )

                                        if article.get("doi"):
                                            st.write(
                                                "**DOI :**",
                                                article["doi"]
                                            )
                                        for phrase in etude.get("sentences", []):
                                            morceaux = phrase.get("spans", [])
                                            texte = "".join(
                                                m.get("text", "")
                                                for m in morceaux
                                            )

                                            if texte.strip():
                                                st.write(
                                                    "**Extrait scientifique :**",
                                                    texte
                                                )

                                        st.markdown("---")

                                else:
                                    st.info(
                                        "Aucune étude détaillée disponible "
                                        "pour cette interaction."
                                    )

                    else:
                        st.info(
                            "La réponse ne contient pas de liste "
                            "'interactions'."
                        )

        except requests.exceptions.RequestException as erreur:
            st.error(f"Erreur de connexion : {erreur}")

        except ValueError as erreur:
            st.error(f"Erreur lors de la lecture des données : {erreur}")
