"""Dossier d'un étudiant : révision, historique, explications."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .base import Cause, EtatFait, Statut
from .faits import BaseFaits, Observation
from .moteur import Conclusion, MoteurDefaut, Resultat


# ======================================================================
# G. DOSSIER : session d'un étudiant (révision, historique, explications)
# ======================================================================
@dataclass
class Evenement:
    numero: int
    type: str
    texte: str
    details: Dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:
        return f"EVENT {self.numero:>2} [{self.type}] {self.texte}"


class Dossier:
    """Faits + conclusions + historique d'UN étudiant.

    Toute modification (ajouter / modifier / supprimer un fait) déclenche :
      1. la mise à jour des faits ;
      2. l'identification des règles concernées (graphe de dépendances) ;
      3. le RECALCUL complet des conclusions (aucune conclusion périmée n'est conservée) ;
      4. le retrait en cascade des conclusions invalidées (statut WITHDRAWN) ;
      5. la journalisation (historique des événements).
    """

    def __init__(self, moteur: MoteurDefaut, base: BaseFaits, meta: Dict[str, Any], inconnus: List[str]):
        self.moteur, self.base, self.meta = moteur, base, meta
        self.historique: List[Evenement] = []
        self.resultat: Optional[Resultat] = None
        self.retirees_derniere_revision: List[str] = []
        self._deja: Dict[str, int] = {}          # conclusion -> n° d'événement de 1re production
        self._retiree_a: Dict[str, int] = {}     # conclusion -> n° d'événement du retrait en cours
        self._etat_champs: Dict[str, Tuple[EtatFait, bool]] = {}
        self._log("CHARGEMENT", f"données initiales chargées ({len(base.champs())} champs connus, "
                                f"{len(inconnus)} inconnus)", champs_inconnus=inconnus, meta=dict(meta))
        self._reevaluer(None)

    # ------------------------------------------------------------ journal
    def _log(self, type_: str, texte: str, **details: Any) -> Evenement:
        e = Evenement(len(self.historique) + 1, type_, texte, details)
        self.historique.append(e)
        return e

    # ---------------------------------------------------------- révisions
    def ajouter_fait(self, champ: str, valeur: Any, source: str = "dataset",
                     horodatage: Optional[float] = None) -> Optional[Observation]:
        """Ajoute une observation (peut créer un conflit avec une autre source)."""
        obs = self.base.ajouter(champ, valeur, source, horodatage)
        if obs is None:
            self._log("FAIT_IGNORE", f"{champ} : valeur absente (None/NaN/NA) ignorée, l'état du champ ne change pas",
                      champ=champ)
            return None
        self._log("FAIT_AJOUTE" if obs.valide else "FAIT_INVALIDE",
                  f"{champ} = {obs.valeur} (source {source})" + ("" if obs.valide else f" REJETÉ : {obs.raison_invalide}"),
                  champ=champ, valeur=obs.valeur, source=source)
        self._reevaluer(champ)
        return obs

    def modifier_fait(self, champ: str, valeur: Any, source: str = "dataset",
                      horodatage: Optional[float] = None) -> Optional[Observation]:
        """Remplace la valeur fournie par CETTE source (ou l'ajoute si elle n'en avait pas)."""
        ancienne = [o.valeur for o in self.base.observations(champ) if o.source == source]
        obs, nb = self.base.remplacer(champ, valeur, source, horodatage)
        genre = "FAIT_MODIFIE" if nb else "FAIT_AJOUTE"
        txt = (f"{champ} : {ancienne} -> {obs.valeur}" if nb else f"{champ} = {obs.valeur}") + f" (source {source})"
        if obs is not None and not obs.valide:
            genre, txt = "FAIT_INVALIDE", txt + f" REJETÉ : {obs.raison_invalide}"
        self._log(genre, txt, champ=champ, valeur=getattr(obs, "valeur", None), source=source, anciennes=ancienne)
        self._reevaluer(champ)
        return obs

    def supprimer_fait(self, champ: str, source: Optional[str] = None) -> int:
        """Supprime un fait (toutes sources, ou une seule). Le champ redevient inconnu s'il ne reste rien."""
        nb = self.base.supprimer(champ, source)
        if nb == 0:
            self._log("FAIT_ABSENT", f"{champ} : rien à supprimer", champ=champ)
            return 0
        self._log("FAIT_SUPPRIME", f"{champ} supprimé ({nb} observation(s)"
                  + (f", source {source}" if source else "") + ")", champ=champ, source=source)
        self._reevaluer(champ)
        return nb

    # ----------------------------------------------------------- recalcul
    def _reevaluer(self, champ: Optional[str]) -> None:
        if champ is not None:
            self._log("REEVALUATION", f"règles concernées par {champ} : "
                      + (", ".join(self.moteur.regles_concernees_par(champ)) or "aucune"),
                      champ=champ, regles=self.moteur.regles_concernees_par(champ))
        avant = self.resultat
        apres = self.moteur.evaluer(self.base, self._deja.keys())
        self._evenements_donnees()
        self._evenements_regles(avant, apres)
        retirees = []
        for nom in apres.ordre:
            c = apres.conclusions[nom]
            if c.est_derivee:
                self._retiree_a.pop(nom, None)
            elif nom in self._retiree_a:
                c.retiree_a = self._retiree_a[nom]
            if avant is not None and avant.conclusions[nom].est_derivee and not c.est_derivee:
                retirees.append(nom)
        self.retirees_derniere_revision = retirees
        self.resultat = apres
        for a in apres.alertes:
            ancienne = any(x.id == a.id and x.message == a.message for x in (avant.alertes if avant else []))
            if not ancienne:
                self._log("ALERTE", f"{a.id} {a.code} : {a.message}", id=a.id)

    def _evenements_donnees(self) -> None:
        nouveau: Dict[str, Tuple[EtatFait, bool]] = {}
        for champ in self.base.champs():
            r = self.base.resolution(champ)
            nouveau[champ] = (r.etat, r.conflit_resolu)
            avant = self._etat_champs.get(champ, (EtatFait.UNKNOWN, False))
            if r.etat is EtatFait.CONFLICT and avant[0] is not EtatFait.CONFLICT:
                self._log("CONFLIT_DETECTE", f"{champ} : {r.motif}", champ=champ)
            elif r.conflit_resolu and not avant[1]:
                self._log("CONFLIT_RESOLU", f"{champ} : {r.motif}", champ=champ)
            elif r.etat is EtatFait.KNOWN and avant[0] is EtatFait.CONFLICT:
                self._log("CONFLIT_RESOLU", f"{champ} : contradiction levée, valeur {r.valeur}", champ=champ)
        self._etat_champs = nouveau

    def _evenements_regles(self, avant: Optional[Resultat], apres: Resultat) -> None:
        for nom in apres.ordre:
            c = apres.conclusions[nom]
            a = avant.conclusions[nom].statut if avant else None
            derive_a = a is not None and a.est_derivee
            if not derive_a and c.est_derivee:
                e = self._log("REGLE_ACTIVEE", f"{c.regle_id} activée : {nom} {c.statut.value}"
                              + (f" (hypothèses : {'; '.join(c.hypotheses)})" if c.hypotheses else ""),
                              regle=c.regle_id, conclusion=nom, statut=c.statut.value)
                self._deja.setdefault(nom, e.numero)
            elif derive_a and c.est_derivee and a is not c.statut:
                self._log("STATUT_CHANGE", f"{nom} : {a.value} -> {c.statut.value}",
                          conclusion=nom, avant=a.value, apres=c.statut.value)
            elif derive_a and not c.est_derivee:
                if c.cause in (Cause.EXCEPTION_VRAIE, Cause.SUPPLANTEE):
                    self._log("REGLE_BLOQUEE", f"{c.regle_id} bloquée : {c.raisons[0]}", regle=c.regle_id)
                e = self._log("CONCLUSION_RETIREE", f"{nom} retirée ({c.cause}) : {c.raisons[0]}"
                              + (" [cascade]" if c.cause.startswith("dependance") else ""),
                              conclusion=nom, cause=c.cause)
                self._retiree_a[nom] = e.numero
            elif not derive_a and not c.est_derivee and a is not None and a is not c.statut \
                    and c.statut is Statut.BLOCKED:
                self._log("REGLE_BLOQUEE", f"{c.regle_id} bloquée : {c.raisons[0]}", regle=c.regle_id)
            elif avant is None and c.statut is Statut.BLOCKED:
                self._log("REGLE_BLOQUEE", f"{c.regle_id} bloquée : {c.raisons[0]}", regle=c.regle_id)

    # ----------------------------------------------------------- lecture
    def statut(self, nom: str) -> Statut:
        return self.resultat.statut(nom)

    def conclusion(self, nom: str) -> Conclusion:
        return self.resultat.conclusions[nom]

    def expliquer(self, nom: str) -> str:
        return self.resultat.conclusions[nom].explication()

    def expliquer_tout(self, inclure_non_derivees: bool = False) -> str:
        blocs = []
        for n in self.resultat.ordre:
            c = self.resultat.conclusions[n]
            if inclure_non_derivees or c.statut is not Statut.NOT_DERIVED:
                blocs.append(c.explication())
        return "\n\n".join(blocs)

    def historique_texte(self) -> str:
        return "\n".join(str(e) for e in self.historique)
