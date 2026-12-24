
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

# Catalogue élargi : il peut grandir sans lancer l'audit scientifique sur
# toutes les plantes qui n'ont pas encore d'interactions documentées.
try:
    catalogue_plantes = pd.read_csv("catalogue_plantes.csv")
except FileNotFoundError:
    catalogue_plantes = plantes.copy()
# ============================================================
# CATALOGUE PUBLIC DES PLANTES
# ============================================================

st.markdown("---")
st.header("🌿 Catalogue des plantes médicinales")

if catalogue_plantes.empty:
    st.warning("Le catalogue est vide.")
else:
    # Colonnes facultatives : évite les erreurs si certaines
    # informations ne sont pas encore renseignées.
    colonnes = [
        "id", "nom_scientifique", "nom_commun",
        "synonymes_recherche", "partie_utilisee",
        "preparation", "tradition",
        "statut_botanique", "statut_usage_public", "note"
    ]

    for colonne in colonnes:
        if colonne not in catalogue_plantes.columns:
            catalogue_plantes[colonne] = ""

    catalogue = catalogue_plantes.copy().fillna("")

    # Recherche générale
    recherche_catalogue = st.text_input(
        "Rechercher une plante",
        placeholder="Nom commun, nom scientifique ou synonyme..."
    )

    # Filtre par tradition
    traditions = sorted([
        str(x) for x in catalogue["tradition"].unique()
        if str(x).strip()
    ])

    choix_tradition = st.selectbox(
        "Filtrer par tradition",
        ["Toutes les traditions"] + traditions,
        key="filtre_tradition_catalogue"
    )

    # Application des filtres
    if choix_tradition != "Toutes les traditions":
        catalogue = catalogue[
            catalogue["tradition"] == choix_tradition
        ]

    if recherche_catalogue.strip():
        terme = recherche_catalogue.strip().lower()

        colonnes_recherche = [
            "nom_scientifique", "nom_commun", "synonymes_recherche"
        ]

        masque = catalogue[colonnes_recherche].astype(str).apply(
            lambda colonne: colonne.str.lower().str.contains(
                terme, regex=False, na=False
            )
        ).any(axis=1)

        catalogue = catalogue[masque]

    st.caption(f"{len(catalogue)} plante(s) trouvée(s)")

    # Affichage des fiches
    for _, plante in catalogue.sort_values(
        "nom_commun"
    ).iterrows():

        titre = (
            f"{plante['nom_commun']} "
            f"({plante['nom_scientifique']})"
        )

        with st.expander(titre):

            if plante["partie_utilisee"]:
                st.write("**Partie utilisée :**",
                         plante["partie_utilisee"])

            if plante["preparation"]:
                st.write("**Préparations :**",
                         plante["preparation"])

            if plante["tradition"]:
                st.write("**Tradition :**",
                         plante["tradition"])

            if plante["synonymes_recherche"]:
                st.write("**Autres noms recherchables :**",
                         plante["synonymes_recherche"])

            if plante["statut_botanique"]:
                st.caption(
                    "Statut botanique : "
                    + str(plante["statut_botanique"])
                )

            if plante["statut_usage_public"]:
                st.info(str(plante["statut_usage_public"]))

            if plante["note"]:
                st.caption(str(plante["note"]))
            if "synonymes_recherche" not in catalogue_plantes.columns:
               catalogue_plantes["synonymes_recherche"] = ""



# Registre des plantes sans interaction connue
try:
    plantes_sans_interaction = pd.read_csv(
        "plantes_sans_interaction_identifiee.csv",
        dtype=str
    ).fillna("")
except FileNotFoundError:
    plantes_sans_interaction = pd.DataFrame()


# Tableau de bord
col1, col2 = st.columns(2)

col1.metric("Plantes au catalogue", len(catalogue_plantes))
col2.metric("Interactions enregistrées", len(interactions))
st.caption("La présence d’une plante au catalogue ne signifie pas qu’une interaction est établie ni qu’elle est sans risque.")

st.divider()

# Plantes sans interaction clairement identifiée
with st.expander(
    "🌱 Plantes sans interaction médicamenteuse connue",
    expanded=False
):
    if not plantes_sans_interaction.empty:
        st.metric(
            "Plantes répertoriées",
            len(plantes_sans_interaction)
        )

st.info(
    "Aucune interaction médicamenteuse connue n'est "
    "actuellement enregistrée dans PhytoInteractions "
    "pour ces plantes. Cela ne signifie pas qu'elles "
    "sont sans risque : les données disponibles peuvent "
    "être limitées."
)


# Plantes sans interaction médicamenteuse connue
with st.expander(
    "🌱 Plantes sans interaction médicamenteuse connue",
    expanded=False
):
    if not plantes_sans_interaction.empty:
        st.metric(
            "Plantes répertoriées",
            len(plantes_sans_interaction)
        )

        st.info(
            "Aucune interaction médicamenteuse connue n'est "
            "actuellement enregistrée dans PhytoInteractions "
            "pour ces plantes. Cela ne signifie pas qu'elles "
            "sont sans risque : les données disponibles peuvent "
            "être limitées."
        )

        st.dataframe(
            plantes_sans_interaction,
            use_container_width=True,
            hide_index=True
        )
    else:
        st.warning(
            "Le fichier des plantes sans interaction "
            "identifiée n'a pas été trouvé."
        )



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

gravites = [
    "Toutes",
    "Élevée",
    "Modérée",
    "Faible",
    "À déterminer"
]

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

    # Recherche dans le catalogue : nom commun, nom scientifique et synonymes.
    masque_plantes = pd.Series(False, index=catalogue_plantes.index)
    for colonne_nom in ["nom_commun", "nom_scientifique", "synonymes_recherche"]:
        if colonne_nom in catalogue_plantes.columns:
            masque_plantes = masque_plantes | catalogue_plantes[colonne_nom].astype(str).str.contains(
                terme.strip(), case=False, na=False, regex=False
            )
    plantes_trouvees = catalogue_plantes[masque_plantes]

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

# =====================================
# INTERACTIONS DETAILLEES SUPP.AI
# VERSION OPTIMISEE — AFFICHAGE RAPIDE
# =====================================

st.subheader("🔬 Interactions détaillées SUPP.AI")

# Mise en cache des recherches SUPP.AI
@st.cache_data(ttl=3600, show_spinner=False)
def rechercher_supp_ai(nom_plante):
    url = "https://supp.ai/api/agent/search"
    reponse = requests.get(
        url,
        params={"q": nom_plante},
        timeout=20
    )
    reponse.raise_for_status()
    return reponse.json()


@st.cache_data(ttl=3600, show_spinner=False)
def recuperer_interactions_supp_ai(cui):
    url = f"https://supp.ai/api/agent/{cui}/interactions?p=1"
    reponse = requests.get(url, timeout=20)
    reponse.raise_for_status()
    return reponse.json()


plante_choisie = st.text_input(
    "Nom de la plante à rechercher",
    value="Ginkgo biloba",
    key="plante_interactions_supp_ai"
)


if st.button("Voir les interactions de cette plante"):

    if not plante_choisie.strip():
        st.warning("Entrez le nom d'une plante.")

    else:
        st.session_state["supp_ai_resultat"] = None

        try:
            with st.spinner("Recherche dans SUPP.AI..."):

                donnees_recherche = rechercher_supp_ai(
                    plante_choisie.strip()
                )

                resultats = donnees_recherche.get("results", [])

                if not resultats:
                    st.warning("Aucun résultat trouvé dans SUPP.AI.")

                else:
                    agent = resultats[0]
                    cui = agent.get("cui")

                    if not cui:
                        st.warning(
                            "Identifiant introuvable dans le résultat."
                        )

                    else:
                        donnees = recuperer_interactions_supp_ai(cui)

                        st.session_state["supp_ai_resultat"] = {
                            "plante": plante_choisie.strip(),
                            "cui": cui,
                            "donnees": donnees
                        }

        except requests.exceptions.RequestException as erreur:
            st.error(f"Erreur de connexion : {erreur}")

        except ValueError as erreur:
            st.error(f"Erreur lors de la lecture des données : {erreur}")


# Affichage des résultats mémorisés pendant les actualisations
resultat_supp_ai = st.session_state.get("supp_ai_resultat")


if resultat_supp_ai:

    liste_interactions = resultat_supp_ai["donnees"].get(
        "interactions", []
    )

    st.success("Données récupérées !")

    if liste_interactions:

        st.write(
            f"**{len(liste_interactions)} interactions trouvées "
            f"pour {resultat_supp_ai['plante']}**"
        )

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

                st.write("**Nom :**", nom)

                st.write(
                    "**Identifiant :**",
                    interaction.get("interaction_id", "Non précisé")
                )

                synonymes = agent.get("synonyms", [])

                if synonymes:
                    st.write(
                        "**Synonymes :**",
                        ", ".join(synonymes)
                    )

                etudes = interaction.get("evidence", [])

                if not etudes:
                    st.info(
                        "Aucune étude détaillée disponible "
                        "pour cette interaction."
                    )
                    continue

                st.write(
                    f"**Publications associées :** {len(etudes)}"
                )

                cle_etudes = (
                    f"supp_ai_etudes_{resultat_supp_ai['cui']}_{numero}"
                )

                if st.button(
                    "📚 Afficher les études scientifiques",
                    key=f"bouton_{cle_etudes}"
                ):
                    st.session_state[cle_etudes] = True

                # Les résumés ne sont récupérés qu'après le clic
                if st.session_state.get(cle_etudes, False):

                    for numero_etude, etude in enumerate(
                        etudes, start=1
                    ):

                        article = etude.get("paper", {})

                        titre = article.get(
                            "title",
                            "Titre non précisé"
                        )

                        pmid = article.get("pmid")
                        doi = article.get("doi")

                        with st.container():

                            st.markdown(
                                f"#### Étude {numero_etude} : "
                                f"{article.get('year', 'Année inconnue')}"
                            )

                            st.write("**Titre :**", titre)

                            revue = article.get("venue")

                            if revue:
                                st.write("**Revue :**", revue)

                            # Récupération du résumé à la demande
                            resume_pubmed = ""

                            if pmid:
                                with st.spinner(
                                    f"Lecture du résumé de l'étude "
                                    f"{numero_etude}..."
                                ):
                                    resume_pubmed = (
                                        recuperer_resume_pubmed(pmid) or ""
                                    )

                            # Construction du texte utilisé pour
                            # les trois catégories d'études
                            extraits = []

                            for phrase in etude.get("sentences", []):
                                texte_phrase = "".join(
                                    morceau.get("text", "")
                                    for morceau in phrase.get("spans", [])
                                )

                                if texte_phrase.strip():
                                    extraits.append(texte_phrase)

                            texte_detection = (
                                titre + " "
                                + resume_pubmed + " "
                                + " ".join(extraits)
                            ).lower()

                            # -----------------------------
                            # 1. ETUDES IN VITRO
                            # -----------------------------

                            motifs_in_vitro = [
                                r"\bin\s+vitro\b",
                                r"\bcell[- ]lines?\b",
                                r"\bcell[- ]cultures?\b",
                                r"\bcultured\s+\w+\s+cells?\b",
                                r"\bcell[- ]free\s+(?:system|assay|experiment)\b",
                                r"\bcellular model\b"
                            ]

                            detection_in_vitro = any(
                                re.search(motif, texte_detection)
                                for motif in motifs_in_vitro
                            )

                            # -----------------------------
                            # 2. ETUDES CHEZ L'HUMAIN
                            # -----------------------------

                            motifs_humains = [
                                r"\bpatients?\b",
                                r"\bhuman subjects\b",
                                r"\bhealthy volunteers\b",
                                r"\bhuman participants\b",
                                r"\bclinical trial\b",
                                r"\bclinical study\b",
                                r"\brandomized controlled trial\b",
                                r"\brandomised controlled trial\b",
                                r"\bparticipants were enrolled\b"
                            ]

                            detection_humains = any(
                                re.search(motif, texte_detection)
                                for motif in motifs_humains
                            )

                            # -----------------------------
                            # 3. ETUDES ANIMALES
                            # -----------------------------

                            motifs_animaux = [
                                r"\banimal experiment\b",
                                r"\banimal study\b",
                                r"\banimal model\b",
                                r"\bin vivo\b.{0,100}\b(?:rats?|mice|rabbits?|animals?)\b",
                                r"\b(?:rats?|mice|rabbits?)\b.{0,100}\bin vivo\b",
                                r"\b(?:rats?|mice|rabbits?)\s+(?:were|was)\s+(?:treated|injected|exposed|administered)\b"
                            ]

                            detection_animaux = any(
                                re.search(motif, texte_detection)
                                for motif in motifs_animaux
                            )

                            # Indication complémentaire de SUPP.AI
                            if (
                                article.get("animal_study") is True
                                and re.search(
                                    r"\b(?:rat|rats|mouse|mice|murine|rabbit|rabbits)\b",
                                    texte_detection
                                )
                                and not re.search(
                                    r"\b(?:cultured|cell line|cell culture)\b",
                                    texte_detection
                                )
                            ):
                                detection_animaux = True

                            resume_disponible = bool(
                                resume_pubmed.strip()
                            )

                            # Affichage prudent des résultats
                            st.markdown("**Type d'étude :**")

                            if detection_in_vitro:
                                st.write("• In vitro : Oui")

                            elif resume_disponible:
                                st.write("• In vitro : Non détectée")

                            else:
                                st.write(
                                    "• In vitro : À vérifier "
                                    "(résumé indisponible)"
                                )

                            if detection_animaux:
                                st.write("• Animal : Oui")

                            elif resume_disponible:
                                st.write("• Animal : Non détectée")

                            else:
                                st.write(
                                    "• Animal : À vérifier "
                                    "(résumé indisponible)"
                                )

                            if detection_humains:
                                st.write("• Humain : Oui")

                            elif resume_disponible:
                                st.write("• Humain : Non détectée")

                            else:
                                st.write(
                                    "• Humain : À vérifier "
                                    "(résumé indisponible)"
                                )

                            # Alerte de rétractation
                            if article.get("retraction"):
                                st.error(
                                    "⚠️ Attention : cet article "
                                    "est signalé comme rétracté."
                                )

                            # Liens vers les publications
                            if pmid:
                                st.markdown(
                                    f"[🔗 Consulter l'article sur PubMed]"
                                    f"(https://pubmed.ncbi.nlm.nih.gov/{pmid}/)"
                                )

                            if doi:
                                st.markdown(
                                    f"[Consulter le DOI](https://doi.org/{doi})"
                                )

                            if resume_pubmed:
                                st.write("**Résumé scientifique :**")
                                st.write(resume_pubmed)

                            else:
                                st.info(
                                    "Résumé PubMed indisponible. "
                                    "La classification peut être incomplète."
                                )

                            # Extraits scientifiques disponibles
                            for extrait in extraits:
                                st.write(
                                    "**Extrait scientifique :**",
                                    extrait
                                )

                            st.markdown("---")

    else:
        st.info(
            "La réponse de SUPP.AI ne contient pas "
            "de liste d'interactions."
        )

# =====================================
# FIN DES INTERACTIONS SUPP.AI
# NE PAS MODIFIER LA SECTION SUIVANTE
# =====================================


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
            "Humain",
            "Animal",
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
            # Les noms de colonnes correspondent directement au rapport V3.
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
