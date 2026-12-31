"""Base de faits : observations, domaines, contradictions."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .base import EtatFait


# ======================================================================
# B. BASE DE FAITS : observations, domaines, contradictions
# ======================================================================
_JETONS_VIDES = {"", "null", "na", "n/a", "nan", "none", "valeur manquante"}

#: Domaines valides par champ. Une valeur hors domaine est REJETÉE (traitée comme
#: inconnue) et signalée par une alerte de qualité ; elle n'est jamais corrigée.
DOMAINES_DEFAUT: Dict[str, Tuple] = {
    "cgpa": ("intervalle", 0, 10),
    "programming_level": ("intervalle", 0, 100),
    "data_analysis_level": ("intervalle", 0, 100),
    "domain_knowledge_level": ("intervalle", 0, 100),
    "problem_solving_level": ("intervalle", 0, 100),
    "backlog_count": ("entier", 0, None),
    "interest_AI": ("ensemble", (0, 1)),
    "interest_software": ("ensemble", (0, 1)),
    "interest_cybersecurity": ("ensemble", (0, 1)),
}

#: Stratégies de résolution d'un conflit entre observations, dans cet ordre.
POLITIQUE_DEFAUT = ("priorite_explicite", "fiabilite", "date")


def normaliser_valeur(valeur: Any) -> Any:
    """None, NaN, '', 'null', 'NA', 'NaN', 'None' -> None (information absente).
    Une chaîne numérique est convertie. Rien n'est converti en 0 ou en False."""
    if valeur is None:
        return None
    if isinstance(valeur, float) and math.isnan(valeur):
        return None
    if isinstance(valeur, str):
        s = valeur.strip()
        if s.lower() in _JETONS_VIDES:
            return None
        try:
            return int(s)
        except ValueError:
            try:
                return float(s)
            except ValueError:
                return s
    return valeur


@dataclass(frozen=True)
class Observation:
    """Une valeur observée pour un champ, avec sa provenance."""
    numero: int
    champ: str
    valeur: Any
    source: str
    horodatage: Optional[float]
    valide: bool = True
    raison_invalide: str = ""


@dataclass
class Resolution:
    """Résultat de la lecture d'un champ."""
    champ: str
    etat: EtatFait
    valeur: Any = None
    retenues: Tuple[Observation, ...] = ()
    ecartees: Tuple[Observation, ...] = ()
    motif: str = ""
    conflit_resolu: bool = False


class BaseFaits:
    """Observations par champ, avec provenance, et résolution des contradictions.

    Politique de conflit (liste ordonnée de stratégies) :
      "priorite_explicite" : ordre de sources défini champ par champ
                             (priorites_explicites = {champ: [source la plus prioritaire, ...]}),
      "fiabilite"          : fiabilité numérique par source (plus haut = plus fiable),
      "date"               : observation la plus récente (si toutes sont datées).
    Une stratégie ne tranche que si elle désigne UNE seule valeur. Sinon la suivante
    est essayée sur les candidats restants. Si rien ne tranche : CONFLICT.
    """

    def __init__(self, politique: Sequence[str] = POLITIQUE_DEFAUT,
                 fiabilites: Optional[Dict[str, float]] = None,
                 priorites_explicites: Optional[Dict[str, Sequence[str]]] = None,
                 domaines: Optional[Dict[str, Tuple]] = None):
        for s in politique:
            if s not in ("priorite_explicite", "fiabilite", "date"):
                raise ValueError(f"stratégie de conflit inconnue : {s}")
        self.politique = tuple(politique)
        self.fiabilites = dict(fiabilites or {})
        self.priorites_explicites = {k: list(v) for k, v in (priorites_explicites or {}).items()}
        self.domaines = dict(DOMAINES_DEFAUT if domaines is None else domaines)
        self._obs: Dict[str, List[Observation]] = {}
        self._compteur = 0

    # ---------------------------------------------------------- écriture
    def _valider(self, champ: str, valeur: Any) -> Tuple[bool, str]:
        dom = self.domaines.get(champ)
        if dom is None:
            return True, ""
        genre = dom[0]
        if genre == "ensemble":
            ok = valeur in dom[1] and not isinstance(valeur, str)
            return ok, "" if ok else f"valeur autorisée : {sorted(dom[1])}"
        if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
            return False, "valeur numérique attendue"
        if genre == "entier" and (isinstance(valeur, float) and not valeur.is_integer()):
            return False, "entier attendu"
        lo, hi = dom[1], dom[2]
        if lo is not None and valeur < lo:
            return False, f"valeur inférieure à {lo}"
        if hi is not None and valeur > hi:
            return False, f"valeur supérieure à {hi}"
        return True, ""

    def ajouter(self, champ: str, valeur: Any, source: str = "dataset",
                horodatage: Optional[float] = None) -> Optional[Observation]:
        """Ajoute une observation. Une valeur None/NaN/NA est IGNORÉE (retourne None) :
        l'absence d'information n'écrase jamais une valeur connue."""
        v = normaliser_valeur(valeur)
        if v is None:
            return None
        ok, raison = self._valider(champ, v)
        self._compteur += 1
        obs = Observation(self._compteur, champ, v, source, horodatage, ok, raison)
        self._obs.setdefault(champ, []).append(obs)
        return obs

    def remplacer(self, champ: str, valeur: Any, source: str = "dataset",
                  horodatage: Optional[float] = None) -> Tuple[Optional[Observation], int]:
        """Remplace les observations de CETTE source pour ce champ. Retourne (nouvelle, nb remplacées)."""
        if normaliser_valeur(valeur) is None:
            raise ValueError("modifier un fait par None est interdit : utiliser supprimer_fait().")
        avant = [o for o in self._obs.get(champ, []) if o.source == source]
        self._obs[champ] = [o for o in self._obs.get(champ, []) if o.source != source]
        return self.ajouter(champ, valeur, source, horodatage), len(avant)

    def supprimer(self, champ: str, source: Optional[str] = None) -> int:
        """Supprime les observations d'un champ (toutes, ou celles d'une source). Retourne le nombre."""
        existantes = self._obs.get(champ, [])
        gardees = [o for o in existantes if source is not None and o.source != source]
        self._obs[champ] = gardees
        return len(existantes) - len(gardees)

    def copie(self) -> "BaseFaits":
        b = BaseFaits(self.politique, self.fiabilites, self.priorites_explicites, self.domaines)
        b._obs = {k: list(v) for k, v in self._obs.items()}
        b._compteur = self._compteur
        return b

    # ----------------------------------------------------------- lecture
    def champs(self) -> List[str]:
        return sorted(c for c, o in self._obs.items() if o)

    def observations(self, champ: str) -> List[Observation]:
        return list(self._obs.get(champ, []))

    def observations_invalides(self) -> List[Observation]:
        return [o for obs in self._obs.values() for o in obs if not o.valide]

    def resolution(self, champ: str) -> Resolution:
        valides = [o for o in self._obs.get(champ, []) if o.valide]
        if not valides:
            return Resolution(champ, EtatFait.UNKNOWN, motif="aucune observation valide")
        if len({o.valeur for o in valides}) == 1:
            return Resolution(champ, EtatFait.KNOWN, valides[0].valeur, tuple(valides))
        candidats = list(valides)
        for strategie in self.politique:
            gagnants = self._gagnants(strategie, champ, candidats)
            if gagnants is None:
                continue
            candidats = gagnants
            valeurs = {o.valeur for o in candidats}
            if len(valeurs) == 1:
                ecartees = tuple(o for o in valides if o not in candidats)
                return Resolution(champ, EtatFait.KNOWN, candidats[0].valeur, tuple(candidats), ecartees,
                                  f"contradiction résolue par {strategie} : {self._decrire(candidats)} retenue", True)
        valeurs = sorted({repr(o.valeur) for o in valides})
        return Resolution(champ, EtatFait.CONFLICT, None, tuple(valides), (),
                          f"valeurs contradictoires non résolues : {', '.join(valeurs)} "
                          f"(sources : {', '.join(sorted({o.source for o in valides}))})")

    def _gagnants(self, strategie: str, champ: str, candidats: List[Observation]) -> Optional[List[Observation]]:
        if strategie == "priorite_explicite":
            ordre = self.priorites_explicites.get(champ)
            if not ordre:
                return None
            rang = {s: i for i, s in enumerate(ordre)}
            presents = [o for o in candidats if o.source in rang]
            if not presents:
                return None
            meilleur = min(rang[o.source] for o in presents)
            return [o for o in presents if rang[o.source] == meilleur]
        if strategie == "fiabilite":
            if not any(o.source in self.fiabilites for o in candidats):
                return None
            meilleur = max(self.fiabilites.get(o.source, float("-inf")) for o in candidats)
            return [o for o in candidats if self.fiabilites.get(o.source, float("-inf")) == meilleur]
        if strategie == "date":
            if any(o.horodatage is None for o in candidats):
                return None
            recent = max(o.horodatage for o in candidats)
            return [o for o in candidats if o.horodatage == recent]
        return None

    @staticmethod
    def _decrire(obs: Sequence[Observation]) -> str:
        return ", ".join(f"{o.valeur} (source {o.source})" for o in obs)
