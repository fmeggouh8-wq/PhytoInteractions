
import streamlit as st
import pandas as pd
import re
import requests
from audit_scientifique import auditer_toutes_les_plantes, recuperer_resumes_pubmed_batch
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
@st.cache_data(ttl=86400, show_spinner=False)
def recuperer_resume_pubmed(pmid):
    if not pmid:
        return ""

    # Première tentative : PubMed
    try:
        reponse = requests.get(
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
            params={
                "db": "pubmed",
                "id": pmid,
                "rettype": "abstract",
                "retmode": "text"
            },
            timeout=15
        )
        reponse.raise_for_status()
        resume = reponse.text.strip()

        if resume:
            return resume

    except requests.RequestException:
        pass

    # Deuxième tentative : Europe PMC
    try:
        reponse = requests.get(
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
            params={
                "query": f"EXT_ID:{pmid} AND SRC:MED",
                "format": "json",
                "resultType": "core",
                "pageSize": 1
            },
            timeout=15
        )
        reponse.raise_for_status()

        resultats = reponse.json().get(
            "resultList", {}
        ).get("result", [])

        if resultats:
            resume = resultats[0].get(
                "abstractText", ""
            ).strip()

            if resume:
                return resume

        return ""

    except (requests.RequestException, ValueError):
        return ""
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
                                        resume_pubmed = recuperer_resume_pubmed(pmid)
                                        resume_pubmed_disponible = bool(
                                            resume_pubmed.strip()
                                        )
                                        texte_detection = article.get("title", "")
                                        texte_detection += " " + resume_pubmed
                                        for phrase in etude.get("sentences", []):
                                            morceaux = phrase.get("spans", [])
                                            texte_phrase = "".join(
                                                m.get("text", "")
                                                for m in morceaux
                                            )
                                            texte_detection += " " + texte_phrase

                                        texte_detection = texte_detection.lower()
                                        
                                        motifs_in_vitro_confirmes = [
                                            r"\bin\s+vitro\b",
                                            r"\bcytologic(?:al)?\s+experiment\b",
                                            r"\bcell[-\s]?lines?\b",
                                            r"\bcell[-\s]?cultures?\b",
                                            r"\bcell[-\s]?free\s+(?:system|assay|experiment)\b",
                                            r"\bcultured\s+(?:[\w-]+\s+){0,5}(?:cells?|neurons?|cardiomyocytes?|macrophages?|fibroblasts?)\b",
                                            r"\b(?:cells?|neurons?|cardiomyocytes?|macrophages?|fibroblasts?)\s+(?:were|are|was|is)\s+(?:cultured|incubated)\b",
                                            r"\b(?:cells?|neurons?|cardiomyocytes?|macrophages?|fibroblasts?)\s+(?:were|are|was|is)\s+(?:treated|exposed|stimulated)\b"
                                        ]

                                        motifs_in_vitro_probables = [
                                            r"\bcellular model\b",
                                            r"\bcell-based assays?\b",
                                            r"\b(?:cells?|neurons?|cardiomyocytes?|macrophages?|fibroblasts?|stem cells?)\b.{0,180}\b(?:apopt\w*|cell death|viabilit\w*|cytotoxic\w*|proliferat\w*|oxidative stress|protein expression|gene expression|activation|release|production|fluorescence)\b",
                                            r"\b(?:apopt\w*|cell death|viabilit\w*|cytotoxic\w*|proliferat\w*|oxidative stress|protein expression|gene expression|activation|release|production|fluorescence)\b.{0,180}\b(?:cells?|neurons?|cardiomyocytes?|macrophages?|fibroblasts?|stem cells?)\b",
                                            r"\b(?:isolated|dissociated)\s+(?:[\w-]+\s+){0,5}(?:cells?|neurons?|cardiomyocytes?|macrophages?|stem cells?|nscs?)\b"
                                        ]

                                        motifs_ex_vivo_confirmes = [
                                            r"\bex[\s-]?vivo\b"
                                        ]

                                        motifs_ex_vivo_indices = [
                                            r"\b(?:freshly\s+)?(?:isolated|dissociated|harvested)\s+(?:[\w-]+\s+){0,5}(?:cells?|neurons?|macrophages?|cardiomyocytes?|fibroblasts?|stem cells?|nscs?|tissues?|organs?)\b",
                                            r"\b(?:cells?|neurons?|macrophages?|cardiomyocytes?|fibroblasts?|stem cells?|nscs?|tissues?|organs?)\s+(?:were\s+)?(?:isolated|dissociated|harvested|excised)\b",
                                            r"\b(?:tissues?|organs?)\s+(?:were\s+)?(?:excised|harvested|collected)\b"
                                        ]

                                        in_vitro_confirme = any(
                                            re.search(motif, texte_detection, flags=re.IGNORECASE)
                                            for motif in motifs_in_vitro_confirmes
                                        )

                                        in_vitro_probable = any(
                                            re.search(motif, texte_detection, flags=re.IGNORECASE)
                                            for motif in motifs_in_vitro_probables
                                        )

                                        ex_vivo_confirme = any(
                                            re.search(motif, texte_detection, flags=re.IGNORECASE)
                                            for motif in motifs_ex_vivo_confirmes
                                        )

                                        ex_vivo_probable = any(
                                            re.search(motif, texte_detection, flags=re.IGNORECASE)
                                            for motif in motifs_ex_vivo_indices
                                        )


                                        if in_vitro_confirme:
                                            statut_in_vitro = "Oui — confirmé par le texte"
                                        elif in_vitro_probable:
                                            statut_in_vitro = "Probable"
                                        elif not resume_pubmed_disponible:
                                            statut_in_vitro = "À vérifier — résumé PubMed indisponible"
                                        else:
                                            statut_in_vitro = "Non détectée"

                                        st.write(
                                            "**Étude in vitro :**",
                                            statut_in_vitro
                                        )

                                        if ex_vivo_confirme:
                                            statut_ex_vivo = "Oui — confirmé par le texte"
                                        elif ex_vivo_probable:
                                            statut_ex_vivo = "Oui — indices d'une étude ex vivo"
                                        elif not resume_pubmed_disponible:
                                            statut_ex_vivo = "À vérifier — résumé PubMed indisponible"
                                        else:
                                            statut_ex_vivo = "Non détectée"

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

                                        # =====================================
                                        # CLASSIFICATION DES TYPES D'ETUDES
                                        # =====================================

                                        motifs_cellules_humaines = [
                                            r"\bhuman(?:\s+[\w-]+){0,5}\s+(?:cells?|cell lines?|tissues?|stem cells?|macrophages?|neurons?|fibroblasts?|nscs?)\b",
                                            r"\b(?:cells?|tissues?)\s+(?:derived|isolated|obtained)\s+from\s+human\b",
                                            r"\bhuman[- ]derived\s+(?:cells?|cell lines?|tissues?)\b"
                                        ]

                                        motifs_cellules_animales = [
                                            r"\b(?:mouse|mice|murine|rat|rats|rabbit|rabbits)(?:\s+[\w-]+){0,5}\s+(?:cells?|cell lines?|tissues?|stem cells?|macrophages?|neurons?|fibroblasts?|nscs?)\b",
                                            r"\b(?:cells?|tissues?)\s+(?:derived|isolated|obtained)\s+from\s+(?:mouse|mice|murine|rat|rats|rabbit|rabbits)\b",
                                            r"\b(?:mouse|mice|murine|rat|rats|rabbit|rabbits)[- ]derived\s+(?:cells?|cell lines?|tissues?)\b"
                                        ]

                                        detection_cellules_humaines = any(
                                            re.search(motif, texte_complet)
                                            for motif in motifs_cellules_humaines
                                        )

                                        detection_cellules_animales = any(
                                            re.search(motif, texte_complet)
                                            for motif in motifs_cellules_animales
                                        )
                                        detection_cellules = (
                                            in_vitro_confirme
                                            or in_vitro_probable
                                            or ex_vivo_confirme
                                            or ex_vivo_probable
                                        )
                                        mots_humains = [
                                            "patients",
                                            "patient",
                                            "human subjects",
                                            "healthy volunteers",
                                            "human volunteers",
                                            "clinical trial",
                                            "clinical study",
                                            "randomized controlled trial",
                                            "randomised controlled trial",
                                            "human participants",
                                            "study participants",
                                            "patients with",
                                            "healthy subjects",
                                            "individuals enrolled",
                                            "hospitalized patients"
                                        ]
                                        detection_humains = any(
                                            mot in texte_complet
                                            for mot in mots_humains
                                        )
                                        motifs_animaux_confirmes = [
                                            r"\banimal experiments?\b",
                                            r"\banimal studies?\b",
                                            r"\banimal models?\b",
                                            r"\b(?:rat|rats|mouse|mice|rabbit|rabbits)\s+models?\b",
                                            r"\b(?:rats?|mice|rabbits?|animals?)\s+(?:(?:were|was)\s+)?(?:randomly\s+)?(?:divided|assigned|treated|injected|exposed|fed|administered|sacrificed|underwent)\b",
                                            r"\b(?:induced|injected|administered|treated|exposed)\b.{0,80}\b(?:in|into)\s+(?:the\s+)?(?:rats?|mice|rabbits?|animals?)\b",
                                            r"\b(?:micro)?injected\s+into\b.{0,80}\b(?:of|in)\s+(?:the\s+)?(?:rats?|mice|rabbits?|animals?)\b",
                                            r"\bin vivo\b.{0,100}\b(?:rats?|mice|rabbits?|animals?)\b",
                                            r"\b(?:rats?|mice|rabbits?|animals?)\b.{0,100}\bin vivo\b"
                                        ]
                                       
                                        motifs_modele_cellulaire_animal = [
                                            r"\bcultured\s+(?:[\w-]+\s+){0,5}(?:mouse|mice|murine|rat|rats|rabbit|rabbits)\b",
                                            r"\b(?:isolated|dissociated|harvested)\s+(?:[\w-]+\s+){0,5}(?:mouse|mice|murine|rat|rats|rabbit|rabbits)\b",
                                            r"\b(?:cells?|tissues?)\s+(?:derived|isolated|obtained)\s+from\s+(?:mouse|mice|murine|rat|rats|rabbit|rabbits)\b"
                                        ]

                                        modele_cellulaire_animal = any(
                                            re.search(motif, texte_complet)
                                            for motif in motifs_modele_cellulaire_animal
                                        )

                                        detection_animaux_confirmee = any(
                                            re.search(motif, texte_complet)
                                            for motif in motifs_animaux_confirmes
                                        )

                                        espece_animale_presente = bool(
                                            re.search(
                                                r"\b(?:mouse|mice|murine|rat|rats|rabbit|rabbits)\b",
                                                texte_complet
                                            )
                                        )

                                        detection_animaux_probable = (
                                            not detection_animaux_confirmee
                                            and article.get("animal_study") is True
                                            and espece_animale_presente
                                            and not modele_cellulaire_animal
                                        )

                                        detection_animaux = (
                                            detection_animaux_confirmee
                                            or detection_animaux_probable
                                        )

                                        if detection_animaux_confirmee:
                                            animal = "Oui — confirmé par le texte"
                                        elif detection_animaux_probable:
                                            animal = "Oui probable — signal SUPP.AI à vérifier"
                                        elif not resume_pubmed_disponible:
                                            animal = "À vérifier — résumé PubMed indisponible"
                                        else:
                                            animal = "Non détecté"
                                        if detection_humains:
                                            humain = "Oui probable — participants humains"
                                        elif detection_cellules_humaines:
                                            humain = "Non — modèle cellulaire d'origine humaine"
                                        elif not resume_pubmed_disponible:
                                            humain = "À vérifier — résumé PubMed indisponible"
                                        else:
                                            humain = "Non détecté"
                                        if article.get("clinical_study") is True:
                                            clinique = "Oui — indiqué par SUPP.AI"

                                        elif any(
                                            mot in texte_complet
                                            for mot in [
                                                "clinical trial",
                                                "randomized controlled trial",
                                                "randomised controlled trial",
                                                "clinical study"
                                            ]
                                        ):
                                            clinique = "Oui probable — indice textuel"

                                        else:
                                            clinique = "Non renseigné"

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
                                        st.write(
                                            "**Étude ex vivo :**",
                                            statut_ex_vivo
                                        )
                                        if not resume_pubmed_disponible:
                                            st.warning(
                                                "Résumé PubMed indisponible : "
                                                "les classifications peuvent être "
                                                "incomplètes."
                                            )

                                        if in_vitro_confirme:
                                            st.info(
                                                "Type d'étude : expérience "
                                                "in vitro détectée."
                                            )
                                        elif in_vitro_probable:
                                            st.info(
                                                "Type d'étude : indices possibles "
                                                "d'une expérience in vitro."
                                            )

                                        if ex_vivo_confirme:
                                            st.info(
                                                "Type d'étude : ex vivo indiqué "
                                                "explicitement dans le texte."
                                            )
                                        elif ex_vivo_probable:
                                            st.info(
                                                "Type d'étude : indices d'une "
                                                "étude ex vivo."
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
                                            in_vitro_confirme,
                                            in_vitro_probable,
                                            ex_vivo_confirme,
                                            ex_vivo_probable,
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

                                        if pmid:
                                            st.markdown(
                                                f"[🔗 Consulter l'article sur PubMed](https://pubmed.ncbi.nlm.nih.gov/{pmid}/)"
                                            )

                                        if resume_pubmed:
                                            st.write(
                                                "**Résumé scientifique PubMed :**"
                                            )
                                            st.write(resume_pubmed)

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

# =====================================
# AUDIT AUTOMATIQUE V3 — TROIS DISTINCTIONS
# =====================================

st.divider()
st.header("🧪 Audit automatique des études — V3")
st.caption(
    "Une ligne de rapport par publication unique. Les interactions liées à une même publication sont regroupées. "
    "Les résumés PubMed sont récupérés par lots pour accélérer le contrôle."
)

with st.expander("Que vérifie cet audit ?"):
    st.write(
        "Le rapport présente uniquement trois distinctions : Humain, Animal et In vitro. "
        "Une publication peut relever de plusieurs catégories. Les cellules humaines étudiées en laboratoire "
        "ne sont pas classées comme une étude chez des participants humains. Les essais cliniques sont inclus "
        "dans Humain. Les résumés restent disponibles pour approfondir les méthodes et les modèles."
    )
    st.caption(
        "« Aucun signal d'anomalie détecté » n'est pas une validation scientifique définitive. "
        "« Information » désigne un cas non classable automatiquement ou une revue qui ne décrit pas un modèle primaire."
    )

if st.button("▶️ Lancer l'audit V3 de toutes les plantes", key="lancer_audit_global_v3"):
    if plantes.empty:
        st.warning("Le fichier plantes.csv ne contient aucune plante à contrôler.")
    else:
        barre_progression = st.progress(0.0)
        message_progression = st.empty()

        def mettre_a_jour_progression(pourcentage, message):
            barre_progression.progress(max(0.0, min(1.0, float(pourcentage))))
            message_progression.caption(message)

        try:
            with st.spinner("Audit V3 : collecte SUPP.AI, résumés PubMed par lots et contrôle des publications uniques…"):
                rapport_audit = auditer_toutes_les_plantes(
                    plantes,
                    recuperer_resume_pubmed=recuperer_resume_pubmed,
                    batch_resume_callback=recuperer_resumes_pubmed_batch,
                    progress_callback=mettre_a_jour_progression,
                )
            st.session_state["rapport_audit_phyto_v3"] = rapport_audit
            st.success("Audit terminé. Le rapport V3 est disponible ci-dessous.")
        except Exception as erreur:
            st.error(f"L'audit n'a pas pu être terminé : {erreur}")

if "rapport_audit_phyto_v3" in st.session_state:
    rapport_audit = st.session_state["rapport_audit_phyto_v3"]

    if rapport_audit.empty:
        st.info("Aucun résultat d'audit n'a été retourné.")
    else:
        etat = rapport_audit["État de l'audit"].astype(str)
        cas_a_verifier = rapport_audit[etat.isin(["À vérifier", "Priorité élevée"])]
        cas_information = rapport_audit[etat.eq("Information")]
        publications = rapport_audit[rapport_audit["Publication ID"].fillna("").astype(str).str.len() > 0]
        nombre_publications = int(publications["Publication ID"].nunique())
        nombre_associations = int(
            pd.to_numeric(rapport_audit.get("Nombre d'associations", 0), errors="coerce").fillna(0).sum()
        )
        nombre_plantes = int(
            rapport_audit["Plantes associées"].fillna("").astype(str)
            .str.split(" ; ").explode().replace("", pd.NA).dropna().nunique()
        )

        st.subheader("Bilan de l'audit")
        col_a, col_b, col_c, col_d = st.columns(4)
        col_a.metric("Plantes examinées", nombre_plantes)
        col_b.metric("Publications uniques", nombre_publications)
        col_c.metric("Associations étude–interaction", nombre_associations)
        col_d.metric("Cas à examiner", len(cas_a_verifier))

        st.caption(
            f"{len(cas_information)} publication(s) classée(s) en information ; "
            f"{len(rapport_audit)} ligne(s) au total, dont les interactions sans étude détaillée."
        )

        # Affichage simplifié pour les utilisateurs ; le CSV conserve toutes les colonnes.
        colonnes_affichage = [
            "Titre",
            "Année",
            "PMID",
            "DOI",
            "Chez l'humain",
            "Animale",
            "In vitro",
            "Plantes associées",
            "Substances associées",
            "État de l'audit",
            "Points à vérifier",
        ]
        colonnes_disponibles = [
            colonne for colonne in colonnes_affichage
            if colonne in rapport_audit.columns
        ]

        def preparer_affichage_audit(donnees):
            affichage = donnees.loc[:, colonnes_disponibles].copy()
            affichage = affichage.rename(columns={
                "Chez l'humain": "Humain",
                "Animale": "Animal",
            })
            return affichage

        st.subheader("Rapport simplifié — publications uniques")
        st.dataframe(
            preparer_affichage_audit(rapport_audit),
            use_container_width=True,
            hide_index=True,
            height=520,
        )

        if not cas_a_verifier.empty:
            with st.expander("Afficher uniquement les cas à examiner", expanded=True):
                st.dataframe(
                    preparer_affichage_audit(cas_a_verifier),
                    use_container_width=True,
                    hide_index=True,
                )
        else:
            st.success("Aucun cas nécessitant une vérification prioritaire n'a été signalé.")

        if not cas_information.empty:
            with st.expander("Afficher les informations sans anomalie confirmée"):
                st.dataframe(
                    preparer_affichage_audit(cas_information),
                    use_container_width=True,
                    hide_index=True,
                )

        csv_audit = rapport_audit.to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            "⬇️ Télécharger le rapport d'audit V3 (CSV)",
            data=csv_audit,
            file_name="rapport_audit_phytointeractions_v3.csv",
            mime="text/csv",
            key="telecharger_rapport_audit_phyto_v3",
        )
