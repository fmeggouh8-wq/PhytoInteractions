"""Audit automatisé des classifications d'études de PhytoInteractions.

L'audit applique les règles déterministes actuellement utilisées dans app.py.
Il compare les indices du texte aux métadonnées SUPP.AI, signale les écarts et
n'altère jamais les données sources ni les classifications validées manuellement.
"""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Callable, Any

import pandas as pd
import requests
import streamlit as st

SUPP_API_BASE = "https://supp.ai/api"

# Les motifs sont volontairement génériques : ils recherchent le type de modèle
# expérimental, et non une liste exhaustive de noms de lignées cellulaires.
MOTIFS_IN_VITRO_CONFIRMES = [
    r"\bin\s+vitro\b",
    r"\bcytologic(?:al)?\s+experiment\b",
    r"\bcell[-\s]?lines?\b",
    r"\bcell[-\s]?cultures?\b",
    r"\bcell[-\s]?free\s+(?:system|assay|experiment)\b",
    r"\bcultured\s+(?:[\w-]+\s+){0,5}(?:cells?|neurons?|cardiomyocytes?|macrophages?|fibroblasts?)\b",
    r"\b(?:cells?|neurons?|cardiomyocytes?|macrophages?|fibroblasts?)\s+(?:were|are|was|is)\s+(?:cultured|incubated)\b",
    r"\b(?:cells?|neurons?|cardiomyocytes?|macrophages?|fibroblasts?)\s+(?:were|are|was|is)\s+(?:treated|exposed|stimulated)\b",
]

MOTIFS_IN_VITRO_PROBABLES = [
    r"\bcellular model\b",
    r"\bcell-based assays?\b",
    r"\b(?:cells?|neurons?|cardiomyocytes?|macrophages?|fibroblasts?|stem cells?)\b.{0,180}\b(?:apopt\w*|cell death|viabilit\w*|cytotoxic\w*|proliferat\w*|oxidative stress|protein expression|gene expression|activation|release|production|fluorescence)\b",
    r"\b(?:apopt\w*|cell death|viabilit\w*|cytotoxic\w*|proliferat\w*|oxidative stress|protein expression|gene expression|activation|release|production|fluorescence)\b.{0,180}\b(?:cells?|neurons?|cardiomyocytes?|macrophages?|fibroblasts?|stem cells?)\b",
    r"\b(?:isolated|dissociated)\s+(?:[\w-]+\s+){0,5}(?:cells?|neurons?|cardiomyocytes?|macrophages?|stem cells?|nscs?)\b",
]

MOTIFS_EX_VIVO_CONFIRMES = [r"\bex[\s-]?vivo\b"]

MOTIFS_EX_VIVO_INDICES = [
    r"\b(?:freshly\s+)?(?:isolated|dissociated|harvested)\s+(?:[\w-]+\s+){0,5}(?:cells?|neurons?|macrophages?|cardiomyocytes?|fibroblasts?|stem cells?|nscs?|tissues?|organs?)\b",
    r"\b(?:cells?|neurons?|macrophages?|cardiomyocytes?|fibroblasts?|stem cells?|nscs?|tissues?|organs?)\s+(?:were\s+)?(?:isolated|dissociated|harvested|excised)\b",
    r"\b(?:tissues?|organs?)\s+(?:were\s+)?(?:excised|harvested|collected)\b",
]

MOTIFS_CELLULES_HUMAINES = [
    r"\bhuman(?:\s+[\w-]+){0,5}\s+(?:cells?|cell lines?|tissues?|stem cells?|macrophages?|neurons?|fibroblasts?|nscs?)\b",
    r"\b(?:cells?|tissues?)\s+(?:derived|isolated|obtained)\s+from\s+human\b",
    r"\bhuman[- ]derived\s+(?:cells?|cell lines?|tissues?)\b",
]

MOTIFS_CELLULES_ANIMALES = [
    r"\b(?:mouse|mice|murine|rat|rats|rabbit|rabbits)(?:\s+[\w-]+){0,5}\s+(?:cells?|cell lines?|tissues?|stem cells?|macrophages?|neurons?|fibroblasts?|nscs?)\b",
    r"\b(?:cells?|tissues?)\s+(?:derived|isolated|obtained)\s+from\s+(?:mouse|mice|murine|rat|rats|rabbit|rabbits)\b",
    r"\b(?:mouse|mice|murine|rat|rats|rabbit|rabbits)[- ]derived\s+(?:cells?|cell lines?|tissues?)\b",
]

MOTS_HUMAINS = [
    "patients", "patient", "human subjects", "healthy volunteers",
    "human volunteers", "clinical trial", "clinical study",
    "randomized controlled trial", "randomised controlled trial",
    "human participants", "study participants", "patients with",
    "healthy subjects", "individuals enrolled", "hospitalized patients",
]

MOTIFS_ANIMAUX_CONFIRMES = [
    r"\banimal experiments?\b",
    r"\banimal studies?\b",
    r"\banimal models?\b",
    r"\b(?:rat|rats|mouse|mice|rabbit|rabbits)\s+models?\b",
    r"\b(?:rats?|mice|rabbits?|animals?)\s+(?:(?:were|was)\s+)?(?:randomly\s+)?(?:divided|assigned|treated|injected|exposed|fed|administered|sacrificed|underwent)\b",
    r"\b(?:induced|injected|administered|treated|exposed)\b.{0,80}\b(?:in|into)\s+(?:the\s+)?(?:rats?|mice|rabbits?|animals?)\b",
    r"\b(?:micro)?injected\s+into\b.{0,80}\b(?:of|in)\s+(?:the\s+)?(?:rats?|mice|rabbits?|animals?)\b",
    r"\bin vivo\b.{0,100}\b(?:rats?|mice|rabbits?|animals?)\b",
    r"\b(?:rats?|mice|rabbits?|animals?)\b.{0,100}\bin vivo\b",
]

MOTIFS_MODELE_CELLULAIRE_ANIMAL = [
    r"\bcultured\s+(?:[\w-]+\s+){0,5}(?:mouse|mice|murine|rat|rats|rabbit|rabbits)\b",
    r"\b(?:isolated|dissociated|harvested)\s+(?:[\w-]+\s+){0,5}(?:mouse|mice|murine|rat|rats|rabbit|rabbits)\b",
    r"\b(?:cells?|tissues?)\s+(?:derived|isolated|obtained)\s+from\s+(?:mouse|mice|murine|rat|rats|rabbit|rabbits)\b",
]

MOTIFS_ESPECES_ANIMALES = r"\b(?:mouse|mice|murine|rat|rats|rabbit|rabbits)\b"
MOTIFS_CLINIQUES = [
    "clinical trial", "randomized controlled trial",
    "randomised controlled trial", "clinical study",
]


def _texte_etude(article: dict, etude: dict, resume: str) -> str:
    titre = str(article.get("title") or "")
    phrases = []
    for phrase in etude.get("sentences", []) or []:
        spans = phrase.get("spans", []) or []
        phrases.append("".join(str(span.get("text") or "") for span in spans))
    return " ".join([titre, resume or "", " ".join(phrases)]).lower()


def analyser_etude(article: dict, etude: dict, resume: str = "") -> dict[str, Any]:
    """Retourne les mêmes statuts que l'écran actuel, plus les booléens d'audit."""
    texte = _texte_etude(article or {}, etude or {}, resume or "")
    resume_disponible = bool((resume or "").strip())

    in_vitro_confirme = any(re.search(m, texte, flags=re.IGNORECASE) for m in MOTIFS_IN_VITRO_CONFIRMES)
    in_vitro_probable = any(re.search(m, texte, flags=re.IGNORECASE) for m in MOTIFS_IN_VITRO_PROBABLES)
    ex_vivo_confirme = any(re.search(m, texte, flags=re.IGNORECASE) for m in MOTIFS_EX_VIVO_CONFIRMES)
    ex_vivo_probable = any(re.search(m, texte, flags=re.IGNORECASE) for m in MOTIFS_EX_VIVO_INDICES)

    detection_cellules_humaines = any(re.search(m, texte) for m in MOTIFS_CELLULES_HUMAINES)
    detection_cellules_animales = any(re.search(m, texte) for m in MOTIFS_CELLULES_ANIMALES)
    modele_cellulaire_animal = any(re.search(m, texte) for m in MOTIFS_MODELE_CELLULAIRE_ANIMAL)

    detection_humains = any(mot in texte for mot in MOTS_HUMAINS)
    detection_animaux_confirmee = any(re.search(m, texte) for m in MOTIFS_ANIMAUX_CONFIRMES)
    espece_animale_presente = bool(re.search(MOTIFS_ESPECES_ANIMALES, texte))
    detection_animaux_probable = (
        not detection_animaux_confirmee
        and article.get("animal_study") is True
        and espece_animale_presente
        and not modele_cellulaire_animal
    )
    detection_animaux = detection_animaux_confirmee or detection_animaux_probable

    detection_clinique_texte = any(mot in texte for mot in MOTIFS_CLINIQUES)
    if article.get("clinical_study") is True:
        clinique = "Oui — indiqué par SUPP.AI"
    elif detection_clinique_texte:
        clinique = "Oui probable — indice textuel"
    else:
        clinique = "Non renseigné"

    if in_vitro_confirme:
        statut_in_vitro = "Oui — confirmé par le texte"
    elif in_vitro_probable:
        statut_in_vitro = "Probable"
    elif not resume_disponible:
        statut_in_vitro = "À vérifier — résumé PubMed indisponible"
    else:
        statut_in_vitro = "Non détectée"

    if ex_vivo_confirme:
        statut_ex_vivo = "Oui — confirmé par le texte"
    elif ex_vivo_probable:
        statut_ex_vivo = "Oui — indices d'une étude ex vivo"
    elif not resume_disponible:
        statut_ex_vivo = "À vérifier — résumé PubMed indisponible"
    else:
        statut_ex_vivo = "Non détectée"

    if detection_animaux_confirmee:
        animal = "Oui — confirmé par le texte"
    elif detection_animaux_probable:
        animal = "Oui probable — signal SUPP.AI à vérifier"
    elif not resume_disponible:
        animal = "À vérifier — résumé PubMed indisponible"
    else:
        animal = "Non détecté"

    if detection_humains:
        humain = "Oui probable — participants humains"
    elif detection_cellules_humaines:
        humain = "Non — modèle cellulaire d'origine humaine"
    elif not resume_disponible:
        humain = "À vérifier — résumé PubMed indisponible"
    else:
        humain = "Non détecté"

    return {
        "texte_complet": texte,
        "resume_disponible": resume_disponible,
        "in_vitro_confirme": in_vitro_confirme,
        "in_vitro_probable": in_vitro_probable,
        "statut_in_vitro": statut_in_vitro,
        "ex_vivo_confirme": ex_vivo_confirme,
        "ex_vivo_probable": ex_vivo_probable,
        "statut_ex_vivo": statut_ex_vivo,
        "detection_cellules_humaines": detection_cellules_humaines,
        "detection_cellules_animales": detection_cellules_animales,
        "modele_cellulaire_animal": modele_cellulaire_animal,
        "detection_humains": detection_humains,
        "detection_animaux_confirmee": detection_animaux_confirmee,
        "detection_animaux_probable": detection_animaux_probable,
        "detection_animaux": detection_animaux,
        "detection_clinique_texte": detection_clinique_texte,
        "animal": animal,
        "humain": humain,
        "clinique": clinique,
    }


def _anomalies_audit(article: dict, classification: dict) -> list[str]:
    anomalies: list[str] = []
    article = article or {}

    if article.get("retraction") is True:
        anomalies.append("Article signalé comme rétracté : vérification prioritaire.")

    if not classification["resume_disponible"]:
        anomalies.append("Résumé PubMed indisponible : contrôle textuel incomplet.")

    animal_sup = article.get("animal_study")
    if animal_sup is True and classification["modele_cellulaire_animal"] and not classification["detection_animaux_confirmee"]:
        anomalies.append("SUPP.AI signale une étude animale, mais le texte repère surtout un modèle cellulaire animal.")
    elif animal_sup is True and not classification["detection_animaux"]:
        anomalies.append("SUPP.AI signale une étude animale sans indice textuel animal détecté.")
    elif animal_sup is False and classification["detection_animaux_confirmee"]:
        anomalies.append("Le texte indique une expérimentation animale, contrairement au champ SUPP.AI.")

    humain_sup = article.get("human_study")
    if humain_sup is True and not classification["detection_humains"] and not classification["detection_cellules_humaines"]:
        anomalies.append("SUPP.AI signale une étude humaine sans indice humain détecté dans le texte.")
    elif humain_sup is False and (classification["detection_humains"] or classification["detection_cellules_humaines"]):
        anomalies.append("Le texte contient des indices humains, contrairement au champ SUPP.AI.")

    clinique_sup = article.get("clinical_study")
    if clinique_sup is True and not classification["detection_clinique_texte"]:
        anomalies.append("SUPP.AI signale une étude clinique sans terme clinique repéré dans le texte.")
    elif clinique_sup is False and classification["detection_clinique_texte"]:
        anomalies.append("Le texte contient un indice clinique, contrairement au champ SUPP.AI.")

    modele_detecte = any([
        classification["in_vitro_confirme"],
        classification["in_vitro_probable"],
        classification["ex_vivo_confirme"],
        classification["ex_vivo_probable"],
        classification["detection_animaux"],
        classification["detection_humains"],
        classification["detection_cellules_humaines"],
        classification["detection_cellules_animales"],
    ])
    if classification["resume_disponible"] and not modele_detecte:
        anomalies.append("Aucun type de modèle expérimental reconnu automatiquement.")

    return anomalies


def _normaliser_nom(valeur: Any) -> str:
    texte = unicodedata.normalize("NFKD", str(valeur or ""))
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    texte = texte.casefold()
    return re.sub(r"[^a-z0-9]+", " ", texte).strip()


@st.cache_data(ttl=86400, show_spinner=False)
def _supp_ai_rechercher_agent(requete: str) -> dict:
    reponse = requests.get(
        f"{SUPP_API_BASE}/agent/search",
        params={"q": requete, "p": 0},
        timeout=20,
    )
    reponse.raise_for_status()
    return reponse.json()


@st.cache_data(ttl=86400, show_spinner=False)
def _supp_ai_interactions_page(cui: str, page: int) -> dict:
    reponse = requests.get(
        f"{SUPP_API_BASE}/agent/{cui}/interactions",
        params={"p": page},
        timeout=20,
    )
    reponse.raise_for_status()
    return reponse.json()


@st.cache_data(ttl=86400, show_spinner=False)
def _supp_ai_interaction_detail(interaction_id: str) -> dict:
    reponse = requests.get(
        f"{SUPP_API_BASE}/interaction/{interaction_id}",
        timeout=20,
    )
    reponse.raise_for_status()
    return reponse.json()


def _trouver_agents_plante(nom_commun: str, nom_scientifique: str) -> list[dict]:
    """Retourne uniquement les correspondances exactes par nom/synonyme."""
    correspondances: dict[str, dict] = {}
    requetes = []
    for nom in (nom_scientifique, nom_commun):
        nom = str(nom or "").strip()
        if nom and nom.casefold() not in {q.casefold() for q in requetes}:
            requetes.append(nom)

    for requete in requetes:
        donnees = _supp_ai_rechercher_agent(requete)
        for agent in donnees.get("results", []) or []:
            cui = agent.get("cui")
            if not cui:
                continue
            alias = [agent.get("preferred_name", "")] + (agent.get("synonyms", []) or [])
            alias_normalises = {_normaliser_nom(a) for a in alias if a}
            if _normaliser_nom(requete) in alias_normalises:
                correspondances[str(cui)] = agent

    return list(correspondances.values())


def auditer_toutes_les_plantes(
    plantes: pd.DataFrame,
    recuperer_resume_pubmed: Callable[[Any], str],
    progress_callback: Callable[[float, str], None] | None = None,
) -> pd.DataFrame:
    """Parcourt toutes les plantes du CSV, toutes les pages et chaque étude."""
    colonnes = [
        "Plante", "Nom scientifique", "Agent SUPP.AI", "Interaction ID",
        "Substance associée", "Année", "Titre", "PMID", "DOI",
        "In vitro", "Ex vivo", "Chez l'humain", "Animale", "Clinique",
        "Origine cellulaire animale détectée", "État de l'audit",
        "Points à vérifier",
    ]
    lignes: list[dict] = []
    deja_vus: set[tuple[str, str, str]] = set()

    if plantes is None or plantes.empty:
        return pd.DataFrame(columns=colonnes)

    total_plantes = len(plantes)

    for index, (_, plante) in enumerate(plantes.iterrows(), start=1):
        commun = str(plante.get("nom_commun", "") or "").strip()
        scientifique = str(plante.get("nom_scientifique", "") or "").strip()
        nom_affiche = commun or scientifique or f"Plante {index}"

        if progress_callback:
            progress_callback((index - 1) / total_plantes, f"Recherche de {nom_affiche}…")

        try:
            agents = _trouver_agents_plante(commun, scientifique)
            if not agents:
                lignes.append({
                    "Plante": nom_affiche,
                    "Nom scientifique": scientifique,
                    "État de l'audit": "Non appariée dans SUPP.AI",
                    "Points à vérifier": "Aucune correspondance exacte trouvée dans le nom ou les synonymes SUPP.AI.",
                })
                continue

            for agent in agents:
                cui = str(agent["cui"])
                nom_agent = str(agent.get("preferred_name") or "Nom SUPP.AI non précisé")
                page = 1
                pages_max = 1

                while page <= pages_max and page <= 200:
                    donnees_page = _supp_ai_interactions_page(cui, page)
                    interactions = donnees_page.get("interactions", []) or []
                    total = donnees_page.get("total")
                    par_page = donnees_page.get("interactions_per_page") or 50
                    if total is not None:
                        pages_max = max(1, math.ceil(int(total) / max(1, int(par_page))))
                    else:
                        pages_max = page + 1 if len(interactions) >= int(par_page) else page

                    for interaction in interactions:
                        iid = str(interaction.get("interaction_id") or "")
                        interaction_detail = interaction
                        if iid and not interaction.get("evidence"):
                            try:
                                interaction_detail = _supp_ai_interaction_detail(iid)
                            except requests.RequestException:
                                interaction_detail = interaction

                        substance = (interaction_detail.get("agent") or interaction.get("agent") or {}).get(
                            "preferred_name", "Substance non précisée"
                        )
                        preuves = interaction_detail.get("evidence", []) or []

                        if not preuves:
                            cle = (cui, iid, "sans-preuve")
                            if cle not in deja_vus:
                                deja_vus.add(cle)
                                lignes.append({
                                    "Plante": nom_affiche,
                                    "Nom scientifique": scientifique,
                                    "Agent SUPP.AI": nom_agent,
                                    "Interaction ID": iid,
                                    "Substance associée": substance,
                                    "État de l'audit": "Aucune étude détaillée",
                                    "Points à vérifier": "SUPP.AI ne renvoie pas de référence d'étude pour cette interaction.",
                                })
                            continue

                        for preuve in preuves:
                            article = preuve.get("paper", {}) or {}
                            pmid = article.get("pmid")
                            doi = str(article.get("doi") or "")
                            titre = str(article.get("title") or "Titre non renseigné")
                            identifiant_etude = str(pmid or doi or titre)
                            cle = (cui, iid, identifiant_etude)
                            if cle in deja_vus:
                                continue
                            deja_vus.add(cle)

                            resume = ""
                            if pmid:
                                try:
                                    resume = recuperer_resume_pubmed(pmid) or ""
                                except Exception:
                                    resume = ""

                            classification = analyser_etude(article, preuve, resume)
                            anomalies = _anomalies_audit(article, classification)
                            etat = "À vérifier" if anomalies else "Aucun signal d'anomalie détecté"

                            lignes.append({
                                "Plante": nom_affiche,
                                "Nom scientifique": scientifique,
                                "Agent SUPP.AI": nom_agent,
                                "Interaction ID": iid,
                                "Substance associée": substance,
                                "Année": article.get("year"),
                                "Titre": titre,
                                "PMID": pmid,
                                "DOI": doi,
                                "In vitro": classification["statut_in_vitro"],
                                "Ex vivo": classification["statut_ex_vivo"],
                                "Chez l'humain": classification["humain"],
                                "Animale": classification["animal"],
                                "Clinique": classification["clinique"],
                                "Origine cellulaire animale détectée": "Oui" if (
                                    classification["modele_cellulaire_animal"]
                                    or classification["detection_cellules_animales"]
                                ) else "Non détectée",
                                "État de l'audit": etat,
                                "Points à vérifier": " | ".join(anomalies) if anomalies else "",
                            })

                    if not interactions or page >= pages_max:
                        break
                    page += 1

        except (requests.RequestException, ValueError, TypeError) as erreur:
            lignes.append({
                "Plante": nom_affiche,
                "Nom scientifique": scientifique,
                "État de l'audit": "Erreur de récupération",
                "Points à vérifier": str(erreur),
            })

    if progress_callback:
        progress_callback(1.0, "Audit terminé.")

    return pd.DataFrame(lignes, columns=colonnes)
