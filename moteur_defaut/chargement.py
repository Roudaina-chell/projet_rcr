"""Chargement du dataset."""
from __future__ import annotations

import os
import sys
from typing import Any, Dict, List, Optional


_RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # racine du projet


# ======================================================================
# I. DATASET ET DÉMONSTRATION
# ======================================================================
def _convertir_cellule(s: str) -> Any:
    s = s.strip()
    if s == "":
        return None
    try:
        return int(s)
    except ValueError:
        try:
            return float(s)
        except ValueError:
            return s


def _charger_profils_csv(chemin: str) -> List[Dict[str, Any]]:
    """Chargeur CSV de secours (utilisé seulement si donnees.py est introuvable) :
    entiers/flottants convertis, cellule vide -> None (information absente, jamais 0)."""
    import csv
    with open(chemin, newline="", encoding="utf-8-sig") as f:
        return [{k: _convertir_cellule(v or "") for k, v in ligne.items()} for ligne in csv.DictReader(f)]


def charger_dataset(chemin: Optional[str] = None) -> List[Dict[str, Any]]:
    """Charge le dataset via donnees.charger_profils() (ou, si donnees.py est absent, via le chargeur CSV
    de secours ci-dessus) et ajoute `row_id` (n° de ligne du CSV, à partir de 1).
    Chemin : data/dataset_orientation_RCR.csv, sinon le même fichier à côté de default.py.
    `profile_id` est conservé tel quel : 8 valeurs sont dupliquées dans le dataset (signification à confirmer),
    aucune ligne n'est fusionnée ni supprimée."""
    nom = "dataset_orientation_RCR.csv"
    if not chemin:
        chemin = os.path.join(_RACINE, "data", nom)
        if not os.path.exists(chemin) and os.path.exists(os.path.join(_RACINE, nom)):
            chemin = os.path.join(_RACINE, nom)
    try:
        import donnees
        charger = donnees.charger_profils
    except ModuleNotFoundError as exc:
        if exc.name != "donnees":
            raise
        pass  # chargeur CSV intégré
        charger = _charger_profils_csv
    return [dict(p, row_id=i) for i, p in enumerate(charger(chemin), 1)]
