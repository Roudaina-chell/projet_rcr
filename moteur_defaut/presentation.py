"""Affichage organisé pour la présentation. Ne contient aucune règle : il lit les résultats du moteur."""
from __future__ import annotations

from .base import Statut

W = 78
RECOS = (("recommande_IA", "IA"), ("recommande_GL", "Génie Logiciel"), ("recommande_Cyber", "Cybersécurité"))
CHAMPS = (("cgpa", "CGPA"), ("backlog_count", "Matières non validées"),
          ("programming_level", "Programmation"), ("problem_solving_level", "Résolution de problèmes"),
          ("data_analysis_level", "Analyse de données"), ("domain_knowledge_level", "Connaissance du domaine"),
          ("interest_AI", "Intérêt IA"), ("interest_software", "Intérêt logiciel"),
          ("interest_cybersecurity", "Intérêt cyber"))


def titre(texte):
    print("\n" + "=" * W + f"\n  {texte}\n" + "=" * W)


def regles(moteur):
    titre("1. LES RÈGLES")
    groupes = (("Accès", ("ACC",)), ("Caractéristiques de l'étudiant", ("D1", "D2", "D3", "D4", "D6", "D8")),
               ("Recommandations", ("DG", "DI", "DC")), ("Descriptions du profil", ("D5", "D7", "D9")))
    par_id = {r.id: r for r in moteur.regles}
    for nom, ids in groupes:
        print(f"\n  {nom}")
        for i in ids:
            r = par_id[i]
            print(f"    {i:<4}-> {r.conclusion}")
            print(f"          {r.description.rsplit(' -> ', 1)[0].rsplit(' / ', 1)[0]}")


def _ligne(dossier, nom):
    c = dossier.conclusion(nom)
    if c.statut is Statut.CONFIRMED:
        marque = "OUI"
    elif c.statut is Statut.PROVISIONAL:
        marque = "OUI (provisoire)"
    else:
        marque = "NON"
    print(f"    [{c.regle_id}] {nom} : {marque}")
    for raison in (c.raisons if c.est_derivee else c.raisons[:1]):
        print(f"         - {raison}")


def etudiant(dossier, entete):
    print("\n" + "-" * W + f"\n  {entete}\n" + "-" * W)
    print("  Profil")
    for champ, libelle in CHAMPS:
        r = dossier.base.resolution(champ)
        print(f"    {libelle:<26}: {r.valeur if r.valeur is not None else 'inconnu'}")
    print("\n  Raisonnement")
    print("   Accès")
    _ligne(dossier, "accessible")
    for nom, libelle in RECOS:
        print(f"   {libelle}")
        for dep in sorted(dossier.moteur.dependances_directes(nom), key=dossier.resultat.ordre.index):
            if dep != "accessible":
                _ligne(dossier, dep)
        _ligne(dossier, nom)
    print("\n  DÉCISION : " + decision(dossier))


def decision(dossier):
    out = [libelle + (" (provisoire)" if dossier.statut(n) is Statut.PROVISIONAL else "")
           for n, libelle in RECOS if dossier.conclusion(n).est_derivee]
    return ", ".join(out) or "aucune recommandation"


def exemples(moteur, profils):
    titre("2. EXEMPLES TIRÉS DE LA BASE")
    dossiers = [(p, moteur.ouvrir(p)) for p in profils]
    cas = (("Recommandation confirmée", lambda d: any(d.statut(n) is Statut.CONFIRMED for n, _ in RECOS)),
           ("Recommandation provisoire (information manquante)",
            lambda d: any(d.statut(n) is Statut.PROVISIONAL for n, _ in RECOS)),
           ("Règle bloquée par une exception", lambda d: bool(d.resultat.par_statut(Statut.BLOCKED))))
    vus = set()
    for libelle, test in cas:
        for p, d in dossiers:
            if p["row_id"] not in vus and test(d):
                vus.add(p["row_id"])
                etudiant(d, f"{libelle} : étudiant n° {p['row_id']}")
                for c in d.resultat.par_statut(Statut.BLOCKED):
                    print(f"  Bloquée : {c.regle_id} {c.nom} ({c.raisons[0]})")
                break


def revision(moteur):
    titre("3. RAISONNEMENT NON MONOTONE (exemple illustratif)")
    d = moteur.ouvrir({"cgpa": 7.5, "backlog_count": 0, "problem_solving_level": 80,
                       "programming_level": None, "interest_software": 1})

    def etat(moment):
        print(f"\n  {moment}")
        for n in ("bon_programmeur", "recommande_GL"):
            print(f"    {n:<18}: {d.statut(n).value}")

    etat("AVANT : niveau de programmation inconnu")
    d.modifier_fait("programming_level", 40)
    etat("APRÈS : on apprend que programmation = 40")
    print("\n  L'exception de D1 devient vraie : D1 est retirée, puis DG qui en dépend.")


def resume(moteur, profils):
    titre("4. RÉSUMÉ SUR TOUTE LA BASE")
    dossiers = [moteur.ouvrir(p) for p in profils]
    print(f"\n  Étudiants traités : {len(dossiers)}\n")
    print(f"  {'Spécialité':<18}{'Confirmées':>12}{'Provisoires':>13}{'Total':>8}")
    for n, libelle in RECOS:
        c = sum(d.statut(n) is Statut.CONFIRMED for d in dossiers)
        p = sum(d.statut(n) is Statut.PROVISIONAL for d in dossiers)
        print(f"  {libelle:<18}{c:>12}{p:>13}{c + p:>8}")
    aucune = sum(decision(d) == "aucune recommandation" for d in dossiers)
    print(f"\n  Sans recommandation : {aucune}")


def liste(moteur, profils):
    titre("DÉCISION POUR CHAQUE ÉTUDIANT")
    for p in profils:
        print(f"  n° {p['row_id']:>3} : {decision(moteur.ouvrir(p))}")
