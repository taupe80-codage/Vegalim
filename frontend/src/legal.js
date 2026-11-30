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
export const DATE_MAJ = '27 novembre 2026';

export const EDITEUR = {
  nom: 'Thomas Rognon',
  statut: 'Personne physique (entreprise en cours de création)',
  adresse: 'Puycornet, 82220 – France',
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
];

export const AGE_MINIMUM = 15;
export const INACTIVITE_ANS = 3;
