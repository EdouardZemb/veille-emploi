"""Le parcours complet : enregistrer, quitter, se reconnecter, ajouter un appareil."""

from __future__ import annotations

import pytest

from .conftest import appareil


@pytest.fixture(autouse=True)
def _debit_neuf():
    """Tous les parcours viennent de la même adresse : la limite de débit repart à chaque test."""
    from veille import app

    app.LIMITE_AUTH.vider()


def test_parcours_complet(serveur, navigateur):
    from veille import auth, db

    url = serveur
    page = appareil(navigateur)
    # La CSP ne bloque rien : le navigateur ecrit chaque violation dans la console.
    messages: list[str] = []
    page.on("console", lambda m: messages.append(m.text))
    page.on("pageerror", lambda e: messages.append(str(e)))

    # 1. Le lien du serveur enregistre la premiere passkey.
    page.goto(f"{url}/lien#{auth.creer_lien('serveur')}")
    page.click("#btn-enregistrer")
    page.wait_for_url(f"{url}/")

    # 2. On quitte, depuis Plus › Réglages, puis la passkey rouvre la console.
    page.click('button.onglet[data-vue="plus"]')
    page.click('button.lien-plus[data-vue="reglages"]')
    page.click("form[action='/deconnexion'] button")
    page.wait_for_url(f"{url}/connexion")
    page.click("#btn-passkey")
    page.wait_for_url(f"{url}/")

    # Une notification touchée sans session : la connexion garde l'offre qu'elle annonce.
    page.context.clear_cookies()
    page.goto(f"{url}/?offre=999999999")
    page.wait_for_url(f"{url}/connexion?offre=999999999")
    page.click("#btn-passkey")
    page.wait_for_selector(".message.erreur")
    assert page.locator(".message.erreur").inner_text() == "offre inconnue"

    # 3. Les Reglages montrent la passkey, puis on cree un lien pour un second appareil.
    page.click('button.onglet[data-vue="plus"]')
    page.click('button.lien-plus[data-vue="reglages"]')
    page.wait_for_selector("#liste-passkeys .ligne-passkey")
    assert page.locator("#liste-passkeys .ligne-passkey").count() == 1
    # Pas de feuille de partage : on veut le champ en lecture seule.
    page.evaluate(
        "() => { delete navigator.share; "
        "Object.defineProperty(navigator, 'share', {value: undefined, configurable: true}); }"
    )
    # Le bouton demande une nouvelle touche : l'authentificateur virtuel la donne.
    page.click("#btn-ajouter-appareil")
    page.wait_for_selector("#adresse-lien")
    adresse = page.input_value("#adresse-lien")
    assert "/lien#" in adresse

    # 4. Le second appareil, avec son propre authentificateur, s'enregistre.
    second = appareil(navigateur)
    second.goto(adresse)
    second.click("#btn-enregistrer")
    second.wait_for_url(f"{url}/")

    assert db.compter_passkeys() == 2
    # Le parcours a charge /lien, /, puis /connexion apres la deconnexion.
    violations = [m for m in messages if "Content Security Policy" in m]
    assert violations == []


def test_une_passkey_deja_sur_l_appareil_renvoie_a_la_connexion(serveur, navigateur):
    """Un second lien ouvert sur un appareil qui a deja sa passkey : `create()`
    leve `InvalidStateError` (excludeCredentials), la page renvoie a /connexion."""
    from veille import auth

    url = serveur
    page = appareil(navigateur)
    page.goto(f"{url}/lien#{auth.creer_lien('serveur')}")
    page.click("#btn-enregistrer")
    page.wait_for_url(f"{url}/")

    page.goto(f"{url}/lien#{auth.creer_lien('serveur')}")
    page.click("#btn-enregistrer")
    message = page.locator("#message")
    message.wait_for(state="visible")
    assert ("Cet appareil a déjà une passkey. "
            "Connecte-toi depuis la page de connexion.") in message.inner_text()
    assert message.locator("a[href='/connexion']").count() == 1


def _refus(page, geste: str, nom: str) -> str:
    """Le message de la page quand l'appareil refuse `geste` (`create`, `get`) par cette erreur."""
    page.evaluate(
        """([geste, nom]) => {
          navigator.credentials[geste] = async () => { throw new DOMException('refus', nom); };
        }""", [geste, nom])
    page.click("#btn-enregistrer" if geste == "create" else "#btn-passkey")
    message = page.locator("#message")
    message.wait_for(state="visible")
    return message.inner_text()


@pytest.mark.parametrize("nom", ["NotAllowedError", "NotReadableError", "ConstraintError"])
def test_un_refus_d_android_dit_quoi_verifier_et_le_lien_sert_encore(serveur, navigateur, nom):
    from veille import auth

    page = appareil(navigateur)
    lien = f"{serveur}/lien#{auth.creer_lien('serveur')}"
    page.goto(lien)
    dit = _refus(page, "create", nom)
    assert "La passkey n'a pas été créée" in dit
    assert "un verrouillage d'écran et un compte Google" in dit
    # Le message le promet : le même lien enregistre la passkey ensuite.
    page.reload()
    page.click("#btn-enregistrer")
    page.wait_for_url(f"{serveur}/")


@pytest.mark.parametrize(("nom", "dit"), [
    ("NotAllowedError", "cet appareil n'a pas de passkey de la console"),
    ("SecurityError", "Ouvre la console à son adresse habituelle."),
])
def test_une_connexion_refusee_par_l_appareil_dit_pourquoi(serveur, navigateur, nom, dit):
    page = appareil(navigateur)
    page.goto(f"{serveur}/connexion")
    assert dit in _refus(page, "get", nom)


@pytest.mark.parametrize(("chemin", "bouton"), [
    ("/lien#jeton-invente", "#btn-enregistrer"), ("/connexion", "#btn-passkey")])
def test_un_navigateur_trop_ancien_le_dit_sans_rien_demander_au_serveur(serveur, navigateur,
                                                                       chemin, bouton):
    """Chrome a ces conversions depuis la version 129 : avant, la page échouait sans rien dire."""
    page = appareil(navigateur)
    demandes: list[str] = []
    page.on("request", lambda r: demandes.append(r.url) if "/api/auth/" in r.url else None)
    page.add_init_script(
        "delete PublicKeyCredential.parseCreationOptionsFromJSON;"
        "delete PublicKeyCredential.parseRequestOptionsFromJSON;")
    page.goto(f"{serveur}{chemin}")
    page.click(bouton)
    message = page.locator("#message")
    message.wait_for(state="visible")
    assert "dans Chrome, à jour (version 129 ou plus récente)" in message.inner_text()
    assert demandes == []
