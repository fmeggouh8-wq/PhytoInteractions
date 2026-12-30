import streamlit as st
import pandas as pd
import re
import requests
from audit_scientifique import auditer_toutes_les_plantes, recuperer_resumes_pubmed_batch

st.set_page_config(page_title="PhytoInteractions", page_icon="🌿", layout="wide")
st.title("🌿 PhytoInteractions")
st.subheader("Catalogue et associations entre plantes médicinales et médicaments")
st.markdown(
    "PhytoInteractions est un outil de repérage et d'orientation documentaire. "
    "Les références permettent à chacun d'approfondir les associations qui l'intéressent."
)

# ------------------------------------------------------------
# Chargement robuste des fichiers principaux
# ------------------------------------------------------------
def charger_csv(nom, colonnes=None):
    try:
        df = pd.read_csv(nom, dtype=str).fillna("")
    except FileNotFoundError:
        df = pd.DataFrame(columns=colonnes or [])
    return df

COLONNES_PLANTES = [
    "id", "nom_scientifique", "nom_commun", "partie_utilisee",
    "preparation", "tradition", "synonymes_recherche"
]
COLONNES_INTERACTIONS = [
    "id", "plante", "medicament", "type_interaction", "mecanisme",
    "effet", "gravite", "niveau_preuve", "reference", "classe_preuve"
]

plantes = charger_csv("plantes.csv", COLONNES_PLANTES)
interactions = charger_csv("interactions.csv", COLONNES_INTERACTIONS)
catalogue_plantes = charger_csv("catalogue_plantes.csv", COLONNES_PLANTES)
if catalogue_plantes.empty and not plantes.empty:
    catalogue_plantes = plantes.copy()

# Colonnes facultatives : les fichiers peuvent être enrichis progressivement.
for col in COLONNES_PLANTES + ["statut_botanique", "statut_usage_public", "note"]:
    if col not in catalogue_plantes.columns:
        catalogue_plantes[col] = ""
for col in COLONNES_INTERACTIONS:
    if col not in interactions.columns:
        interactions[col] = ""

catalogue_plantes = catalogue_plantes.fillna("")
interactions = interactions.fillna("")

# Référentiel de noms : permet de retrouver une interaction par nom commun,
# nom scientifique ou synonyme sans imposer de validation taxonomique dans l'app.
correspondances_noms = {}
for _, p in catalogue_plantes.iterrows():
    noms = [p.get("nom_scientifique", ""), p.get("nom_commun", "")]
    noms += re.split(r"[;,|]", str(p.get("synonymes_recherche", "")))
    for nom in noms:
        nom = str(nom).strip().casefold()
        if nom:
            correspondances_noms[nom] = [
                str(p.get("nom_scientifique", "")).strip(),
                str(p.get("nom_commun", "")).strip()
            ]

# ------------------------------------------------------------
# Vue d'ensemble
# ------------------------------------------------------------
col1, col2 = st.columns(2)
col1.metric("Plantes au catalogue", len(catalogue_plantes))
col2.metric("Associations enregistrées", len(interactions))
st.caption(
    "Une association répertoriée est une piste documentaire, pas une conclusion "
    "automatique sur sa validité, son importance clinique ou son niveau de risque. "
    "L'absence d'une association dans la base ne garantit pas l'absence d'interaction."
)
st.divider()

# ------------------------------------------------------------
# Catalogue public
# ------------------------------------------------------------
st.header("🌿 Catalogue des plantes médicinales")
if catalogue_plantes.empty:
    st.warning("Le catalogue est vide. Vérifiez le fichier catalogue_plantes.csv ou plantes.csv.")
else:
    c1, c2 = st.columns([2, 1])
    with c1:
        recherche_catalogue = st.text_input(
            "Rechercher une plante",
            placeholder="Nom commun, nom scientifique ou synonyme...",
            key="recherche_catalogue"
        )
    traditions = sorted(x for x in catalogue_plantes["tradition"].astype(str).unique() if x.strip())
    with c2:
        choix_tradition = st.selectbox(
            "Tradition", ["Toutes"] + traditions, key="filtre_tradition_catalogue"
        )
    vue_catalogue = catalogue_plantes.copy()
    if choix_tradition != "Toutes":
        vue_catalogue = vue_catalogue[vue_catalogue["tradition"] == choix_tradition]
    if recherche_catalogue.strip():
        q = recherche_catalogue.strip()
        masque = pd.Series(False, index=vue_catalogue.index)
        for col in ["nom_commun", "nom_scientifique", "synonymes_recherche"]:
            masque |= vue_catalogue[col].astype(str).str.contains(q, case=False, regex=False, na=False)
        vue_catalogue = vue_catalogue[masque]
    st.caption(f"{len(vue_catalogue)} plante(s) trouvée(s)")
    for _, p in vue_catalogue.sort_values("nom_commun", kind="stable").iterrows():
        nom_commun = str(p.get("nom_commun", "")).strip()
        nom_sci = str(p.get("nom_scientifique", "")).strip()
        titre = nom_commun or nom_sci or "Plante sans nom renseigné"
        if nom_sci and nom_sci.casefold() not in titre.casefold():
            titre += f" ({nom_sci})"
        with st.expander(titre):
            for colonne, libelle in [
                ("partie_utilisee", "Partie utilisée"),
                ("preparation", "Préparations"),
                ("tradition", "Tradition"),
                ("synonymes_recherche", "Autres noms recherchables")
            ]:
                valeur = str(p.get(colonne, "")).strip()
                if valeur:
                    st.write(f"**{libelle} :** {valeur}")
            # Afficher les associations liées à la plante, si elles existent.
            alias = [nom_commun, nom_sci]
            alias += re.split(r"[;,|]", str(p.get("synonymes_recherche", "")))
            alias = [x.strip() for x in alias if x.strip()]
            if alias and not interactions.empty:
                masque_assoc = interactions["plante"].astype(str).apply(
                    lambda x: any(a.casefold() in x.casefold() for a in alias)
                )
                assoc = interactions[masque_assoc]
                if not assoc.empty:
                    st.markdown("**Associations présentes dans la base :**")
                    st.dataframe(
                        assoc[[c for c in ["plante", "medicament", "effet", "reference"] if c in assoc.columns]],
                        use_container_width=True, hide_index=True
                    )

# ------------------------------------------------------------
# Plantes sans interaction identifiée dans les sources consultées
# ------------------------------------------------------------
plantes_sans_interaction = charger_csv("plantes_sans_interaction_identifiee.csv")
with st.expander("🌱 Plantes sans interaction identifiée dans les sources consultées"):
    if not plantes_sans_interaction.empty:
        st.info(
            "Aucune association n'est actuellement enregistrée pour ces plantes dans les sources "
            "intégrées à PhytoInteractions. Cela ne signifie pas qu'elles sont sans risque."
        )
        st.dataframe(plantes_sans_interaction, use_container_width=True, hide_index=True)
    else:
        st.caption("Aucune liste distincte n'est actuellement chargée.")

# ------------------------------------------------------------
# Recherche d'associations : plante OU médicament
# ------------------------------------------------------------
st.divider()
st.header("🔎 Rechercher une association")
st.caption("La recherche fonctionne dans les deux sens : nom d'une plante ou nom d'un médicament.")
terme = st.text_input(
    "Nom de la plante ou du médicament",
    placeholder="Ex. Ginkgo biloba, millepertuis, warfarine...",
    key="recherche_interactions"
)

resultat = interactions.copy()
if terme.strip():
    q = terme.strip().casefold()
    termes_recherche = {q}
    # Si la requête correspond à un nom du catalogue, ajouter ses autres noms.
    for cle, noms in correspondances_noms.items():
        if q == cle or q in cle:
            termes_recherche.update(x.casefold() for x in noms if x)
    masque = pd.Series(False, index=resultat.index)
    for valeur in termes_recherche:
        masque |= resultat["plante"].astype(str).str.casefold().str.contains(valeur, regex=False, na=False)
        masque |= resultat["medicament"].astype(str).str.casefold().str.contains(valeur, regex=False, na=False)
    resultat = resultat[masque]

if not terme.strip():
    st.info("Saisissez un nom pour afficher les associations correspondantes.")
elif resultat.empty:
    st.warning("Aucune association correspondante n'est enregistrée dans la base.")
else:
    st.success(f"{len(resultat)} association(s) trouvée(s).")
    colonnes_resume = [c for c in ["plante", "medicament", "type_interaction", "effet", "gravite", "niveau_preuve"] if c in resultat.columns]
    st.dataframe(resultat[colonnes_resume], use_container_width=True, hide_index=True)
    st.subheader("Détails et références")
    for _, ligne in resultat.iterrows():
        with st.expander(f"🌿 {ligne['plante']} — 💊 {ligne['medicament']}"):
            for colonne, libelle in [
                ("type_interaction", "Type d'association"),
                ("mecanisme", "Mécanisme rapporté"),
                ("effet", "Effet rapporté"),
                ("gravite", "Gravité indiquée dans la fiche source"),
                ("niveau_preuve", "Niveau de preuve indiqué"),
                ("classe_preuve", "Catégorie de preuve"),
                ("reference", "Référence / source")
            ]:
                valeur = str(ligne.get(colonne, "")).strip()
                if valeur:
                    st.write(f"**{libelle} :** {valeur}")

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
