/**
 * legal.js — Informations légales de Vegalim, en un seul endroit.
 *
 * Utilisées par les pages Mentions légales, Confidentialité et Conditions
 * (pages/LegalPages.jsx). Même éditeur et même contact que Sciencaroma.
 * À mettre à jour ici, et ici seulement, si l'hébergement change (montage du
 * 2026-11-27 : site sur Cloudflare, API et base chez alwaysdata).
 */

export const SITE = 'VEGALIM';
export const SITE_URL = 'https://recettes.sciencaroma.com';
export const DATE_MAJ = '5 décembre 2026';

export const EDITEUR = {
  nom: 'Thomas Rognon',
  // Quand l'entreprise existe : changer le statut (ex. « Entrepreneur individuel »)
  // et renseigner le SIRET, affiché dans les mentions légales dès qu'il est rempli.
  // Avec un abonnement payant, ajouter aussi le n° de TVA intracommunautaire s'il y en a un.
  statut: 'Personne physique (entreprise en cours de création)',
  adresse: 'Puycornet, 82220 – France',
  siret: '',
  tva: '',
};
export const CONTACT = 'sciencaroma@protonmail.com';

export const HEBERGEURS = [
  {
    role: 'Site (pages, application)',
    nom: 'Cloudflare, Inc.',
    adresse: '101 Townsend Street, San Francisco, CA 94107, États-Unis',
    url: 'https://www.cloudflare.com',
  },
  {
    role: 'Serveur et base de données',
    nom: 'ALWAYSDATA, SARL (RCS Paris 492 893 490)',
    adresse: '91 rue du Faubourg Saint-Honoré, 75008 Paris, France',
    url: 'https://www.alwaysdata.com',
  },
];

// Prestataires qui traitent des données personnelles pour Vegalim
export const SOUS_TRAITANTS = [
  { nom: 'alwaysdata', role: "Hébergement de l'API et de la base de données (comptes, profils, contributions)", lieu: 'France' },
  { nom: 'Cloudflare', role: "Hébergement du site et protection anti-robots de l'inscription (Turnstile)", lieu: 'États-Unis' },
  { nom: 'Resend', role: 'Envoi des e-mails (confirmation, réinitialisation, suivi des contributions)', lieu: 'États-Unis' },
  // La sauvegarde nocturne est chiffrée sur le serveur (POST /admin/sauvegarde-chiffree) :
  // GitHub Actions (.github/workflows/sauvegarde.yml) ne reçoit et ne garde que le chiffré, 90 jours.
  { nom: 'GitHub (Microsoft)', role: 'Sauvegarde nocturne de la base : copie chiffrée, gardée 90 jours', lieu: 'États-Unis' },
];

export const AGE_MINIMUM = 15;
// Durée de conservation des journaux d'accès de l'API, réglée chez alwaysdata
// (Avancé > Journaux, docs/MISE_EN_LIGNE.md étape 1). Les deux doivent concorder.
export const JOURNAUX_JOURS = 14;
export const INACTIVITE_ANS = 3;

// Affiché sous les badges et filtres « Sans gluten / soja / noix… » : ils sont
// déduits de la liste d'ingrédients, pas d'une analyse des produits achetés.
export const ALLERGEN_NOTE = "Allergènes déduits des ingrédients de la recette, sans tenir compte des "
  + "traces ni des produits du commerce : en cas d'allergie ou d'intolérance, vérifiez toujours les étiquettes.";
