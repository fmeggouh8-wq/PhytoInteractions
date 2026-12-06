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
