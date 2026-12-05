import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { ConditionsPage, ConfidentialitePage, MentionsLegalesPage } from '../pages/LegalPages';
import { CONTACT, EDITEUR } from '../legal';

const texte = (el) => renderToStaticMarkup(el)
  .replace(/<[^>]+>/g, ' ')
  .replace(/&#x27;/g, "'").replace(/&quot;/g, '"').replace(/&amp;/g, '&')
  .replace(/\s+/g, ' ');

describe('pages légales', () => {
  it('mentions légales : éditeur, contact, hébergeurs, avertissement santé, sources', () => {
    const t = texte(<MentionsLegalesPage />);
    for (const attendu of [EDITEUR.nom, CONTACT, 'Cloudflare', 'ALWAYSDATA', 'Directeur de la publication',
      'ne constituent pas un avis médical', 'Ciqual', 'VEGALIM']) {
      expect(t).toContain(attendu);
    }
  });

  it('confidentialité : santé sous consentement et chiffrée, sous-traitants, durées, droits, âge', () => {
    const t = texte(<ConfidentialitePage />);
    for (const attendu of ['allergies', 'consentement explicite', 'chiffrées', 'Resend', 'Turnstile',
      'Sans connexion pendant 3 ans', '48 heures', '30 minutes', 'Les photos déjà publiées restent en ligne',
      'CNIL', '15 ans et plus', 'Rien de cela n\'est envoyé à nos serveurs', 'supprimer votre compte']) {
      expect(t).toContain(attendu);
    }
    expect(t).not.toMatch(/\bALIM\b/);              // nom officiel : VEGALIM
  });

  it("conditions : licence des contributions, âge, modération, santé", () => {
    const t = texte(<ConditionsPage />);
    for (const attendu of ['15 ans et plus', 'Vous accordez gratuitement', 'photos publiées restent en ligne',
      'Modération', 'ne remplace ni un médecin', 'droit français']) {
      expect(t).toContain(attendu);
    }
  });

  it('conditions : les trois formules, Premium pas encore en vente, plus de « service gratuit »', () => {
    const t = texte(<ConditionsPage />);
    for (const attendu of ['Formules', 'Sans compte', 'Compte gratuit', 'Premium',
      "Le Premium n'est pas encore en vente", 'conditions générales de vente', 'téléchargeable depuis votre profil']) {
      expect(t).toContain(attendu);
    }
    expect(t).not.toContain('service gratuit');
    expect(t).not.toContain('fourni gratuitement');
  });
});
