"""Audit automatisé V2 de PhytoInteractions.

Principes :
- une ligne de rapport par publication unique (PMID, DOI, puis titre+année) ;
- conservation de toutes les associations plante–substance ;
- récupération PubMed par lots pour éviter un appel HTTP par PMID ;
- détection humaine fondée prioritairement sur les méthodes, pas sur une simple
  mention de « patients » dans le contexte ;
- distinction entre anomalie à examiner et information non classifiable ;
- aucune modification des fichiers de données de l'application.
"""

from __future__ import annotations

import math
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
from collections import defaultdict
from typing import Any, Callable, Iterable

import pandas as pd
import requests
import streamlit as st

SUPP_API_BASE = "https://supp.ai/api"
PUBMED_EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
PUBMED_BATCH_SIZE = 100

# Les motifs restent catégoriels : ils ne cherchent pas à énumérer toutes les lignées.
MOTIFS_IN_VITRO_CONFIRMES = [
    r"\bin\s+vitro\b",
    r"\bcytologic(?:al)?\s+experiment\b",
    r"\bcell[-\s]?lines?\b",
    r"\bcell[-\s]?cultures?\b",
    r"\bcell[-\s]?free\s+(?:system|assay|experiment)\b",
    r"\bcultured\s+(?:[\w-]+\s+){0,6}(?:cells?|neurons?|cardiomyocytes?|macrophages?|fibroblasts?|tissues?)\b",
    r"\b(?:cells?|neurons?|cardiomyocytes?|macrophages?|fibroblasts?|tissues?)\s+(?:were|are|was|is)\s+(?:cultured|incubated)\b",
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
    r"\b(?:freshly\s+)?(?:isolated|dissociated|harvested)\s+(?:[\w-]+\s+){0,6}(?:cells?|neurons?|macrophages?|cardiomyocytes?|fibroblasts?|stem cells?|nscs?|tissues?|organs?|platelets?)\b",
    r"\b(?:cells?|neurons?|macrophages?|cardiomyocytes?|fibroblasts?|stem cells?|nscs?|tissues?|organs?|platelets?)\s+(?:were\s+)?(?:isolated|dissociated|harvested|excised)\b",
    r"\b(?:tissues?|organs?)\s+(?:were\s+)?(?:excised|harvested|collected)\b",
]
MOTIFS_CELLULES_HUMAINES = [
    r"\bhuman(?:\s+[\w-]+){0,6}\s+(?:cells?|cell lines?|tissues?|stem cells?|macrophages?|neurons?|fibroblasts?|nscs?|platelets?)\b",
    r"\b(?:cells?|tissues?|platelets?)\s+(?:derived|isolated|obtained)\s+from\s+human\b",
    r"\bhuman[- ]derived\s+(?:cells?|cell lines?|tissues?)\b",
    r"\bfreshly isolated human platelets\b",
]
MOTIFS_CELLULES_ANIMALES = [
    r"\b(?:mouse|mice|murine|rat|rats|rabbit|rabbits)(?:\s+[\w-]+){0,6}\s+(?:cells?|cell lines?|tissues?|stem cells?|macrophages?|neurons?|fibroblasts?|nscs?)\b",
    r"\b(?:cells?|tissues?|neurons?)\s+(?:derived|isolated|obtained)\s+from\s+(?:mouse|mice|murine|rat|rats|rabbit|rabbits)\b",
    r"\b(?:mouse|mice|murine|rat|rats|rabbit|rabbits)[- ]derived\s+(?:cells?|cell lines?|tissues?)\b",
]

# Espèces fréquentes, avec noms communs et adjectifs zoologiques.
MOTIF_ESPECES_ANIMALES = (
    r"\b(?:mouse|mice|murine|rat|rats|rabbit|rabbits|dog|dogs|canine|cat|cats|feline|"
    r"guinea pigs?|hamsters?|pig|pigs|porcine|swine|sheep|ovine|goat|goats|cattle|bovine|"
    r"monkey|monkeys|macaque|macaques|non[- ]human primates?|zebrafish|fish|chickens?|chicks?|"
    r"ferrets?|horses?|equine|drosophila|fruit flies|nematodes?)\b"
)
MOTIFS_ANIMAUX_METHODES = [
    # Espèce immédiatement suivie d'une action appliquée à l'organisme vivant.
    rf"\b(?:rats?|mice|rabbits?|dogs?|cats?|guinea pigs?|hamsters?|pigs?|sheep|goats?|monkeys?|macaques?|zebrafish|animals?)\s+(?:were|was|are|is)\s+(?:randomly\s+)?(?:divided|assigned|treated|injected|exposed|fed|administered|sacrificed|euthanized|underwent|received)\b",
    rf"\b(?:injected|administered|treated|exposed|fed|given)\b.{{0,100}}\b(?:in|into|to)\s+(?:the\s+)?(?:animals?|rats?|mice|rabbits?|dogs?|cats?|guinea pigs?|hamsters?|pigs?|monkeys?|macaques?)\b",
    rf"\b(?:animal|rat|mouse|murine|rabbit|dog|pig)\s+models?\b",
    rf"\bin vivo\b.{{0,120}}{MOTIF_ESPECES_ANIMALES}",
    rf"{MOTIF_ESPECES_ANIMALES}.{{0,120}}\bin vivo\b",
    r"\banimals?\s+were\s+(?:randomly\s+)?(?:divided|assigned|treated|given|administered)\b",
]
MOTIFS_MODELE_CELLULAIRE_ANIMAL = [
    r"\bcultured\s+(?:[\w-]+\s+){0,6}(?:mouse|mice|murine|rat|rats|rabbit|rabbits)\b",
    r"\b(?:isolated|dissociated|harvested)\s+(?:[\w-]+\s+){0,6}(?:mouse|mice|murine|rat|rats|rabbit|rabbits)\b",
    r"\b(?:cells?|tissues?|neurons?)\s+(?:derived|isolated|obtained)\s+from\s+(?:mouse|mice|murine|rat|rats|rabbit|rabbits)\b",
]
MOTIFS_HUMAINS_METHODES = [
    r"\b(?:\d+\s+)?(?:healthy\s+|human\s+)?(?:patients?|subjects?|participants?|volunteers?)\b.{0,180}\b(?:were\s+|was\s+|are\s+|is\s+)?(?:recruited|enrolled|randomi[sz]ed|assigned|received|given|administered|treated|underwent|included|selected|participated|followed|monitored|evaluated|studied)\b",
    r"\b(?:recruited|enrolled|randomi[sz]ed|assigned|received|given|administered|treated|underwent|included|selected|participated|followed|monitored|evaluated|studied)\b.{0,180}\b(?:patients?|subjects?|participants?|volunteers?)\b",
    r"\b(?:healthy|adult|elderly)\s+(?:human\s+)?(?:volunteers?|subjects?|participants?)\b",
    r"\b(?:case report|case series)\b.{0,180}\bpatient\b|\bpatient\b.{0,180}\b(?:case report|case series)\b",
]
MOTIFS_DESIGN_CLINIQUE = [
    r"\bclinical trial\b",
    r"\bphase\s+(?:i|ii|iii|iv|1|2|3|4)\b",
    r"\b(?:randomi[sz]ed|randomised)\b.{0,100}\b(?:trial|study|crossover|cross-over)\b",
    r"\b(?:double|single)[- ]blind\b.{0,100}\b(?:trial|study|crossover|cross-over)\b",
    r"\bplacebo[- ]controlled\b.{0,100}\b(?:trial|study)\b",
    r"\b(?:two-way|two period|cross-over|crossover)\b.{0,100}\bstudy\b",
]
MOTIFS_REVUE = [
    r"\breview\b", r"\bsystematic review\b", r"\bnarrative review\b",
    r"\bliterature review\b", r"\breview of the literature\b",
    r"\bmeta[- ]analysis\b", r"\bscoping review\b", r"\boverview\b",
]
MOTIFS_ESSAI_CHIMIQUE = [
    r"\bstoichiometric\b", r"\bkinetic studies?\b", r"\bstopped[- ]?flow\b",
    r"\bspectrophotometr\w*\b", r"\bgalvinoxyl\b", r"\bcell[- ]free\b",
]
MOTIFS_CAS_CLINIQUE = [r"\bcase report\b", r"\bcase series\b"]


def _normaliser_nom(valeur: Any) -> str:
    texte = unicodedata.normalize("NFKD", str(valeur or ""))
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texte.casefold()).strip()


def _extraire_texte_preuve(etude: dict) -> str:
    phrases = []
    for phrase in (etude or {}).get("sentences", []) or []:
        if isinstance(phrase, str):
            phrases.append(phrase)
            continue
        spans = phrase.get("spans", []) or []
        phrases.append("".join(str(span.get("text") or "") for span in spans))
    return " ".join(phrases)


def _texte_etude(article: dict, etude: dict, resume: str) -> str:
    return " ".join([
        str((article or {}).get("title") or ""),
        str(resume or ""),
        _extraire_texte_preuve(etude or {}),
    ]).lower()


def _extraire_section_methodes(texte: str) -> str:
    """Extrait la section Methods si le résumé PubMed est structuré."""
    texte = texte or ""
    debut = re.search(
        r"\b(?:methods?|materials\s+and\s+methods?|patients?\s+and\s+methods?|"
        r"subjects?\s+and\s+methods?|study\s+design|methodology)\s*[:.]\s*",
        texte,
        flags=re.IGNORECASE,
    )
    if not debut:
        return ""
    suite = texte[debut.end():]
    fin = re.search(
        r"\b(?:results?|findings|conclusions?|discussion|interpretation|"
        r"background|aims?|objectives?)\s*[:.]\s*",
        suite,
        flags=re.IGNORECASE,
    )
    return suite[:fin.start()].strip() if fin else suite.strip()


def _a_un_signal_humain(texte: str, titre: str = "") -> bool:
    methodes = _extraire_section_methodes(texte)
    zone = methodes if methodes else texte
    if any(re.search(m, zone, flags=re.IGNORECASE) for m in MOTIFS_HUMAINS_METHODES):
        return True
    titre_et_texte = f"{titre} {texte}"
    # Un cas clinique isolé est bien une observation humaine, mais pas nécessairement un essai.
    if any(re.search(m, titre_et_texte, flags=re.IGNORECASE) for m in MOTIFS_CAS_CLINIQUE):
        return bool(re.search(r"\bpatient\b", titre_et_texte, flags=re.IGNORECASE))
    return False


def _a_un_signal_animal(texte: str) -> bool:
    methodes = _extraire_section_methodes(texte)
    zone = methodes if methodes else texte
    return any(re.search(m, zone, flags=re.IGNORECASE) for m in MOTIFS_ANIMAUX_METHODES)


def _est_revue(titre: str, texte: str) -> bool:
    # Le titre est le signal principal : les mots « review » peuvent apparaître en citation.
    if any(re.search(m, titre or "", flags=re.IGNORECASE) for m in MOTIFS_REVUE):
        return True
    return bool(re.search(r"\b(?:systematic|narrative|scoping) review\b|\bmeta[- ]analysis\b", texte or "", flags=re.IGNORECASE))


def analyser_etude(article: dict, etude: dict, resume: str = "") -> dict[str, Any]:
    """Analyse une publication et renvoie des statuts explicites et conservateurs."""
    article = article or {}
    titre = str(article.get("title") or "")
    texte = _texte_etude(article, etude or {}, resume or "")
    methodes = _extraire_section_methodes(texte)
    resume_disponible = bool((resume or "").strip())
    revue = _est_revue(titre, texte)
    cas_clinique = any(re.search(m, f"{titre} {texte}", flags=re.IGNORECASE) for m in MOTIFS_CAS_CLINIQUE)
    essai_chimique = any(re.search(m, f"{titre} {texte}", flags=re.IGNORECASE) for m in MOTIFS_ESSAI_CHIMIQUE)

    in_vitro_confirme = any(re.search(m, texte, flags=re.IGNORECASE) for m in MOTIFS_IN_VITRO_CONFIRMES)
    in_vitro_probable = any(re.search(m, texte, flags=re.IGNORECASE) for m in MOTIFS_IN_VITRO_PROBABLES)
    ex_vivo_confirme = any(re.search(m, texte, flags=re.IGNORECASE) for m in MOTIFS_EX_VIVO_CONFIRMES)
    ex_vivo_probable = any(re.search(m, texte, flags=re.IGNORECASE) for m in MOTIFS_EX_VIVO_INDICES)

    cellules_humaines = any(re.search(m, texte, flags=re.IGNORECASE) for m in MOTIFS_CELLULES_HUMAINES)
    cellules_animales = any(re.search(m, texte, flags=re.IGNORECASE) for m in MOTIFS_CELLULES_ANIMALES)
    modele_cellulaire_animal = any(re.search(m, texte, flags=re.IGNORECASE) for m in MOTIFS_MODELE_CELLULAIRE_ANIMAL)

    detection_humains = _a_un_signal_humain(texte, titre)
    detection_animaux_texte = _a_un_signal_animal(texte)
    animal_sup = article.get("animal_study") is True
    in_vivo_generique = bool(re.search(r"\bin vivo\b.{0,160}\b(?:models?|model|assays?)\b|\b(?:models?|assays?)\b.{0,160}\bin vivo\b", methodes or texte, flags=re.IGNORECASE))
    dose_animale = bool(re.search(r"\b\d+(?:\.\d+)?\s*mg\s*/\s*kg\b|\bmg\s*/\s*kg\b", methodes or texte, flags=re.IGNORECASE))
    # Des cellules de rat « cultivées » ne constituent pas une expérimentation
    # sur un rat vivant. Une expérimentation animale reste reconnue si le même
    # résumé décrit aussi explicitement un modèle in vivo ou une administration.
    detection_animaux_confirmee = detection_animaux_texte and (
        not modele_cellulaire_animal or in_vivo_generique
    )
    animal_probable = (
        not detection_animaux_confirmee
        and (animal_sup and in_vivo_generique or (in_vivo_generique and dose_animale))
    )
    detection_animaux = detection_animaux_confirmee or animal_probable

    design_clinique_texte = any(re.search(m, methodes or texte, flags=re.IGNORECASE) for m in MOTIFS_DESIGN_CLINIQUE)
    clinique_sup = article.get("clinical_study") is True
    humaine_sup = article.get("human_study") is True
    clinique = (
        "Oui — indiqué par SUPP.AI" if clinique_sup
        else "Oui — essai avec participants humains" if detection_humains and design_clinique_texte
        else "Oui probable — cas clinique" if cas_clinique
        else "Non renseigné"
    )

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
    elif animal_probable:
        animal = "Oui probable — modèle in vivo / signal SUPP.AI"
    elif not resume_disponible:
        animal = "À vérifier — résumé PubMed indisponible"
    else:
        animal = "Non détecté"

    if detection_humains:
        humain = "Oui — participants humains repérés dans les méthodes"
    elif cellules_humaines:
        humain = "Non — modèle cellulaire d'origine humaine"
    elif humaine_sup and not revue:
        humain = "Oui probable — métadonnée SUPP.AI, participants à confirmer"
    elif not resume_disponible:
        humain = "À vérifier — résumé PubMed indisponible"
    else:
        humain = "Non détecté"

    if revue:
        nature = "Revue / synthèse"
    elif cas_clinique:
        nature = "Cas clinique / série de cas"
    elif detection_humains and design_clinique_texte:
        nature = "Essai clinique chez l'humain"
    elif detection_humains:
        nature = "Étude chez l'humain"
    elif detection_animaux_confirmee or animal_probable:
        nature = "Étude animale"
    elif in_vitro_confirme or in_vitro_probable or ex_vivo_confirme or ex_vivo_probable:
        nature = "Étude expérimentale en laboratoire"
    elif essai_chimique:
        nature = "Essai chimique / biochimique sans modèle cellulaire"
    elif not resume_disponible:
        nature = "Résumé indisponible"
    else:
        nature = "Type non déterminé automatiquement"

    return {
        "texte_complet": texte,
        "methodes": methodes,
        "resume_disponible": resume_disponible,
        "est_revue": revue,
        "est_cas_clinique": cas_clinique,
        "est_essai_chimique": essai_chimique,
        "in_vitro_confirme": in_vitro_confirme,
        "in_vitro_probable": in_vitro_probable,
        "statut_in_vitro": statut_in_vitro,
        "ex_vivo_confirme": ex_vivo_confirme,
        "ex_vivo_probable": ex_vivo_probable,
        "statut_ex_vivo": statut_ex_vivo,
        "detection_cellules_humaines": cellules_humaines,
        "detection_cellules_animales": cellules_animales,
        "modele_cellulaire_animal": modele_cellulaire_animal,
        "detection_humains": detection_humains,
        "detection_animaux_confirmee": detection_animaux_confirmee,
        "detection_animaux_probable": animal_probable,
        "detection_animaux": detection_animaux,
        "detection_clinique_texte": design_clinique_texte,
        "animal": animal,
        "humain": humain,
        "clinique": clinique,
        "nature_publication": nature,
        "in_vivo_generique": in_vivo_generique,
        "humaine_sup": humaine_sup,
        "animal_sup": animal_sup,
        "clinique_sup": clinique_sup,
    }


def _anomalies_audit(article: dict, classification: dict, conflits_metadonnees: list[str] | None = None) -> tuple[list[str], list[str]]:
    """Sépare les alertes nécessitant une vérification des simples informations."""
    article = article or {}
    anomalies: list[str] = []
    informations: list[str] = []
    conflits_metadonnees = conflits_metadonnees or []

    if article.get("retraction") is True:
        anomalies.append("Article signalé comme rétracté : vérification prioritaire.")
    if not classification["resume_disponible"]:
        anomalies.append("Résumé PubMed indisponible : contrôle textuel incomplet.")
    if conflits_metadonnees:
        anomalies.extend(conflits_metadonnees)

    # Une revue n'est pas censée décrire un seul modèle expérimental primaire.
    if not classification["est_revue"]:
        animal_sup = article.get("animal_study")
        if animal_sup is True and not classification["detection_animaux"] and not classification["modele_cellulaire_animal"]:
            anomalies.append("SUPP.AI signale une étude animale, mais les méthodes ne confirment pas ce modèle.")
        elif animal_sup is False and (classification["detection_animaux_confirmee"] or classification["detection_animaux_probable"]):
            anomalies.append("Les méthodes suggèrent une expérimentation animale, contrairement à SUPP.AI.")

        humain_sup = article.get("human_study")
        if humain_sup is True and not classification["detection_humains"] and not classification["detection_cellules_humaines"]:
            informations.append("SUPP.AI suggère un volet humain, mais les méthodes du résumé ne le confirment pas.")
        elif humain_sup is False and classification["detection_humains"]:
            anomalies.append("Les méthodes indiquent des participants humains, contrairement à SUPP.AI.")

        clinique_sup = article.get("clinical_study")
        if clinique_sup is True and not classification["detection_clinique_texte"] and not classification["detection_humains"] and not classification["est_cas_clinique"]:
            informations.append("SUPP.AI signale un volet clinique, mais le résumé ne précise pas le type de participants ou de protocole.")
        elif clinique_sup is False and classification["detection_clinique_texte"] and classification["detection_humains"]:
            anomalies.append("Les méthodes décrivent un essai chez l'humain, contrairement au champ clinique SUPP.AI.")

    if classification["nature_publication"] == "Revue / synthèse":
        informations.append("Publication de synthèse : l'absence de modèle expérimental primaire n'est pas une anomalie.")
    elif classification["nature_publication"] == "Essai chimique / biochimique sans modèle cellulaire":
        informations.append("Essai chimique ou biochimique : l'absence de cellules, de tissus ou d'animaux n'est pas une anomalie.")
    elif classification["nature_publication"] == "Type non déterminé automatiquement":
        informations.append("Type de publication ou modèle non déterminé automatiquement ; lecture du résumé intégral si nécessaire.")

    if classification["est_cas_clinique"] and not classification["detection_clinique_texte"]:
        informations.append("Cas clinique repéré : ce type de publication n'est pas nécessairement un essai clinique.")

    return list(dict.fromkeys(anomalies)), list(dict.fromkeys(informations))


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
        timeout=25,
    )
    reponse.raise_for_status()
    return reponse.json()


@st.cache_data(ttl=86400, show_spinner=False)
def _supp_ai_interaction_detail(interaction_id: str) -> dict:
    reponse = requests.get(
        f"{SUPP_API_BASE}/interaction/{interaction_id}",
        timeout=25,
    )
    reponse.raise_for_status()
    return reponse.json()


@st.cache_data(ttl=86400, show_spinner=False)
def _recuperer_lot_pubmed_cache(pmids: tuple[str, ...]) -> dict[str, str]:
    """Récupère un lot de résumés en une seule requête EFetch XML."""
    if not pmids:
        return {}
    reponse = requests.get(
        PUBMED_EFETCH_URL,
        params={
            "db": "pubmed",
            "id": ",".join(pmids),
            "retmode": "xml",
        },
        timeout=60,
    )
    reponse.raise_for_status()
    root = ET.fromstring(reponse.text)
    resultats: dict[str, str] = {}
    for entree in root.findall(".//PubmedArticle"):
        pmid_node = entree.find(".//MedlineCitation/PMID")
        if pmid_node is None or not (pmid_node.text or "").strip():
            continue
        pmid = pmid_node.text.strip()
        morceaux: list[str] = []
        for bloc in entree.findall(".//Article/Abstract/AbstractText"):
            texte = "".join(bloc.itertext()).strip()
            if not texte:
                continue
            etiquette = bloc.attrib.get("Label") or bloc.attrib.get("NlmCategory")
            morceaux.append(f"{etiquette}: {texte}" if etiquette else texte)
        if morceaux:
            resultats[pmid] = "\n".join(morceaux)
    return resultats


def recuperer_resumes_pubmed_batch(
    pmids: Iterable[Any],
    fallback_callback: Callable[[Any], str] | None = None,
    progress_callback: Callable[[float, str], None] | None = None,
) -> dict[str, str]:
    """Récupère les résumés par lots de 100, puis utilise le fallback si besoin."""
    ids = list(dict.fromkeys(str(p).strip() for p in pmids if str(p or "").strip()))
    resumes: dict[str, str] = {}
    lots = [ids[i:i + PUBMED_BATCH_SIZE] for i in range(0, len(ids), PUBMED_BATCH_SIZE)]
    total_lots = max(1, len(lots))

    for numero, lot in enumerate(lots, start=1):
        try:
            resumes.update(_recuperer_lot_pubmed_cache(tuple(lot)))
        except (requests.RequestException, ET.ParseError, ValueError):
            # Le fallback individuel PubMed/Europe PMC sera tenté ci-dessous.
            pass
        if progress_callback:
            progress_callback(
                0.35 + 0.35 * numero / total_lots,
                f"Résumés PubMed récupérés : lot {numero}/{total_lots} ({len(resumes)} résumés).",
            )
        if numero < total_lots:
            time.sleep(0.36)  # rester sous la limite publique habituelle d'EFetch

    manquants = [pmid for pmid in ids if not resumes.get(pmid)]
    if fallback_callback and manquants:
        total_manquants = len(manquants)
        for index, pmid in enumerate(manquants, start=1):
            try:
                resumes[pmid] = fallback_callback(pmid) or ""
            except Exception:
                resumes[pmid] = ""
            if progress_callback and (index == total_manquants or index % 10 == 0):
                progress_callback(
                    0.70 + 0.10 * index / total_manquants,
                    f"Récupération complémentaire : {index}/{total_manquants} résumés manquants.",
                )
    return resumes


def _trouver_agents_plante(nom_commun: str, nom_scientifique: str) -> list[dict]:
    correspondances: dict[str, dict] = {}
    requetes: list[str] = []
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


def _cle_publication(article: dict) -> str:
    pmid = str((article or {}).get("pmid") or "").strip()
    if pmid:
        return f"PMID:{pmid}"
    doi = str((article or {}).get("doi") or "").strip().casefold()
    if doi:
        return f"DOI:{doi.removeprefix('https://doi.org/').removeprefix('doi:')}"
    titre = _normaliser_nom((article or {}).get("title") or "")
    annee = str((article or {}).get("year") or "")
    return f"TITRE:{annee}:{titre}"


def _valeur_bool_agregee(valeurs: set[bool]) -> tuple[bool | None, bool]:
    if True in valeurs and False in valeurs:
        return None, True
    if True in valeurs:
        return True, False
    if False in valeurs:
        return False, False
    return None, False


def auditer_toutes_les_plantes(
    plantes: pd.DataFrame,
    recuperer_resume_pubmed: Callable[[Any], str] | None = None,
    progress_callback: Callable[[float, str], None] | None = None,
    batch_resume_callback: Callable[..., dict[str, str]] | None = None,
) -> pd.DataFrame:
    """Audite les plantes et produit une ligne par publication unique."""
    colonnes = [
        "Publication ID", "Titre", "Année", "PMID", "DOI", "Nature de la publication",
        "In vitro", "Ex vivo", "Chez l'humain", "Animale", "Clinique",
        "Origine cellulaire humaine", "Origine cellulaire animale",
        "Plantes associées", "Noms scientifiques", "Substances associées",
        "Agents SUPP.AI", "Interactions SUPP.AI", "Nombre d'associations",
        "Résumé disponible", "État de l'audit", "Points à vérifier", "Informations",
    ]
    if plantes is None or plantes.empty:
        return pd.DataFrame(columns=colonnes)

    publications: dict[str, dict[str, Any]] = {}
    lignes_sans_etude: list[dict[str, Any]] = []
    total_plantes = len(plantes)

    # PHASE 1 — collecter les études et regrouper les doublons par publication.
    for index, (_, plante) in enumerate(plantes.iterrows(), start=1):
        commun = str(plante.get("nom_commun", "") or "").strip()
        scientifique = str(plante.get("nom_scientifique", "") or "").strip()
        nom_affiche = commun or scientifique or f"Plante {index}"
        if progress_callback:
            progress_callback(0.35 * (index - 1) / total_plantes, f"Recherche de {nom_affiche} dans SUPP.AI…")

        try:
            agents = _trouver_agents_plante(commun, scientifique)
            if not agents:
                lignes_sans_etude.append({
                    "Publication ID": "", "Titre": "", "Année": "", "PMID": "", "DOI": "",
                    "Nature de la publication": "Aucune correspondance SUPP.AI",
                    "Plantes associées": nom_affiche, "Noms scientifiques": scientifique,
                    "Substances associées": "", "Agents SUPP.AI": "", "Interactions SUPP.AI": "",
                    "Nombre d'associations": 0, "Résumé disponible": "Non", "In vitro": "Non évalué",
                    "Ex vivo": "Non évalué", "Chez l'humain": "Non évalué", "Animale": "Non évalué",
                    "Clinique": "Non évalué", "Origine cellulaire humaine": "Non évaluée",
                    "Origine cellulaire animale": "Non évaluée", "État de l'audit": "À vérifier",
                    "Points à vérifier": "Aucune correspondance exacte trouvée dans le nom préféré ou les synonymes SUPP.AI.",
                    "Informations": "Aucune recherche d'interactions n'a pu être effectuée pour cette plante.",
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
                    par_page = int(donnees_page.get("interactions_per_page") or 50)
                    if total is not None:
                        pages_max = max(1, math.ceil(int(total) / max(1, par_page)))
                    else:
                        pages_max = page + 1 if len(interactions) >= par_page else page

                    for interaction in interactions:
                        iid = str(interaction.get("interaction_id") or "")
                        interaction_detail = interaction
                        if iid and not interaction.get("evidence"):
                            try:
                                interaction_detail = _supp_ai_interaction_detail(iid)
                            except requests.RequestException:
                                interaction_detail = interaction

                        agent_associe = interaction_detail.get("agent") or interaction.get("agent") or {}
                        substance = str(agent_associe.get("preferred_name") or "Substance non précisée")
                        preuves = interaction_detail.get("evidence", []) or []
                        if not preuves:
                            lignes_sans_etude.append({
                                "Publication ID": "", "Titre": "", "Année": "", "PMID": "", "DOI": "",
                                "Nature de la publication": "Aucune étude détaillée",
                                "Plantes associées": nom_affiche, "Noms scientifiques": scientifique,
                                "Substances associées": substance, "Agents SUPP.AI": nom_agent,
                                "Interactions SUPP.AI": iid, "Nombre d'associations": 1,
                                "Résumé disponible": "Non", "In vitro": "Non évalué", "Ex vivo": "Non évalué",
                                "Chez l'humain": "Non évalué", "Animale": "Non évalué", "Clinique": "Non évalué",
                                "Origine cellulaire humaine": "Non évaluée", "Origine cellulaire animale": "Non évaluée",
                                "État de l'audit": "À vérifier",
                                "Points à vérifier": "SUPP.AI ne renvoie pas de référence d'étude détaillée pour cette interaction.",
                                "Informations": "Interaction conservée, mais aucune publication associée n'a été fournie.",
                            })
                            continue

                        for preuve in preuves:
                            article = preuve.get("paper", {}) or {}
                            cle = _cle_publication(article)
                            if cle.endswith(":"):
                                cle += f"sans-identifiant:{cui}:{iid}"
                            if cle not in publications:
                                publications[cle] = {
                                    "article": dict(article),
                                    "sentences": {},
                                    "associations": {},
                                    "metadata": defaultdict(set),
                                }
                            enregistrement = publications[cle]
                            for champ in ("animal_study", "human_study", "clinical_study"):
                                valeur = article.get(champ)
                                if isinstance(valeur, bool):
                                    enregistrement["metadata"][champ].add(valeur)
                            for champ, valeur in article.items():
                                if valeur not in (None, "") and enregistrement["article"].get(champ) in (None, ""):
                                    enregistrement["article"][champ] = valeur
                            for phrase in preuve.get("sentences", []) or []:
                                texte_phrase = _extraire_texte_preuve({"sentences": [phrase]}).strip()
                                if texte_phrase:
                                    enregistrement["sentences"][_normaliser_nom(texte_phrase)] = texte_phrase
                            association = (
                                nom_affiche, scientifique, nom_agent, iid, substance
                            )
                            enregistrement["associations"][association] = association

                    if progress_callback:
                        progression_plante = min(1.0, page / max(1, pages_max))
                        progression_globale = 0.35 * ((index - 1 + progression_plante) / total_plantes)
                        progress_callback(progression_globale, f"{nom_affiche} — page {page}/{pages_max}, {len(publications)} publications uniques collectées…")
                    if not interactions or page >= pages_max:
                        break
                    page += 1

                if page > 200 and pages_max > 200:
                    lignes_sans_etude.append({
                        "Publication ID": "", "Titre": "", "Année": "", "PMID": "", "DOI": "",
                        "Nature de la publication": "Pagination incomplète",
                        "Plantes associées": nom_affiche, "Noms scientifiques": scientifique,
                        "Substances associées": "", "Agents SUPP.AI": nom_agent,
                        "Interactions SUPP.AI": "", "Nombre d'associations": 0,
                        "Résumé disponible": "Non", "In vitro": "Non évalué", "Ex vivo": "Non évalué",
                        "Chez l'humain": "Non évalué", "Animale": "Non évalué", "Clinique": "Non évalué",
                        "État de l'audit": "À vérifier",
                        "Points à vérifier": "La limite de sécurité de 200 pages a été atteinte ; la collecte peut être incomplète.",
                        "Informations": "Vérifier le nombre total de pages disponible dans SUPP.AI.",
                    })
        except (requests.RequestException, ValueError, TypeError) as erreur:
            lignes_sans_etude.append({
                "Publication ID": "", "Titre": "", "Année": "", "PMID": "", "DOI": "",
                "Nature de la publication": "Erreur de récupération",
                "Plantes associées": nom_affiche, "Noms scientifiques": scientifique,
                "Substances associées": "", "Agents SUPP.AI": "", "Interactions SUPP.AI": "",
                "Nombre d'associations": 0, "Résumé disponible": "Non", "In vitro": "Non évalué",
                "Ex vivo": "Non évalué", "Chez l'humain": "Non évalué", "Animale": "Non évalué",
                "Clinique": "Non évalué", "Origine cellulaire humaine": "Non évaluée",
                "Origine cellulaire animale": "Non évaluée", "État de l'audit": "À vérifier",
                "Points à vérifier": f"Erreur de récupération : {erreur}", "Informations": "Relancer la recherche pour cette plante après vérification de la connexion.",
            })

    # PHASE 2 — récupérer tous les résumés PubMed uniques en lots.
    pmids = [
        str(record["article"].get("pmid")).strip()
        for record in publications.values()
        if str(record["article"].get("pmid") or "").strip()
    ]
    resumes: dict[str, str] = {}
    if pmids:
        if batch_resume_callback:
            try:
                resumes = batch_resume_callback(
                    pmids,
                    fallback_callback=recuperer_resume_pubmed,
                    progress_callback=progress_callback,
                ) or {}
            except TypeError:
                resumes = batch_resume_callback(pmids) or {}
        elif recuperer_resume_pubmed:
            ids_uniques = list(dict.fromkeys(pmids))
            for i, pmid in enumerate(ids_uniques, start=1):
                try:
                    resumes[pmid] = recuperer_resume_pubmed(pmid) or ""
                except Exception:
                    resumes[pmid] = ""
                if progress_callback and (i % 10 == 0 or i == len(ids_uniques)):
                    progress_callback(0.35 + 0.45 * i / len(ids_uniques), f"Résumés PubMed : {i}/{len(ids_uniques)} publications…")

    # PHASE 3 — classification une fois par publication unique.
    resultat: list[dict[str, Any]] = []
    total_publications = max(1, len(publications))
    for index, (cle, record) in enumerate(publications.items(), start=1):
        article = dict(record["article"])
        conflits: list[str] = []
        for champ, libelle in (
            ("animal_study", "animal"),
            ("human_study", "humain"),
            ("clinical_study", "clinique"),
        ):
            valeur, conflit = _valeur_bool_agregee(record["metadata"].get(champ, set()))
            article[champ] = valeur
            if conflit:
                conflits.append(f"Métadonnées SUPP.AI contradictoires pour le volet {libelle} selon les interactions associées.")

        etude = {"sentences": list(record["sentences"].values())}
        pmid = str(article.get("pmid") or "").strip()
        resume = resumes.get(pmid, "") if pmid else ""
        classification = analyser_etude(article, etude, resume)
        anomalies, informations = _anomalies_audit(article, classification, conflits)
        etat = "Priorité élevée" if article.get("retraction") is True else "À vérifier" if anomalies else "Information" if informations else "Aucun signal d'anomalie détecté"

        associations = list(record["associations"].values())
        plantes_associees = sorted({a[0] for a in associations if a[0]})
        noms_scientifiques = sorted({a[1] for a in associations if a[1]})
        agents = sorted({a[2] for a in associations if a[2]})
        interactions_ids = sorted({a[3] for a in associations if a[3]})
        substances = sorted({a[4] for a in associations if a[4]})
        resultat.append({
            "Publication ID": cle,
            "Titre": article.get("title") or "Titre non renseigné",
            "Année": article.get("year"),
            "PMID": pmid,
            "DOI": article.get("doi") or "",
            "Nature de la publication": classification["nature_publication"],
            "In vitro": classification["statut_in_vitro"],
            "Ex vivo": classification["statut_ex_vivo"],
            "Chez l'humain": classification["humain"],
            "Animale": classification["animal"],
            "Clinique": classification["clinique"],
            "Origine cellulaire humaine": "Oui" if classification["detection_cellules_humaines"] else "Non détectée",
            "Origine cellulaire animale": "Oui" if (
                classification["modele_cellulaire_animal"] or classification["detection_cellules_animales"]
            ) else "Non détectée",
            "Plantes associées": " ; ".join(plantes_associees),
            "Noms scientifiques": " ; ".join(noms_scientifiques),
            "Substances associées": " ; ".join(substances),
            "Agents SUPP.AI": " ; ".join(agents),
            "Interactions SUPP.AI": " ; ".join(interactions_ids),
            "Nombre d'associations": len(associations),
            "Résumé disponible": "Oui" if classification["resume_disponible"] else "Non",
            "État de l'audit": etat,
            "Points à vérifier": " | ".join(anomalies),
            "Informations": " | ".join(informations),
        })
        if progress_callback and (index % 10 == 0 or index == len(publications)):
            progress_callback(0.80 + 0.20 * index / total_publications, f"Classification : {index}/{len(publications)} publications uniques analysées…")

    resultat.extend(lignes_sans_etude)
    if progress_callback:
        total_associations = sum(
            int(ligne.get("Nombre d'associations") or 0)
            for ligne in resultat
        )
        message_fin = (
            f"Audit terminé : {len(publications)} publications uniques "
            f"et {total_associations} associations."
        )
        progress_callback(1.0, message_fin)
    return pd.DataFrame(resultat, columns=colonnes)
