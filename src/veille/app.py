"""Console de recherche d'emploi - application web.

Une seule page : voir, trier, declencher, piloter. L'API JSON derriere sert la
page et, accessoirement, permet de scripter depuis un terminal.

Exposition : dans son conteneur (ADR-0002), la console ecoute sur
0.0.0.0:8460 ; le port n'est publie que sur la boucle locale de l'hote, et
l'acces public passe par le tunnel commun. En mode local, sans
`VEILLE_EMPLOI_ENV`, `veille servir` ecoute sur 127.0.0.1.
"""

from __future__ import annotations

import logging
import os
import re
import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import asdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from . import (
    auth, chiffres, config, db, documents, dossier, enrichissement, etats, factice, notifications,
    passkeys, preparation, redaction, reglages, rendu, retouche, suivi,
)
from .config import CHEMIN_DOSSIERS, CHEMIN_KIT, charger_criteres, recharger
from .debit import LimiteDebit, cle_client
from .models import STATUTS
from .planificateur import PLANIFICATEUR

log = logging.getLogger(__name__)

ICI = Path(__file__).resolve().parent

@asynccontextmanager
async def cycle_de_vie(_: FastAPI):
    config.exiger_configuration()  # en prod, sans configuration : pas de console
    db.initialiser()
    reglages.initialiser()
    chiffres.initialiser()
    try:
        passkeys.origine_attendue()
    except passkeys.OrigineInconnue:
        log.error("VEILLE_URL n'est pas definie - la connexion par passkey est indisponible.")
    else:
        if db.compter_passkeys() == 0:
            log.warning(
                "AUCUNE PASSKEY - lance : veille lien, puis ouvre le lien sur ton téléphone"
            )
    # Les cles des notifications naissent ici, dans tous les modes, mode local compris ;
    # presentes, elles restent intactes.
    if not notifications.CHEMIN_VAPID.exists():
        # le sujet VAPID part avec chaque push : l'origine publique, jamais une adresse reelle
        notifications.generer_vapid(
            sujet=notifications.sujet_par_defaut())
    # Un staging a configuration montee porte de vraies offres : le jeu ne s'y mele pas.
    if config.environnement() == "staging" and not config.config_designee():
        factice.charger_au_demarrage()
    PLANIFICATEUR.demarrer()  # purge tout de suite, puis le fil (planificateur.py)
    try:
        yield
    finally:
        PLANIFICATEUR.arreter()


app = FastAPI(title="Veille emploi", docs_url=None, redoc_url=None, openapi_url=None,
              lifespan=cycle_de_vie)
app.mount("/static", StaticFiles(directory=ICI / "static"), name="static")
gabarits = Jinja2Templates(directory=str(ICI / "templates"))

# 20 demandes par minute et par client pour les quatre routes qu'on appelle sans
# session, plus un plafond global de 200 : derriere le tunnel, tout arrive de
# la meme adresse, le client se lit dans `CF-Connecting-IP` (voir debit.py).
# Les routes a session ne comptent pas : qui use le budget bloque la connexion
# et l'ajout d'un appareil, jamais une session deja ouverte.
LIMITE_AUTH = LimiteDebit(20, timedelta(minutes=1))
LIMITE_GLOBALE = LimiteDebit(200, timedelta(minutes=1))
ROUTES_ANONYMES = frozenset({
    "/api/auth/lien/options",
    "/api/auth/lien",
    "/api/auth/connexion/options",
    "/api/auth/connexion",
})

METHODES_ECRITURE = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _erreur(statut: int, code: str) -> JSONResponse:
    return JSONResponse({"erreur": code}, status_code=statut)


def _refus_sans_configuration() -> JSONResponse | None:
    """Le refus des routes qui noteraient des offres : sans configuration designee,
    elles le feraient avec l'exemple. None quand une configuration est designee."""
    if config.config_designee():
        return None
    return _erreur(409, "configuration_non_designee")


def _sert_l_exemple_par_oubli() -> bool:
    """En mode local, sans `VEILLE_EMPLOI_ENV`, la console sert la configuration que désigne
    VEILLE_CONFIG : si rien n'est désigné, elle sert l'exemple par oubli. Le staging et la CI
    le servent par contrat."""
    return config.environnement() is None and not config.config_designee()


def _refus_sans_configuration_hors_conteneur() -> JSONResponse | None:
    """Le refus des gestes sur une offre (générer un dossier ou une relance, la recalculer,
    affiner sa lettre) quand la console sert l'exemple par oubli : ils emploieraient ses
    critères, ses gabarits et sa consigne, au nom de Camille Exemple. Le staging et la CI les
    gardent ; les lectures restent ouvertes. None sinon."""
    if _sert_l_exemple_par_oubli():
        return _erreur(409, "configuration_non_designee")
    return None


# --------------------------------------------------------------------------
# Cookie, debit et origine, autour de chaque requete
#
# Starlette enveloppe chaque middleware autour des precedents : le DERNIER
# declare voit la requete le premier. L'origine est declaree apres le debit
# pour passer avant lui : une page etrangere n'use pas le budget.
# --------------------------------------------------------------------------


@app.middleware("http")
async def reposer_le_cookie(request: Request, suite):
    """Une session prolongee pendant la requete repose son cookie (180 jours de
    plus), quelle que soit la route. Sauf si la reponse pose deja le cookie :
    une session fermee l'efface, une session ouverte pose le sien."""
    reponse = await suite(request)
    jeton = auth.cookie_a_reposer(request)
    if jeton and not any(entete.startswith(f"{auth.nom_cookie()}=")
                         for entete in reponse.headers.getlist("set-cookie")):
        auth.poser_cookie(reponse, jeton)
    return reponse


@app.middleware("http")
async def limiter_le_debit(request: Request, suite):
    if request.method == "POST" and request.url.path in ROUTES_ANONYMES:
        cle = cle_client(request)
        # Une demande refusee ne compte nulle part : le client d'abord (refuse, il
        # ne touche pas le plafond global), puis le global, et le client n'est
        # compte qu'une fois les deux acceptes. Deux verrous distincts : une course
        # entre `disponible` et `enregistrer` peut laisser passer une demande de plus.
        if not LIMITE_AUTH.disponible(cle) or not LIMITE_GLOBALE.autoriser():
            return _erreur(429, "trop_de_demandes")
        LIMITE_AUTH.enregistrer(cle)
    return await suite(request)


@app.middleware("http")
async def controler_l_origine(request: Request, suite):
    """Toute ecriture vient de la console elle-meme, en-tete absent compris :
    l'API, et aussi `POST /deconnexion`."""
    chemin = request.url.path
    if request.method in METHODES_ECRITURE:
        try:
            attendue, _ = passkeys.origine_attendue()
        except passkeys.OrigineInconnue:
            # Le controle n'a pas pu tourner : rien ne passe. La connexion le dit
            # (503, que sa page traduit) ; le reste de l'API refuse l'origine.
            if chemin.startswith("/api/auth/"):
                return _erreur(503, "origine_inconnue")
            return _erreur(403, "origine")
        if request.headers.get("origin") != attendue:
            return _erreur(403, "origine")
    return await suite(request)


CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data:; font-src 'self'; object-src 'none'; base-uri 'none'; "
       "frame-ancestors 'none'; form-action 'self'")


# Declare en dernier : il voit la requete le premier et enveloppe tout, refus de
# l'origine (403) et du debit (429) compris.
@app.middleware("http")
async def en_tetes_de_securite(request: Request, suite):
    reponse = await suite(request)
    # setdefault : une route qui pose sa propre CSP, plus stricte, n'est pas ecrasee.
    reponse.headers.setdefault("Content-Security-Policy", CSP)
    # same-origin et non no-referrer : sous no-referrer, Chromium envoie `Origin: null` avec un
    # formulaire du meme site, et controler_l_origine refuse POST /deconnexion. same-origin
    # n'envoie jamais l'adresse a un autre site.
    reponse.headers.setdefault("Referrer-Policy", "same-origin")
    # Un fichier servi se lit selon le type annonce, jamais selon ce que le navigateur devine.
    reponse.headers.setdefault("X-Content-Type-Options", "nosniff")
    return reponse


@app.exception_handler(passkeys.OrigineInconnue)
async def origine_inconnue(_request: Request, _exc: passkeys.OrigineInconnue):
    return _erreur(503, "origine_inconnue")


# --------------------------------------------------------------------------
# Connexion
# --------------------------------------------------------------------------



def empreinte_statique(nom: str) -> str:
    """Suffixe d'URL derive du contenu du fichier.

    Sans lui, le navigateur — et surtout la PWA installee — continue de servir
    l'ancienne feuille de style apres une mise a jour. Vu a l'ecran : les
    nouveaux reperes s'affichaient en texte brut parce que le CSS datait.
    """
    from hashlib import blake2s

    chemin = Path(__file__).resolve().parent / "static" / nom
    try:
        return blake2s(chemin.read_bytes(), digest_size=6).hexdigest()
    except OSError:
        return "0"


def _avec_l_offre(chemin: str, request: Request) -> str:
    """`chemin`, avec l'offre, ou le dossier, qu'une notification demande (`?offre=<id>`,
    `?dossier=<id>`).

    Seul un entier positif passe : la page de connexion est ouverte a tous, et cette
    valeur finit dans une adresse.
    """
    for cle in ("offre", "dossier"):
        demandee = request.query_params.get(cle, "")
        if re.fullmatch(r"[1-9][0-9]{0,17}", demandee):
            return f"{chemin}?{cle}={demandee}"
    return chemin


@app.get("/connexion", response_class=HTMLResponse)
def page_connexion(request: Request, erreur: str = ""):
    if auth.session_courante(request):
        return RedirectResponse(_avec_l_offre("/", request), status_code=303)
    try:
        passkeys.origine_attendue()
        origine_connue = True
    except passkeys.OrigineInconnue:
        origine_connue = False
    # Signature Starlette actuelle : (request, nom, contexte).
    return gabarits.TemplateResponse(
        request,
        "connexion.html",
        {
            "erreur": erreur,
            "nb_passkeys": db.compter_passkeys(),
            "origine_connue": origine_connue,
            "suite": _avec_l_offre("/", request),
            "v_js": empreinte_statique("connexion.js"),
        },
    )


@app.get("/lien", response_class=HTMLResponse)
def page_lien(request: Request):
    """La page d'un lien de connexion, sans session. Le jeton est dans le
    fragment : il n'arrive jamais ici, seulement dans le corps de
    `POST /api/auth/lien/options`."""
    return gabarits.TemplateResponse(
        request, "lien.html", {"v_js": empreinte_statique("connexion.js")}
    )


@app.post("/deconnexion")
def deconnexion(request: Request):
    session = auth.session_courante(request)
    if session is not None:
        auth.fermer_session(session["id"])
    reponse = RedirectResponse("/connexion", status_code=303)
    auth.effacer_cookie(reponse)
    return reponse


# --------------------------------------------------------------------------
# Passkeys : le lien enregistre une passkey, la passkey ouvre une session
#
# Le texte d'un refus (`CeremonieInvalide`) ne part jamais au client : il
# porte la raison, en partie fournie par le client. Seuls les codes fixes
# sortent ; la raison est deja au journal (passkeys.py).
# --------------------------------------------------------------------------


class DemandeLien(BaseModel):
    jeton: str = ""


class ReponseCeremonie(BaseModel):
    cle: str = ""
    reponse: Any = None


def _appareil(request: Request) -> str:
    return auth.appareil_depuis(request.headers.get("user-agent", ""))


def _session_ouverte(appareil: str) -> JSONResponse:
    reponse = JSONResponse({"ok": True})
    auth.poser_cookie(reponse, auth.ouvrir_session(appareil))
    return reponse


@app.post("/api/auth/lien/options")
def api_lien_options(corps: DemandeLien):
    """Le lien est verifie, pas consomme : un double appui ouvre deux
    ceremonies, et seule la premiere inscription verifiee le consomme."""
    lien_id = auth.lien_ouvert(corps.jeton)
    if lien_id is None:
        return _erreur(400, "lien_invalide")
    cle, options = passkeys.options_inscription(lien_id)
    return {"cle": cle, "options": options}


@app.post("/api/auth/lien")
def api_lien(request: Request, corps: ReponseCeremonie):
    """L'inscription est verifiee, PUIS le lien consomme : un lien deja servi
    n'enregistre rien et n'ouvre aucune session."""
    try:
        inscription = passkeys.verifier_inscription(corps.cle, corps.reponse)
    except passkeys.CeremonieInvalide:
        return _erreur(400, "lien_invalide")
    if not auth.consommer_lien(inscription.lien_id):
        log.warning("passkeys, inscription refusée : lien déjà consommé")
        return _erreur(400, "lien_invalide")
    appareil = _appareil(request)
    try:
        db.enregistrer_passkey(
            inscription.identifiant,
            inscription.cle_publique,
            inscription.compteur,
            inscription.transports,
            appareil,
            auth._iso(auth.maintenant()),
        )
    except sqlite3.IntegrityError:
        # Le meme identifiant deja en base : un refus, jamais une 500.
        log.warning("passkeys, inscription refusée : passkey déjà enregistrée")
        return _erreur(400, "lien_invalide")
    return _session_ouverte(appareil)


@app.post("/api/auth/connexion/options")
def api_connexion_options():
    cle, options = passkeys.options_connexion()
    return {"cle": cle, "options": options}


@app.post("/api/auth/connexion")
def api_connexion(request: Request, corps: ReponseCeremonie):
    try:
        passkeys.verifier_connexion(corps.cle, corps.reponse)
    except passkeys.CeremonieInvalide:
        return _erreur(400, "connexion_impossible")
    return _session_ouverte(_appareil(request))


# --------------------------------------------------------------------------
# Appareils : les sessions ouvertes, et un lien pour en ajouter un
# --------------------------------------------------------------------------


def _sessions_ouvertes() -> list[dict]:
    return db.lister_sessions(auth._iso(auth.maintenant()))


@app.get("/api/auth/appareils")
def api_appareils(session: dict = Depends(auth.exiger_session)):
    """Les sessions ouvertes, et les passkeys en lecture seule : une passkey
    inconnue doit se remarquer. Elle se retire sur le serveur
    (`veille passkeys --retirer`), jamais d'ici."""
    return {
        "sessions": [
            {
                "id": s["id"],
                "appareil": s["appareil"],
                "cree_le": s["cree_le"],
                "vue_le": s["vue_le"],
                "courante": s["id"] == session["id"],
            }
            for s in _sessions_ouvertes()
        ],
        # Ni la cle publique ni l'identifiant WebAuthn.
        "passkeys": [
            {
                "id": p["id"],
                "appareil": p["appareil"],
                "cree_le": p["cree_le"],
                "utilisee_le": p["utilisee_le"],
            }
            for p in db.lister_passkeys()
        ],
    }


@app.delete("/api/auth/sessions/{session_id}")
def api_deconnecter(session_id: int, session: dict = Depends(auth.exiger_session)):
    if all(s["id"] != session_id for s in _sessions_ouvertes()):
        return _erreur(404, "inconnue")
    auth.fermer_session(session_id)
    reponse = JSONResponse({"ok": True})
    if session_id == session["id"]:
        auth.effacer_cookie(reponse)
    return reponse


@app.post("/api/auth/lien/creer", dependencies=[Depends(auth.exiger_session)])
def api_lien_creer(corps: ReponseCeremonie):
    """Une session volee ne suffit pas a enregistrer une passkey de plus : il
    faut une touche de passkey fraiche (la ceremonie de connexion, a usage
    unique, valable cinq minutes). Aucune session n'est ouverte ici."""
    origine, _rp_id = passkeys.origine_attendue()  # OrigineInconnue -> 503
    try:
        passkeys.verifier_connexion(corps.cle, corps.reponse)
    except passkeys.CeremonieInvalide:
        return _erreur(400, "connexion_impossible")
    jeton = auth.creer_lien("appareil")
    lien_id = auth.lien_ouvert(jeton)
    expire_le = next(
        (lien["expire_le"] for lien in db.liens_ouverts(auth._iso(auth.maintenant()))
         if lien["id"] == lien_id),
        None,
    )
    return {"adresse": f"{origine}/lien#{jeton}", "expire_le": expire_le}


# --------------------------------------------------------------------------
# Page principale
# --------------------------------------------------------------------------


def _atout_mis_en_avant(criteres) -> dict[str, str] | None:
    """L'atout que la console met en avant, `{cle, libelle, titre, bouton, bouton_titre}`, ou None.

    C'est `atouts.<a>.mis_en_avant` de `criteres.yaml` (un seul atout au plus ;
    s'il y en a plusieurs, le premier). Le JavaScript ne connait aucune cle.
    """
    for cle, atout in criteres.atouts.items():
        info = (atout or {}).get("mis_en_avant")
        if isinstance(info, dict):
            return {
                "cle": cle,
                "libelle": str(info.get("libelle") or atout.get("libelle") or cle),
                "titre": str(info.get("titre") or ""),
                # la bascule de l'atout, en tete de Toutes les offres : son texte, sinon
                # celui de l'etiquette
                "bouton": str(info.get("bouton") or info.get("libelle") or atout.get("libelle") or cle),
                "bouton_titre": str(info.get("bouton_titre") or info.get("titre") or ""),
            }
    return None


@app.get("/", response_class=HTMLResponse)
def console(request: Request):
    if not auth.session_courante(request):
        return RedirectResponse(_avec_l_offre("/connexion", request), status_code=303)
    criteres = charger_criteres()
    cles = notifications.charger_vapid()
    # Un ancien lien d'entree (?filtre=<statut>) se traduit ici : le JS ne connait aucun etat.
    etat_demande = etats.etat_du_lien(request.query_params.get("filtre"))
    return gabarits.TemplateResponse(
        request,
        "index.html",
        {
            "v_css": empreinte_statique("style.css"),
            "v_js": empreinte_statique("app.js"),
            "familles": {k: v.get("libelle", k) for k, v in criteres.familles.items()},
            "seuil_interessant": reglages.lire_seuil(),
            "cle_vapid": cles.publique if cles else "",
            "atout_mis_en_avant": _atout_mis_en_avant(criteres),
            "sert_l_exemple": _sert_l_exemple_par_oubli(),
            "etat_demande": etat_demande,
        },
    )


# --------------------------------------------------------------------------
# API - offres
# --------------------------------------------------------------------------


@app.get("/api/offres", dependencies=[Depends(auth.exiger_session)])
def api_offres(
    statut: str | None = None,
    zone: str | None = None,
    famille: str | None = None,
    atout: str | None = None,
    source: str | None = None,
    recherche: str | None = None,
    inclure_ecartees: bool = False,
    limite: int = 200,
    etat: str | None = None,
):
    from . import completude as _completude

    # Un etat vide vaut aucun etat. Sans etat, la liste montre les offres en cours,
    # sauf si un statut ou inclure_ecartees est donne : ils gardent leur sens.
    etat = etat or None
    statuts = None
    if etat is not None or not (statut or inclure_ecartees):
        try:
            statuts = etats.statuts_du_filtre(etat)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
    filtres = dict(
        statut=statut,
        statuts=statuts,
        zone=zone,
        famille=famille,
        atout=atout,
        source=source,
        recherche=recherche,
        inclure_ecartees=inclure_ecartees,
    )
    offres = db.lister_offres(limite=limite, **filtres)
    total = db.compter_offres(**filtres)
    # Compte en base, comme le total : les offres rendues s'arretent a `limite`.
    seuil = reglages.lire_seuil()
    au_dessus = db.compter_offres(**filtres, score_min=seuil)
    # La complétude voyage AVEC l'offre, mais dans sa propre clé : les deux axes
    # ne se rencontrent jamais dans un meme nombre.
    for o in offres:
        o["completude"] = _completude.evaluer(o).as_dict()
        o["etat"] = etats.etat_de(o)
        # Le texte de l'annonce ne se lit que dans le detail : ici, il alourdit chaque recherche.
        del o["description"]
    return {"offres": offres, "total": total, "au_dessus_du_seuil": au_dessus, "seuil": seuil}


@app.get("/api/affinement", dependencies=[Depends(auth.exiger_session)])
def api_affinement_etat():
    """L'affinement est-il utilisable, et qu'est-ce qui partirait ?"""
    from . import affinement

    d = affinement.disponible()
    return {"possible": d.possible, "raison": d.raison, "remede": d.remede,
            "ce_qui_part": d.ce_qui_part}


@app.post("/api/offres/{offre_id}/affiner", dependencies=[Depends(auth.exiger_session)])
def api_affiner(offre_id: int):
    """Retravaille la lettre DEJA assemblee. Sur demande, jamais automatique.

    La version assemblee n'est pas ecrasee : elle reste sur le disque sous
    `lettre-de-motivation.md`, et la proposition est ecrite a cote. Il doit
    pouvoir revenir en un geste sur un texte qu'il ne reconnait pas.
    """
    from . import affinement

    refus = _refus_sans_configuration_hors_conteneur()
    if refus is not None:
        return refus
    offre = db.lire_offre(offre_id)
    if not offre:
        raise HTTPException(404, "offre inconnue")
    base = dossier.chemin_du_dossier(offre)
    if base is None:
        raise HTTPException(400, "génère d'abord le dossier")
    source = base / "lettre-de-motivation.md"
    if not source.exists():
        raise HTTPException(404, "lettre introuvable")

    r = affinement.affiner(source.read_text(encoding="utf-8"),
                           offre.get("description") or "")
    if r.ok:
        (base / "lettre-affinee.md").write_text(r.texte, encoding="utf-8")
        db.journaliser(offre_id, "lettre_affinee", "proposition enregistrée")
    return r.as_dict()


@app.post("/api/offres/{offre_id}/affiner/appliquer", dependencies=[Depends(auth.exiger_session)])
def api_appliquer_affinement(offre_id: int):
    """Il a relu et il garde la proposition : elle devient la lettre."""
    from . import dossier as _dossier

    refus = _refus_sans_configuration_hors_conteneur()
    if refus is not None:
        return refus
    offre = db.lire_offre(offre_id)
    base = dossier.chemin_du_dossier(offre) if offre else None
    if base is None:
        raise HTTPException(404, "aucun dossier")
    proposition = base / "lettre-affinee.md"
    if not proposition.exists():
        raise HTTPException(404, "aucune proposition à appliquer")
    from . import lettre as _lettre

    # L'ETAT COURANT ENTRE DANS L'HISTORIQUE AVANT D'ETRE REMPLACE. Le nom du
    # fichier d'historique dit QUOI — `003-20261010T2148-assemblee.md` — ce que
    # `lettre-assemblee.md` ne faisait plus des la deuxieme application : il
    # recevait la version COURANTE, donc apres deux affinements il contenait le
    # premier affinement, et « retour a la version assemblee » restaurait un
    # texte produit par un modele.
    #
    # Sauf si l'historique la connait deja (`historiser_si_inconnue`).
    _lettre.historiser_si_inconnue(base, _lettre.lire(base).etat)

    # `lettre-assemblee.md` est garde pour la compatibilite, mais N'EST PLUS
    # ECRASE : il conserve la premiere assemblee, celle que son nom promet.
    ancienne = base / "lettre-assemblee.md"
    if not ancienne.exists():
        ancienne.write_text(
            (base / "lettre-de-motivation.md").read_text(encoding="utf-8"),
            encoding="utf-8")

    (base / "lettre-de-motivation.md").write_text(
        proposition.read_text(encoding="utf-8"), encoding="utf-8")
    _lettre.historiser(base, "affinee")
    resultat = _dossier.regenerer_pdf(base)
    # Le brouillon de Claude qui attendait à côté est maintenant la lettre.
    redaction.dire_pris(base)
    db.journaliser(offre_id, "lettre_affinee_appliquee", "")
    return {"ok": True, "pdf": resultat}


@app.post("/api/offres/{offre_id}/affiner/annuler", dependencies=[Depends(auth.exiger_session)])
def api_annuler_affinement(offre_id: int):
    """Retour a la version assemblee, en un geste."""
    from . import dossier as _dossier

    # Le PDF refait porterait le prefixe de l'exemple (`rendu.prefixe()`).
    refus = _refus_sans_configuration_hors_conteneur()
    if refus is not None:
        return refus
    offre = db.lire_offre(offre_id)
    base = dossier.chemin_du_dossier(offre) if offre else None
    if base is None:
        raise HTTPException(404, "aucun dossier")
    from . import lettre as _lettre

    # LA VERSION ASSEMBLEE, VRAIMENT. On demande a l'historique la derniere
    # version etiquetee `assemblee`, et on ne se rabat sur
    # `lettre-assemblee.md` que faute d'historique — dossier genere avant.
    v = _lettre.derniere_version(base, preparation.ETIQUETTE_ASSEMBLEE)
    regeneree = _lettre.derniere_version(base, preparation.ETIQUETTE_REGENERATION)
    if v is not None:
        contenu = _lettre.texte_de_version(base, v.numero)
        origine = f"historique {v.fichier}"
    else:
        assemblee = base / "lettre-assemblee.md"
        if not assemblee.exists():
            raise HTTPException(404, "aucune version assemblée conservée")
        contenu = assemblee.read_text(encoding="utf-8")
        origine = "lettre-assemblee.md"

    # Ce qu'on remplace entre d'abord dans l'historique : un retour arriere est
    # une NOUVELLE VERSION, jamais une suppression.
    _lettre.historiser(base, "avant-retour-arriere")
    if v is None or (regeneree is not None and regeneree.numero > v.numero):
        # Le texte rendu date peut-etre d'avant la derniere generation : la note
        # du destinataire ne parle pas de lui. Dans le doute, elle part.
        (base / _lettre.NOM_DESTINATAIRE).unlink(missing_ok=True)
    (base / "lettre-de-motivation.md").write_text(contenu, encoding="utf-8")
    # La lettre rendue n'est plus celle qu'il a retouchee.
    (base / _lettre.NOM_META).unlink(missing_ok=True)
    _lettre.historiser(base, "assemblee-restauree")
    resultat = _dossier.regenerer_pdf(base)
    db.journaliser(offre_id, "lettre_assemblee_restauree", origine)
    return {"ok": True, "pdf": resultat, "origine": origine}


@app.get("/api/archive", dependencies=[Depends(auth.exiger_session)])
def api_offres_archivees(depuis: str | None = None, limite: int = 200):
    """Les offres retirees du site.

    Rien n'est supprime : elles gardent leur score, leur explication et leurs
    notes. `nouvelles` compte ce qui est parti a l'archive depuis sa derniere
    visite — une archive automatique ne doit jamais etre invisible.
    """
    return {
        "offres": db.lister_archivees(limite=limite),
        "nouvelles": db.compter_archivees_depuis(depuis),
    }


@app.post("/api/offres/{offre_id}/desarchiver", dependencies=[Depends(auth.exiger_session)])
def api_desarchiver(offre_id: int):
    """Il la ressort. On ne la rearchivera JAMAIS automatiquement."""
    if not db.lire_offre(offre_id):
        raise HTTPException(404, "offre inconnue")
    db.desarchiver(offre_id)
    return {"ok": True, "offre": db.lire_offre(offre_id)}


@app.post("/api/offres/{offre_id}/verifier", dependencies=[Depends(auth.exiger_session)])
def api_verifier_offre(offre_id: int):
    """Verification a la demande, declenchee par lui, sur UNE offre."""
    from . import verification

    refus = _refus_sans_configuration_hors_conteneur()
    if refus is not None:
        return refus
    if not db.lire_offre(offre_id):
        raise HTTPException(404, "offre inconnue")
    d = verification.verifier_offre(offre_id, enrichir=True)
    return {
        "verdict": d.verdict, "detail": d.detail, "archivee": d.archivee,
        "protegee": d.protegee, "enrichie": d.enrichie,
        "offre": db.lire_offre(offre_id),
    }


@app.post("/api/offres/{offre_id}/constat", dependencies=[Depends(auth.exiger_session)])
def api_constat(offre_id: int, en_ligne: bool = False):
    """Son constat a lui, en un appel, dans les deux sens.

    `en_ligne=false` archive immediatement : il a regarde, ca vaut preuve.
    `en_ligne=true` la ressort et la protege d'un rearchivage automatique.
    C'est la reponse aux offres qu'on n'a pas le droit de sonder — et le
    geste doit tenir en UN clic depuis la liste, y compris sur telephone.
    """
    if not db.lire_offre(offre_id):
        raise HTTPException(404, "offre inconnue")
    db.marquer_verifiee_par_edouard(offre_id, encore_en_ligne=en_ligne)
    return {"ok": True, "offre": db.lire_offre(offre_id)}


@app.get("/api/offres/{offre_id}", dependencies=[Depends(auth.exiger_session)])
def api_offre(offre_id: int):
    o = db.lire_offre(offre_id)
    if not o:
        raise HTTPException(404, "offre inconnue")
    o["etat"] = etats.etat_de(o)
    o["revenue"] = etats.revenue(o, date.today())
    # La regle de la preparation, et le texte d'un mail, qui n'est jamais l'annonce entiere :
    # au-dela de 400 caracteres, la collecte ne le marque pas partiel.
    o["extrait"] = preparation.est_un_extrait(o) or (
        (o["source"] or "").startswith("mail:") and not o["enrichi_le"])
    o["annonce_retiree"] = etats.annonce_retiree(o)
    o["meme_poste"] = _les_memes_postes(offre_id)
    o["republiee"] = _republications(o["evenements"])
    preparation.dire_les_incomplets([o])
    return o


_RE_REPUBLIEE = re.compile(r"republiee via (.+?) : (.*)", re.DOTALL)


def _republications(evenements: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Où la collecte a revu ce poste, sous une autre adresse : la dernière fois par source
    (`db.enregistrer_offre` l'écrit dans l'historique au lieu d'ouvrir une seconde offre)."""
    vues = {}
    for e in evenements:
        if e["type"] == "revue" and (lu := _RE_REPUBLIEE.fullmatch(e["detail"] or "")):
            vues[lu[1]] = {"source": lu[1], "url": lu[2], "le": e["horodatage"]}
    return list(vues.values())


def _les_memes_postes(offre_id: int) -> dict[str, Any] | None:
    """Le même poste vu ailleurs : la candidature sous laquelle cette offre se range (`rangee`), ou
    celles qui se rangent sous elle. Aucun : None."""
    offres = {o["id"]: o for o in db.offres_a_rapprocher()}
    rangees = etats.ranger_les_memes_postes(offres.values())
    if offre_id in rangees:
        numeros = [rangees[offre_id]]
    else:
        numeros = [i for i, premiere in rangees.items() if premiere == offre_id]
    if not numeros:
        return None
    return {"rangee": offre_id in rangees,
            "offres": [{**offres[i], "etat": etats.etat_de(offres[i])} for i in numeros]}


class DatesDuSuivi(BaseModel):
    """Les dates qu'on choisit (`suivi.py`). Absente, une date prend son défaut, ou ne change pas."""
    date_candidature: str | None = None
    date_relance_due: str | None = None
    date_entretien: str | None = None
    date_reprise: str | None = None

    def dates(self) -> dict[str, str]:
        return {c: v for c in suivi.COLONNES if (v := getattr(self, c)) is not None}

    def journaliser(self, offre_id: int) -> None:
        if dates := self.dates():
            db.journaliser(offre_id, "dates",
                           ", ".join(f"{c} {v or 'effacée'}" for c, v in dates.items()))


class ChangementStatut(DatesDuSuivi):
    statut: str
    motif: str | None = None
    canal: str | None = None


@app.post("/api/offres/{offre_id}/statut", dependencies=[Depends(auth.exiger_session)])
def api_statut(offre_id: int, corps: ChangementStatut):
    if corps.statut not in STATUTS:
        raise HTTPException(400, f"statut inconnu : {corps.statut}")
    if corps.statut == "ecartee" and not (corps.motif or "").strip():
        # Les motifs d'ecartement sont la donnee qui dira ce que le scoring
        # rate : on refuse d'ecarter sans motif.
        raise HTTPException(400, "un motif est obligatoire pour écarter une offre")
    offre = db.lire_offre(offre_id)
    if not offre:
        raise HTTPException(404, "offre inconnue")
    try:
        dates = suivi.dates_du_statut(corps.statut, corps.dates(), offre, date.today())
    except suivi.DateRefusee as refus:
        raise HTTPException(400, str(refus)) from None
    avant = db.changer_statut(offre_id, corps.statut, motif=corps.motif, canal=corps.canal,
                              dates=dates)
    corps.journaliser(offre_id)
    offre = db.lire_offre(offre_id)
    # `avant` et `apres` reviennent tels quels si le geste s'annule.
    return {"ok": True, "offre": offre, "avant": avant,
            "apres": {cle: offre[cle] for cle in db.CHAMPS_DU_STATUT}}


class AnnulationStatut(BaseModel):
    # L'état que le geste a laissé, et celui d'avant, tels que `api_statut` les a rendus.
    apres: dict[str, str | None]
    avant: dict[str, str | None]


@app.post("/api/offres/{offre_id}/statut/annuler", dependencies=[Depends(auth.exiger_session)])
def api_annuler_statut(offre_id: int, corps: AnnulationStatut):
    """« Annuler », dans le message qui suit un geste."""
    champs = set(db.CHAMPS_DU_STATUT)
    if set(corps.avant) != champs or set(corps.apres) != champs or corps.avant["statut"] not in STATUTS:
        raise HTTPException(400, "l'état d'avant est illisible")
    if not db.annuler_statut(offre_id, corps.apres, corps.avant):
        raise HTTPException(409, "Cette offre a changé depuis : rien n'est annulé.")
    return {"ok": True}


class MiseAJour(DatesDuSuivi):
    notes: str | None = None
    vue: int | None = None
    canal_candidature: str | None = None
    # Memorises par offre : il ne doit pas ressaisir ce qu'il a deja trouve.
    contact_nom: str | None = None
    contact_civilite: str | None = None
    adresse_entreprise: str | None = None
    reference_annonce: str | None = None
    # La langue de ses écrits pour cette offre ; vide, elle se relit dans l'annonce.
    langue_choisie: Literal["", "fr", "en"] | None = None


@app.post("/api/offres/{offre_id}", dependencies=[Depends(auth.exiger_session)])
def api_maj(offre_id: int, corps: MiseAJour):
    offre = db.lire_offre(offre_id)
    if not offre:
        raise HTTPException(404, "offre inconnue")
    champs = {k: v for k, v in corps.model_dump().items() if v is not None}
    demandees = corps.dates()
    if demandees:
        try:
            champs |= suivi.dates_a_modifier(offre["statut"], demandees, offre, date.today())
        except suivi.DateRefusee as refus:
            raise HTTPException(400, str(refus)) from None
    db.maj_champs(offre_id, **champs)
    corps.journaliser(offre_id)
    return {"ok": True}


# --------------------------------------------------------------------------
# API - dossier de candidature
# --------------------------------------------------------------------------


@app.get("/api/offres/{offre_id}/reference", dependencies=[Depends(auth.exiger_session)])
def api_reference(offre_id: int):
    """La reference enregistree, et celle que l'annonce permet de proposer.

    La console PREREMPLIT le champ avec la proposition et montre la phrase
    d'ou elle vient. Elle n'ecrit rien : c'est lui qui enregistre.
    """
    offre = db.lire_offre(offre_id)
    if not offre:
        raise HTTPException(404, "offre inconnue")
    proposition, preuve = dossier.deduire_reference(offre)
    return {"enregistree": offre.get("reference_annonce") or "",
            "proposition": proposition, "preuve": preuve}


@app.get("/api/offres/{offre_id}/completude", dependencies=[Depends(auth.exiger_session)])
def api_completude(offre_id: int):
    """Ce qu'on sait de ce poste — SANS rapport avec le score de correspondance."""
    from . import completude

    offre = db.lire_offre(offre_id)
    if not offre:
        raise HTTPException(404, "offre inconnue")
    return completude.evaluer(offre).as_dict()


@app.get("/api/offres/{offre_id}/entretien", dependencies=[Depends(auth.exiger_session)])
def api_entretien(offre_id: int):
    """Ce qu'on va lui demander en entretien, et pourquoi on le pense.

    Ne part chez personne. Chaque point porte son ancrage : une phrase de
    l'annonce, ou une ligne de son fichier 17. `ancrages_douteux` doit rester
    vide — s'il ne l'est pas, c'est que quelque chose a ete reformule, et
    l'ecran le dit.
    """
    from . import entretien

    offre = db.lire_offre(offre_id)
    if not offre:
        raise HTTPException(404, "offre inconnue")

    pieces: list[str] = []
    d = dossier.chemin_du_dossier(offre)
    if d is not None and d.exists():
        pieces = sorted(f.name for f in d.iterdir() if f.is_file())

    prep = entretien.preparer(offre, pieces=pieces)
    corps = prep.as_dict()
    fichier = entretien.fichier_kit()
    corps["ancrages_douteux"] = entretien.verifier_ancrages(
        prep, offre, fichier.read_text(encoding="utf-8") if fichier else "")
    corps["dossier_genere"] = bool(pieces)
    return corps


class DemandePreparation(BaseModel):
    texte: str | None = None
    forcer: bool = False
    regenerer: bool = False


# Les offres dont la préparation tourne : une seconde est refusée tant que la première dure.
_EN_PREPARATION: set[int] = set()
_VERROU_PREPARATION = threading.Lock()


class PreparationEnCours(redaction.DossierOccupe):
    """La préparation de cette offre tourne déjà, ou sa lettre s'enregistre."""


@contextmanager
def _seule_a_ecrire_le_dossier(offre_id: int) -> Iterator[None]:
    """Une écriture à la fois dans le dossier d'une offre : sa préparation, l'enregistrement de sa
    lettre, ou la pose du brouillon de Claude."""
    with _VERROU_PREPARATION:
        if offre_id in _EN_PREPARATION:
            raise PreparationEnCours
        _EN_PREPARATION.add(offre_id)
    try:
        yield
    finally:
        with _VERROU_PREPARATION:
            _EN_PREPARATION.discard(offre_id)


@app.post("/api/offres/{offre_id}/preparer", dependencies=[Depends(auth.exiger_session)])
def api_preparer(offre_id: int, demande: DemandePreparation):
    """« Je postule » : l'étape suivante de la candidature (`preparation.preparer`)."""
    refus = _refus_sans_configuration_hors_conteneur()
    if refus is not None:
        return refus
    reponse = _ecrire_le_dossier(offre_id, lambda: preparation.preparer(
        offre_id, texte=demande.texte, forcer=demande.forcer, regenerer=demande.regenerer,
    ))
    if isinstance(reponse, dict) and reponse["genere"] and reglages.lire_accord_redaction():
        # Le dossier est rendu avec la lettre assemblée ; le brouillon de Claude la remplace ensuite.
        # Sans l'accord donné dans Réglages, rien ne part seul (ADR-0007).
        _lancer_la_redaction(offre_id)
    return reponse


def _lancer_la_redaction(offre_id: int) -> dict[str, Any]:
    return redaction.lancer(offre_id, lambda: _seule_a_ecrire_le_dossier(offre_id))


def _ecrire_le_dossier(offre_id: int, geste: Callable[[], preparation.Etape]):
    """L'étape que rend `geste`, seul à écrire dans le dossier, ou le refus dit en clair."""
    try:
        with _seule_a_ecrire_le_dossier(offre_id):
            return geste().as_dict()
    except PreparationEnCours:
        return _erreur(409, "preparation_en_cours")
    except preparation.OffreInconnue:
        raise HTTPException(404, "offre inconnue") from None
    except preparation.EtatIncompatible:
        return _erreur(409, "etat_incompatible")
    except retouche.LettreAbsente:
        raise HTTPException(404, "aucune lettre dans ce dossier") from None
    except retouche.LettreChangee:
        return _erreur(409, "lettre_changee")
    except redaction.ChiffreARevoir:
        return _erreur(409, "chiffre_a_revoir")


class DemandeLettre(BaseModel):
    texte: str
    depart: str | None = None


@app.get("/api/offres/{offre_id}/lettre", dependencies=[Depends(auth.exiger_session)])
def api_ouvrir_lettre(offre_id: int):
    """La lettre du dossier, telle que l'éditeur la montre (`retouche.ouvrir`)."""
    return _lire_la_lettre(lambda: retouche.ouvrir(offre_id))


class DemandeDestinataire(BaseModel):
    paragraphes: list[str]
    anciens: list[dict[str, str]]
    nom: str | None = None


@app.post("/api/offres/{offre_id}/lettre/destinataire", dependencies=[Depends(auth.exiger_session)])
def api_poser_destinataire(offre_id: int, demande: DemandeDestinataire):
    """Le texte de l'éditeur avec le destinataire enregistré (`retouche.poser_destinataire`)."""
    return _lire_la_lettre(lambda: retouche.poser_destinataire(
        offre_id, demande.paragraphes, demande.anciens, demande.nom))


class NomDuDestinataire(BaseModel):
    nom: str | None = None


@app.post("/api/offres/{offre_id}/destinataire", dependencies=[Depends(auth.exiger_session)])
def api_adresser(offre_id: int, demande: NomDuDestinataire):
    """Le champ en tête de la lettre : le nom s'y met, et le PDF se refait (`retouche.adresser`)."""
    refus = _refus_sans_configuration_hors_conteneur()
    if refus is not None:
        return refus
    offre = db.lire_offre(offre_id)
    base = dossier.chemin_du_dossier(offre) if offre else None
    if base is not None and (redaction.lire_etat(base) or {}).get("etat") == redaction.EN_COURS:
        # La lettre changée sous elle, la rédaction en cours finirait à côté.
        return _erreur(409, "redaction_en_cours")
    return _ecrire_le_dossier(offre_id, lambda: retouche.adresser(offre_id, demande.nom))


@app.get("/api/offres/{offre_id}/lettre/versions", dependencies=[Depends(auth.exiger_session)])
def api_versions_lettre(offre_id: int):
    """Les versions d'avant de la lettre (`retouche.versions`)."""
    return _lire_la_lettre(lambda: {"versions": retouche.versions(offre_id)})


def _lire_la_lettre(lecture: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    try:
        return lecture()
    except preparation.OffreInconnue:
        raise HTTPException(404, "offre inconnue") from None
    except retouche.LettreAbsente:
        raise HTTPException(404, "aucune lettre dans ce dossier") from None


@app.post("/api/offres/{offre_id}/lettre", dependencies=[Depends(auth.exiger_session)])
def api_enregistrer_lettre(offre_id: int, demande: DemandeLettre):
    """Enregistre la lettre retouchée et refait le PDF (`retouche.enregistrer`)."""
    # Le PDF refait porterait le préfixe de l'exemple (`rendu.prefixe()`).
    refus = _refus_sans_configuration_hors_conteneur()
    if refus is not None:
        return refus
    return _ecrire_le_dossier(offre_id, lambda: retouche.enregistrer(offre_id, demande.texte, demande.depart))


@app.get("/api/offres/{offre_id}/redaction", dependencies=[Depends(auth.exiger_session)])
def api_redaction(offre_id: int):
    """Où en est la rédaction de la lettre ; `etat` vide si elle n'a jamais été demandée."""
    offre = db.lire_offre(offre_id)
    base = dossier.chemin_du_dossier(offre) if offre else None
    etat = redaction.lire_etat(base) if base is not None else None
    acces = redaction.disponible()
    corps = {"possible": acces.possible, "raison": acces.raison,
             "ce_qui_part": redaction.CE_QUI_PART,
             "accord": bool(reglages.lire_accord_redaction()),
             **(redaction.avec_les_choix(base, etat) if etat else {"etat": ""})}
    if corps["etat"] not in ("", redaction.EN_COURS):
        # L'écran, ouvert avant la rédaction, montre encore l'ancienne lettre et ce qui y manquait.
        corps["dossier"] = preparation.dossier_pret(offre)
    return corps


@app.post("/api/offres/{offre_id}/redaction", dependencies=[Depends(auth.exiger_session)])
def api_rediger(offre_id: int):
    """« Rédiger avec Claude » : relance la rédaction sur un dossier prêt."""
    refus = _refus_sans_configuration_hors_conteneur()
    if refus is not None:
        return refus
    return _lancer_la_redaction(offre_id)


class ChoixDeVariante(BaseModel):
    paragraphe: int
    chiffree: bool


@app.post("/api/offres/{offre_id}/redaction/variante", dependencies=[Depends(auth.exiger_session)])
def api_choisir_variante(offre_id: int, choix: ChoixDeVariante):
    """Prend le paragraphe avec ses chiffres, ou revient à celui qui n'en a pas."""
    refus = _refus_sans_configuration_hors_conteneur()
    if refus is not None:
        return refus
    return _ecrire_le_dossier(
        offre_id, lambda: redaction.choisir(offre_id, choix.paragraphe, choix.chiffree))


@app.get("/api/offres/{offre_id}/lettre/lecture", dependencies=[Depends(auth.exiger_session)])
def api_lire_lettre(offre_id: int):
    """La lettre du dossier à lire dans la console, paragraphe par paragraphe : le HTML que le PDF
    met en page, échappé, et d'où vient chacun quand Claude l'a écrit (`redaction.origines`)."""
    offre = db.lire_offre(offre_id)
    repertoire = dossier.chemin_du_dossier(offre) if offre else None
    texte = dossier.lire_lettre(repertoire) if repertoire is not None else None
    if texte is None:
        raise HTTPException(404, "aucune lettre dans ce dossier")
    return {"paragraphes": [
        {"html": rendu.lettre_en_html(bloc), "origine": origine}
        for bloc, origine in redaction.origines(repertoire, rendu.blocs_rendus(texte))]}


@app.get("/api/offres/{offre_id}/dossier/archive", dependencies=[Depends(auth.exiger_session)])
def api_archive(offre_id: int, complet: bool = False):
    offre = db.lire_offre(offre_id)
    repertoire = dossier.chemin_du_dossier(offre) if offre else None
    if repertoire is None:
        raise HTTPException(404, "aucun dossier généré pour cette offre")
    # Par defaut on sert le paquet D'ENVOI : celui qui ne contient que les
    # pieces destinees au recruteur, sous les noms qu'il verra. Le dossier
    # complet — avec sa note de preparation — se demande explicitement.
    # Aucun repli sur l'ancien nom `<dossier>.zip` : ces paquets-la
    # contenaient la fiche de preparation d'entretien. Mieux vaut un 404 qui
    # invite a regenerer qu'un paquet qui emporte son score chez un recruteur.
    noms = ([f"{repertoire.name}-DOSSIER-COMPLET.zip"] if complet
            else [f"{rendu.prefixe()}-candidature.zip"])
    for nom in noms:
        archive = repertoire / nom
        if archive.exists():
            return FileResponse(archive, filename=archive.name,
                                media_type="application/zip")
    raise HTTPException(404, "archive introuvable")


@app.get("/api/offres/{offre_id}/dossier/{nom_fichier}", dependencies=[Depends(auth.exiger_session)])
def api_fichier_dossier(offre_id: int, nom_fichier: str, pour_envoi: bool = False):
    offre = db.lire_offre(offre_id)
    chemin = dossier.chemin_du_dossier(offre) if offre else None
    if chemin is None:
        raise HTTPException(404, "aucun dossier généré")
    base = chemin.resolve()
    cible = (base / nom_fichier).resolve()
    # Barriere anti-traversee : le fichier demande doit rester dans le dossier.
    if not str(cible).startswith(str(base)) or not cible.is_file():
        raise HTTPException(404, "fichier introuvable")
    # Une pièce envoyée seule porte le nom qu'elle a dans le paquet d'envoi.
    return FileResponse(cible, filename=rendu.nom_pour_envoi(cible.name) if pour_envoi else cible.name)


# --------------------------------------------------------------------------
# API - texte complet de l'annonce
# --------------------------------------------------------------------------


@app.get("/api/offres/{offre_id}/enrichissement", dependencies=[Depends(auth.exiger_session)])
def api_politique_enrichissement(offre_id: int):
    """Ce qu'on a le droit de faire sur cette annonce, et pourquoi."""
    offre = db.lire_offre(offre_id)
    if not offre:
        raise HTTPException(404, "offre inconnue")
    p = enrichissement.politique(offre.get("url_canonique") or offre.get("url") or "")
    possible, message = enrichissement.verifier_cadence()
    return {
        "politique": p.as_dict(),
        "cadence_ok": possible,
        "cadence_message": message,
        "deja_enrichie": bool(offre.get("enrichi_le")),
        "enrichi_le": offre.get("enrichi_le"),
        "enrichi_par": offre.get("enrichi_par"),
        "url": offre.get("url_canonique") or offre.get("url") or "",
    }


@app.post("/api/offres/{offre_id}/enrichir", dependencies=[Depends(auth.exiger_session)])
def api_enrichir(offre_id: int):
    """Recuperation automatique — uniquement sur les sources qui l'autorisent.

    Cette route n'est appelee que par un geste de sa part. Rien dans la
    collecte du planificateur ne doit y toucher.
    """
    refus = _refus_sans_configuration_hors_conteneur()
    if refus is not None:
        return refus
    offre = db.lire_offre(offre_id)
    if not offre:
        raise HTTPException(404, "offre inconnue")
    url = offre.get("url_canonique") or offre.get("url") or ""

    p = enrichissement.politique(url)
    if not p.autorise:
        raise HTTPException(403, f"{p.raison}. {p.conseil}".strip())

    texte, message = enrichissement.recuperer(url)
    if not texte:
        return {"ok": False, "message": message, "politique": p.as_dict()}
    return enrichissement.appliquer_texte(offre_id, texte, f"récupéré sur {p.domaine}").as_dict()


class TexteAnnonce(BaseModel):
    texte: str


@app.post("/api/offres/{offre_id}/texte", dependencies=[Depends(auth.exiger_session)])
def api_coller_texte(offre_id: int, corps: TexteAnnonce):
    """Le texte colle a la main : couverture totale, zero requete automatisee."""
    refus = _refus_sans_configuration_hors_conteneur()
    if refus is not None:
        return refus
    if not db.lire_offre(offre_id):
        raise HTTPException(404, "offre inconnue")
    rapport = enrichissement.appliquer_texte(offre_id, corps.texte, "collé à la main")
    if not rapport.ok:
        raise HTTPException(400, rapport.message)
    return rapport.as_dict()


@app.post("/api/offres/{offre_id}/texte/annuler", dependencies=[Depends(auth.exiger_session)])
def api_annuler_texte(offre_id: int):
    """Revient a l'extrait d'origine apres un collage rate.

    L'extrait vient de la source, le collage vient de lui : on garde les deux,
    et il ne doit jamais perdre l'original.
    """
    refus = _refus_sans_configuration_hors_conteneur()
    if refus is not None:
        return refus
    if not db.lire_offre(offre_id):
        raise HTTPException(404, "offre inconnue")
    if not db.annuler_texte_complet(offre_id):
        raise HTTPException(400, "aucun texte complet à annuler pour cette offre")
    # On rescore sur l'extrait retrouve.
    db.rescorer_offre(offre_id)
    return {"ok": True, "message": "Extrait d'origine rétabli, offre rescorée."}


# --------------------------------------------------------------------------
# API - les exigences relevees dans le texte colle
#
# Le modele PROPOSE. Edouard valide. Le scoring deterministe recalcule.
# Aucune route ici ne donne de points : elles deposent, valident ou oublient.
# --------------------------------------------------------------------------


class ValidationExigences(BaseModel):
    attributs: list[str] = []


@app.get("/api/exigences", dependencies=[Depends(auth.exiger_session)])
def api_exigences_etat():
    """Le releve est-il utilisable, et qu'est-ce qui partirait ?"""
    from . import exigences

    d = exigences.disponible()
    return {"possible": d.possible, "raison": d.raison, "remede": d.remede,
            "ce_qui_part": exigences.ce_qui_part(),
            "attributs": {k: {"libelle": v["libelle"], "valeurs": list(v["valeurs"]),
                              "agit_sur_le_score": v["agit_sur_le_score"]}
                          for k, v in exigences.ATTRIBUTS.items()}}


@app.get("/api/offres/{offre_id}/exigences", dependencies=[Depends(auth.exiger_session)])
def api_exigences_de(offre_id: int):
    if not db.lire_offre(offre_id):
        raise HTTPException(404, "offre inconnue")
    from . import exigences

    # Le libellé et l'effet sur le score viennent du code : la base ne garde que les clés.
    toutes = [
        {**e, **exigences.Exigence(e["attribut"], e["valeur"], e["citation"]).as_dict()}
        for e in db.exigences_de(offre_id, validees_seulement=False)
    ]
    return {
        "validees": [e for e in toutes if e["validee_le"]],
        "propositions": [e for e in toutes if not e["validee_le"]],
    }


@app.post("/api/offres/{offre_id}/exigences/relever",
          dependencies=[Depends(auth.exiger_session)])
def api_relever_exigences(offre_id: int):
    """Releve les exigences du texte DEJA enregistre. Ne change aucun score.

    Le texte part chez le tiers ; c'est dit dans la console avant le clic.
    """
    from . import exigences

    offre = db.lire_offre(offre_id)
    if not offre:
        raise HTTPException(404, "offre inconnue")

    releve = exigences.proposer(offre.get("description") or "")
    if releve.ok and releve.propositions:
        db.enregistrer_propositions(
            offre_id, [e.as_dict() for e in releve.propositions], par="modele")
        db.journaliser(offre_id, "exigences_proposees",
                       ", ".join(e.attribut for e in releve.propositions))
    return releve.as_dict()


@app.post("/api/offres/{offre_id}/exigences/valider",
          dependencies=[Depends(auth.exiger_session)])
def api_valider_exigences(offre_id: int, corps: ValidationExigences):
    """SA decision. C'est le seul geste qui ouvre une exigence au scoring."""
    from . import exigences

    refus = _refus_sans_configuration_hors_conteneur()
    if refus is not None:
        return refus
    if not db.lire_offre(offre_id):
        raise HTTPException(404, "offre inconnue")
    inconnus = [a for a in corps.attributs if a not in exigences.ATTRIBUTS]
    if inconnus:
        raise HTTPException(400, f"attribut inconnu : {', '.join(inconnus)}")

    n = db.valider_exigences(offre_id, corps.attributs)
    db.journaliser(offre_id, "exigences_validees", ", ".join(
        exigences.Exigence(a, "", "").libelle for a in corps.attributs))
    offre = db.lire_offre(offre_id)
    return {"ok": True, "validees": n, "score": offre["score"],
            "explication": offre.get("explication") or []}


@app.post("/api/offres/{offre_id}/exigences/oublier",
          dependencies=[Depends(auth.exiger_session)])
def api_oublier_exigences(offre_id: int):
    refus = _refus_sans_configuration_hors_conteneur()
    if refus is not None:
        return refus
    if not db.lire_offre(offre_id):
        raise HTTPException(404, "offre inconnue")
    db.oublier_exigences(offre_id)
    db.journaliser(offre_id, "exigences_oubliees", "")
    return {"ok": True, "score": db.lire_offre(offre_id)["score"]}


# --------------------------------------------------------------------------
# API - les offres qu'aucun motif n'a su classer
#
# Une proposition n'est qu'une proposition : c'est la validation qui ecrit, et
# la famille validee survit ensuite aux rescorages.
# --------------------------------------------------------------------------


class ValidationFamille(BaseModel):
    offre_id: int
    famille: str


class ValidationFamilles(BaseModel):
    decisions: list[ValidationFamille] = []


@app.get("/api/classement", dependencies=[Depends(auth.exiger_session)])
def api_classement(toutes: bool = False):
    """Les offres sans famille, et la famille proposee quand il y en a une."""
    from . import classement

    sans = db.offres_sans_famille(actives_seulement=not toutes)
    propositions = classement.proposer_pour(sans)
    classees = {p.offre_id for p in propositions}
    return {
        "sans_famille": len(sans),
        "propositions": [p.as_dict() for p in propositions],
        "sans_proposition": [
            {"offre_id": o["id"], "titre": o["titre"],
             "employeur": o.get("employeur") or "", "score": o["score"]}
            for o in sans if o["id"] not in classees
        ],
    }


@app.post("/api/classement/valider", dependencies=[Depends(auth.exiger_session)])
def api_valider_classement(corps: ValidationFamilles):
    """Valide un lot. Chaque famille doit exister dans criteres.yaml."""
    refus = _refus_sans_configuration_hors_conteneur()
    if refus is not None:
        return refus
    familles = charger_criteres().familles
    inconnues = sorted({d.famille for d in corps.decisions if d.famille not in familles})
    if inconnues:
        raise HTTPException(400, f"famille inconnue : {', '.join(inconnues)}")
    for d in corps.decisions:
        if db.lire_offre(d.offre_id):
            db.valider_famille(d.offre_id, d.famille)
    return {"ok": True, "validees": len(corps.decisions)}


# --------------------------------------------------------------------------
# API - le mot de relance
# --------------------------------------------------------------------------


@app.get("/api/offres/{offre_id}/relance", dependencies=[Depends(auth.exiger_session)])
def api_relance(offre_id: int):
    """Le texte de relance, assemble depuis un gabarit et des faits enregistres."""
    from . import relance as relance_mod

    refus = _refus_sans_configuration_hors_conteneur()
    if refus is not None:
        return refus
    offre = db.lire_offre(offre_id)
    if not offre:
        raise HTTPException(404, "offre inconnue")
    return relance_mod.preparer(offre).as_dict()


@app.post("/api/offres/{offre_id}/relance/envoyee",
          dependencies=[Depends(auth.exiger_session)])
def api_relance_envoyee(offre_id: int):
    """Marquage manuel : la console n'envoie rien, elle enregistre qu'il l'a fait.

    Après une réponse d'attente, le statut reste : le Bilan le compte comme une réponse. Seule
    sa date de reprise repart.
    """
    offre = db.lire_offre(offre_id)
    if not offre:
        raise HTTPException(404, "offre inconnue")
    suite = "reponse_recue" if offre["statut"] == "reponse_recue" else "relance_envoyee"
    db.changer_statut(offre_id, suite)
    db.journaliser(offre_id, "relance_envoyee", "")
    return {"ok": True}


# --------------------------------------------------------------------------
# API - ses documents
#
# Ils portent son etat civil, ses pretentions et sa strategie de negociation :
# chaque route exige une session, et aucun chemin n'est servi sans verification
# de containment.
# --------------------------------------------------------------------------


@app.get("/api/documents/kit", dependencies=[Depends(auth.exiger_session)])
def api_kit():
    return documents.lister_kit()


@app.get("/api/documents/kit/{nom}", dependencies=[Depends(auth.exiger_session)])
def api_kit_fichier(nom: str, apercu: bool = False):
    try:
        chemin = documents.chemin_kit_sur(nom)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    # Telechargement par defaut : un PDF de CV se lit mal dans un onglet de
    # telephone. L'apercu reste possible a la demande.
    disposition = "inline" if apercu else "attachment"
    return FileResponse(
        chemin,
        filename=chemin.name,
        headers={"Content-Disposition": f'{disposition}; filename="{chemin.name}"'},
    )


@app.get("/api/documents/dossiers", dependencies=[Depends(auth.exiger_session)])
def api_dossiers():
    return {"dossiers": documents.lister_dossiers()}


@app.get("/api/documents/dossiers/{dossier}/{nom}", dependencies=[Depends(auth.exiger_session)])
def api_dossier_fichier(dossier: str, nom: str, apercu: bool = False):
    try:
        chemin = documents.chemin_dossier_sur(dossier, nom)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    disposition = "inline" if apercu else "attachment"
    return FileResponse(
        chemin,
        filename=chemin.name,
        headers={"Content-Disposition": f'{disposition}; filename="{chemin.name}"'},
    )


# --------------------------------------------------------------------------
# API - reglages
# --------------------------------------------------------------------------


@app.get("/api/reglages", dependencies=[Depends(auth.exiger_session)])
def api_reglages():
    return {
        "seuil": reglages.lire_seuil(),
        "frequence": reglages.lire_frequence(),
        "sources": reglages.etat_sources(),
        "redaction": _reglage_redaction(),
        "emplacement_kit": str(CHEMIN_KIT),
        "emplacement_base": str(db.CHEMIN_DB),
    }


class NouveauSeuil(BaseModel):
    valeur: float


@app.post("/api/reglages/seuil", dependencies=[Depends(auth.exiger_session)])
def api_changer_seuil(corps: NouveauSeuil):
    try:
        reglages.ecrire_seuil(corps.valeur)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "seuil": reglages.lire_seuil()}


def _reglage_redaction() -> dict[str, Any]:
    acces = redaction.disponible()
    return {"accord": reglages.lire_accord_redaction(), "ce_qui_part": redaction.CE_QUI_PART,
            "possible": acces.possible}


class AccordRedaction(BaseModel):
    accord: bool


@app.post("/api/reglages/redaction", dependencies=[Depends(auth.exiger_session)])
def api_accord_redaction(corps: AccordRedaction):
    """Donne ou retire l'accord : « Je postule » lance alors, ou non, la rédaction (ADR-0007)."""
    reglages.ecrire_accord_redaction(corps.accord)
    return {"ok": True, "redaction": _reglage_redaction()}


class NouvelleFrequence(BaseModel):
    cle: str


@app.post("/api/reglages/frequence", dependencies=[Depends(auth.exiger_session)])
def api_changer_frequence(corps: NouvelleFrequence):
    try:
        return {"ok": True, "frequence": reglages.ecrire_frequence(corps.cle)}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


# --------------------------------------------------------------------------
# API - les chiffres confirmés
# --------------------------------------------------------------------------


class ChiffreSaisi(BaseModel):
    fait: str
    valeur: str
    evolue: bool
    id: str = ""


@app.get("/api/chiffres", dependencies=[Depends(auth.exiger_session)])
def api_chiffres():
    """Les chiffres qu'une lettre peut donner, et ceux qui attendent une confirmation."""
    return {"chiffres": [{**asdict(c), "etat": chiffres.etat(c)} for c in chiffres.lister()]}


@app.post("/api/chiffres", dependencies=[Depends(auth.exiger_session)])
def api_enregistrer_chiffre(corps: ChiffreSaisi):
    return _changer_les_chiffres(lambda: chiffres.enregistrer(
        corps.fait, corps.valeur, corps.evolue, corps.id))


@app.post("/api/chiffres/{identifiant}/confirmer", dependencies=[Depends(auth.exiger_session)])
def api_confirmer_chiffre(identifiant: str):
    return _changer_les_chiffres(lambda: chiffres.confirmer(identifiant))


@app.delete("/api/chiffres/{identifiant}", dependencies=[Depends(auth.exiger_session)])
def api_retirer_chiffre(identifiant: str):
    return _changer_les_chiffres(lambda: chiffres.retirer(identifiant))


def _changer_les_chiffres(geste: Callable[[], None]) -> dict[str, Any]:
    try:
        geste()
    except chiffres.ChiffreInconnu:
        raise HTTPException(404, "chiffre inconnu") from None
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return api_chiffres()


@app.post("/api/reglages/collecter", dependencies=[Depends(auth.exiger_session)])
def api_collecter_maintenant():
    """Declenche une collecte sans attendre son heure.

    Le planificateur la lance, en prod et sur un staging a configuration montee : un staging
    sur l'exemple, la CI et le mode local ne collectent pas, et le disent. `veille collecter` reste en ligne de commande.
    """
    # L'environnement d'abord : la ou rien ne se collecte, c'est « la collecte est coupee » qu'il faut dire.
    if not config.collecte_active():
        return _erreur(409, "collecte_coupee")
    # En defense : la prod refuse deja de demarrer sans configuration (config.py).
    refus = _refus_sans_configuration()
    if refus is not None:
        return refus
    if not PLANIFICATEUR.collecter_maintenant():
        return _erreur(409, "collecte_en_cours")
    return {"ok": True, "message": "Collecte lancée. Rafraîchis dans une minute."}


# --------------------------------------------------------------------------
# API - pilotage
# --------------------------------------------------------------------------


@app.get("/api/entonnoir", dependencies=[Depends(auth.exiger_session)])
def api_entonnoir():
    """L'entonnoir, à lire : les familles par leur nom, et les rejets du score à part des
    motifs qu'Edouard a donnés."""
    e = db.entonnoir()
    familles = charger_criteres().familles
    for ligne in e["par_famille"]:
        cle = ligne["famille"]
        ligne["famille"] = ("Sans famille" if cle == "inconnue"
                            else (familles.get(cle) or {}).get("libelle", cle))
    motifs = e["motifs_ecartement"]
    e["motifs_ecartement"] = [
        m for m in motifs if not m["motif"].startswith(db.PREFIXE_AUTOMATIQUE)]
    e["rejets_automatiques"] = [
        {**m, "motif": m["motif"].removeprefix(db.PREFIXE_AUTOMATIQUE)}
        for m in motifs if m["motif"].startswith(db.PREFIXE_AUTOMATIQUE)]
    return e


@app.get("/api/a-faire", dependencies=[Depends(auth.exiger_session)])
def api_a_faire(depuis: int | None = None):
    """La file. `depuis` est le `derniere` rendu à la visite d'avant (app.js, `visiteDeLaFile`)."""
    # Lue avant la file : une offre qui arrive entre les deux sera nouvelle à la visite suivante.
    derniere = db.derniere_offre()
    seuil = reglages.lire_seuil()
    offres, sous_le_seuil = db.offres_pour_a_faire(seuil)
    preparation.dire_les_incomplets(offres)
    composition = etats.composer_a_faire(offres, seuil, date.today(), depuis=depuis)
    return {**composition, "anciennes": len(composition["anciennes"]),
            "sous_le_seuil": sous_le_seuil, "seuil": seuil, "derniere": derniere}


@app.get("/api/anciennes", dependencies=[Depends(auth.exiger_session)])
def api_anciennes(limite: int = 200):
    """Les offres « À voir » que la file ne montre plus, au-dessus du seuil : même règle qu'elle."""
    seuil = reglages.lire_seuil()
    offres, _ = db.offres_pour_a_faire(seuil)
    anciennes = etats.composer_a_faire(offres, seuil, date.today())["anciennes"]
    return {"offres": anciennes[:max(0, limite)], "total": len(anciennes)}


@app.post("/api/offres/{offre_id}/remettre-dans-la-file",
          dependencies=[Depends(auth.exiger_session)])
def api_remettre_dans_la_file(offre_id: int):
    if not db.lire_offre(offre_id):
        raise HTTPException(404, "offre inconnue")
    db.remettre_dans_la_file(offre_id)
    return {"ok": True}


@app.get("/api/candidatures", dependencies=[Depends(auth.exiger_session)])
def api_candidatures():
    offres = db.offres_candidatures()
    preparation.dire_les_incomplets(offres)
    return etats.grouper_candidatures(offres)


@app.get("/api/motifs", dependencies=[Depends(auth.exiger_session)])
def api_motifs(limite: int = 6):
    limite = max(1, min(20, limite))
    motifs = [
        m["motif"]
        for m in db.motifs_ecartement()
        if not m["motif"].startswith(db.PREFIXE_AUTOMATIQUE)
    ]
    return {"motifs": motifs[:limite]}


@app.post("/api/rescorer", dependencies=[Depends(auth.exiger_session)])
def api_rescorer():
    refus = _refus_sans_configuration()
    if refus is not None:
        return refus
    recharger()
    recalculees, ecartees, remises, differees = db.rescorer_tout()
    return {
        "ok": True,
        "offres_recalculees": recalculees,
        "nouvellement_ecartees": ecartees,
        "remises_dans_le_flux": remises,
        "nouvellement_differees": differees,
    }


# --------------------------------------------------------------------------
# API - notifications push
# --------------------------------------------------------------------------


class Abonnement(BaseModel):
    endpoint: str
    keys: dict[str, str]


@app.post("/api/push/abonnement", dependencies=[Depends(auth.exiger_session)])
def api_abonnement(corps: Abonnement):
    db.enregistrer_abonnement(corps.endpoint, corps.keys.get("p256dh", ""), corps.keys.get("auth", ""))
    return {"ok": True}


@app.delete("/api/push/abonnement", dependencies=[Depends(auth.exiger_session)])
def api_desabonnement(endpoint: str):
    db.supprimer_abonnement(endpoint)
    return {"ok": True}


@app.post("/api/push/test", dependencies=[Depends(auth.exiger_session)])
def api_push_test():
    ok, ko = notifications.envoyer_push(
        "Veille emploi", "Notification d'essai : le push fonctionne.", url="/?filtre=nouveau"
    )
    return {"envoyes": ok, "echecs": ko}


# --------------------------------------------------------------------------
# PWA
# --------------------------------------------------------------------------


@app.get("/manifest.webmanifest")
def manifeste():
    return JSONResponse(
        {
            "name": "Veille emploi",
            "short_name": "Veille",
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            "background_color": "#11151c",
            "theme_color": "#11151c",
            "icons": [
                {"src": "/static/icone-192.png", "sizes": "192x192", "type": "image/png"},
                {"src": "/static/icone-512.png", "sizes": "512x512", "type": "image/png"},
            ],
        }
    )


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    # Le navigateur la demande de lui-meme, a la racine, connexion comprise.
    return FileResponse(ICI / "static" / "icone-192.png", media_type="image/png")


@app.get("/sw.js")
def service_worker():
    # Servi a la racine pour que sa portee couvre toute la console.
    return FileResponse(ICI / "static" / "sw.js", media_type="application/javascript")


@app.get("/sante")
def sante():
    # Contrat du modele : lu a chaque requete, jamais a l'import.
    corps = {
        "statut": "ok",
        "environnement": config.environnement() or "local",
        "version": config.version(),
        "revision": os.environ.get("REVISION", "").strip() or "inconnue",
        # `exemple` : rien de designe, la console sert l'exemple ; `montee` : une instance.
        "configuration": "montee" if config.config_designee() else "exemple",
    }
    if not db.base_ouverte():
        corps["statut"] = "ko"
        return JSONResponse(corps, status_code=503)
    return corps
