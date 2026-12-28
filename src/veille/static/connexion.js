/* Connexion par passkey, et enregistrement d'une passkey depuis un lien.
 *
 * Sert deux pages : /connexion (#btn-passkey) et /lien (#btn-enregistrer).
 * Aucune bibliothèque : l'API WebAuthn du navigateur et ses conversions JSON
 * (parseCreationOptionsFromJSON, parseRequestOptionsFromJSON, toJSON).
 *
 * Le jeton d'un lien est dans le fragment de l'adresse (#…) : le navigateur ne
 * l'envoie jamais au serveur dans l'adresse, seulement dans le corps de la
 * requête des options.
 */

(function () {
  'use strict';

  const MESSAGES = {
    lien_invalide: "Ce lien n'est plus valable. Demande-en un autre.",
    injoignable: "La console n'a pas pu être jointe. Vérifie ta connexion, puis réessaie.",
    echec: 'La connexion a échoué. Réessaie.',
    trop_de_demandes: "Trop d'essais. Attends une minute.",
    origine_inconnue: "La connexion est indisponible : VEILLE_URL n'est pas définie sur le serveur.",
    navigateur: "Ce navigateur ne sait pas se servir d'une passkey ici. Ouvre cette page dans Chrome, à jour (version 129 ou plus récente).",
    non_creee: "La passkey n'a pas été créée : la demande a été annulée, a expiré, ou l'appareil n'est pas prêt. Sur Android, il faut un verrouillage d'écran et un compte Google, ou un autre gestionnaire de mots de passe. Vérifie-les, puis réessaie : le lien sert encore.",
    non_donnee: "Aucune passkey n'a été donnée : la demande a été annulée, a expiré, ou cet appareil n'a pas de passkey de la console. Réessaie. Sur un nouvel appareil, ouvre d'abord un lien, depuis « Ajouter un appareil » sur un appareil connecté.",
    origine: "Cette page n'est pas à l'adresse de la console. Ouvre la console à son adresse habituelle.",
    connexion_impossible: "La console n'a pas reconnu cette passkey. Réessaie, ou choisis-en une autre.",
    deja_enregistree: 'Cet appareil a déjà une passkey. Connecte-toi depuis la page de connexion.',
  };

  // Le seul refus qui a une suite ailleurs : la passkey est déjà là, elle sert sur /connexion.
  const VERS_LA_CONNEXION = { adresse: '/connexion', texte: 'Aller à la connexion' };

  const message = document.getElementById('message');

  function dire(texte, lien) {
    if (!message) return;
    message.textContent = texte;
    if (lien) {
      const a = document.createElement('a');
      a.href = lien.adresse;
      a.textContent = lien.texte;
      message.append(' ', a);
    }
    message.hidden = !texte;
  }

  // Une requête refusée devient une erreur qui porte le code de l'API et le statut HTTP.
  async function envoyer(url, corps) {
    let rep;
    try {
      rep = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(corps || {}),
        credentials: 'same-origin',
      });
    } catch (_) {
      throw erreurDe('injoignable');
    }
    let donnees = null;
    try { donnees = await rep.json(); } catch (_) { donnees = null; }
    if (!rep.ok) {
      const erreur = new Error('requête refusée (' + rep.status + ')');
      erreur.code = (donnees && donnees.erreur) || '';
      erreur.statut = rep.status;
      throw erreur;
    }
    return donnees;
  }

  function erreurDe(code) {
    const erreur = new Error(code);
    erreur.code = code;
    return erreur;
  }

  // Avant toute demande au serveur : sans ces conversions (Chrome les a depuis la version 129),
  // la page échouerait avant même que le téléphone demande quoi que ce soit.
  function exigerLesPasskeys(conversion) {
    if (!window.PublicKeyCredential || !navigator.credentials
        || typeof PublicKeyCredential[conversion] !== 'function') throw erreurDe('navigateur');
  }

  // Ce que l'appareil a refusé. Le navigateur confond exprès une demande annulée, expirée et
  // impossible (`NotAllowedError`) : le message dit les trois, et ce qui se vérifie.
  // Une DOMException a un `code` numérique en lecture seule : une erreur neuve.
  function refusDeLAppareil(erreur, code) {
    const nom = (erreur && erreur.name) || '';
    // excludeCredentials : cet appareil porte déjà une passkey de la console.
    if (nom === 'InvalidStateError') return erreurDe('deja_enregistree');
    if (nom === 'SecurityError') return erreurDe('origine');
    return erreurDe(code);
  }

  function messagePour(erreur) {
    const code = (erreur && erreur.code) || '';
    const statut = (erreur && erreur.statut) || 0;
    if (code === 'trop_de_demandes' || statut === 429) return MESSAGES.trop_de_demandes;
    if (code === 'origine_inconnue' || statut === 503) return MESSAGES.origine_inconnue;
    return MESSAGES[code] || MESSAGES.echec;
  }

  async function enregistrer() {
    const jeton = location.hash.slice(1);
    if (!jeton) throw erreurDe('lien_invalide');
    exigerLesPasskeys('parseCreationOptionsFromJSON');
    const debut = await envoyer('/api/auth/lien/options', { jeton: jeton });
    const options = PublicKeyCredential.parseCreationOptionsFromJSON(debut.options);
    let credential;
    try {
      credential = await navigator.credentials.create({ publicKey: options });
    } catch (erreur) {
      throw refusDeLAppareil(erreur, 'non_creee');
    }
    await envoyer('/api/auth/lien', { cle: debut.cle, reponse: credential.toJSON() });
  }

  async function seConnecter() {
    exigerLesPasskeys('parseRequestOptionsFromJSON');
    const debut = await envoyer('/api/auth/connexion/options');
    const options = PublicKeyCredential.parseRequestOptionsFromJSON(debut.options);
    let credential;
    try {
      credential = await navigator.credentials.get({ publicKey: options });
    } catch (erreur) {
      throw refusDeLAppareil(erreur, 'non_donnee');
    }
    await envoyer('/api/auth/connexion', { cle: debut.cle, reponse: credential.toJSON() });
  }

  function brancher(id, action) {
    const bouton = document.getElementById(id);
    if (!bouton) return;
    bouton.addEventListener('click', async () => {
      bouton.disabled = true;
      dire('');
      try {
        await action();
        // L'offre d'une notification touchée sans session (`data-suite`, écrit par le serveur).
        location.href = document.body.dataset.suite || '/';
      } catch (erreur) {
        const deja = Boolean(erreur) && erreur.code === 'deja_enregistree';
        dire(messagePour(erreur), deja ? VERS_LA_CONNEXION : null);
        bouton.disabled = false;
      }
    });
  }

  brancher('btn-passkey', seConnecter);
  brancher('btn-enregistrer', enregistrer);
})();
