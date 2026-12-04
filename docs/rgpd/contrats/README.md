# Contrats de sous-traitance (RGPD art. 28)

Copies des contrats des prestataires qui traitent des données personnelles pour
VEGALIM, téléchargées le **5 décembre 2026** depuis leurs sites. Elles prouvent
quelle version s'appliquait à cette date.

Les fichiers eux-mêmes ne sont **pas versionnés** (`.gitignore` de ce dossier) :
ce sont des documents des prestataires et le dépôt est public. Ils restent sur le
poste du responsable ; en garder aussi une copie hors de ce poste (gestionnaire de
mots de passe, cloud personnel). L'empreinte SHA-256 ci-dessous permet de vérifier
qu'une copie n'a pas changé.

À refaire une fois par an, ou quand un prestataire annonce un nouveau contrat.

## Bilan

| Prestataire | Contrat | S'applique sans signature ? | Transferts hors UE | Délai d'alerte en cas de fuite | État |
|---|---|---|---|---|---|
| alwaysdata | Conditions générales de prestation de service, version du 1er avril 2025, article 17.2 : clauses types de la Commission (décision 2021/915) | Oui, acceptées à l'inscription. L'annexe II (liste des parties) peut être remplie et signée en plus, ce n'est pas obligatoire | Partenaires « situés dans l'Union européenne » (art. 16.5) | « Dans les meilleurs délais » (17.2.9.2) | Conforme. Liste des sous-traitants d'alwaysdata (annexe V) non publiée : la demander à dpo@alwaysdata.com |
| Cloudflare | Customer DPA **version 6.4 du 3 avril 2026**. Fait partie du Self-Serve Subscription Agreement (offre gratuite comprise) | Oui | Data Privacy Framework (art. 6.4) et clauses contractuelles types | « Without undue delay » | Conforme |
| Resend (Plus Five Five, Inc., San Francisco) | Data Processing Addendum, mis à jour le 31 décembre 2025, pré-signé | Oui, à l'acceptation des conditions d'utilisation | Clauses contractuelles types (modules 1 à 3) **et** certification Data Privacy Framework (art. 11.1) | « Without undue delay » (8.6) | Conforme. DPF : voir plus bas |
| GitHub | Data Protection Agreement, version d'octobre 2025 | **Non** : il « fait partie du GitHub Customer Agreement », contrat des offres payantes. Un compte gratuit relève seulement des conditions d'utilisation, qui n'ont pas les clauses de l'art. 28 | DPF et/ou clauses types, **seulement pour les clients du Customer Agreement** | — | **Écart** : voir plus bas |

### Resend et le Data Privacy Framework

- Le DPA de Resend (art. 11.1) dit que Plus Five Five, Inc. a certifié son
  adhésion aux principes du Data Privacy Framework UE–États-Unis.
- Liste officielle : fiche **n° 8907**, <https://www.dataprivacyframework.gov/participant/8907>.
  D'après l'index des moteurs de recherche (5 décembre 2026) : Plus Five Five
  (Resend), cadre UE–États-Unis et extension britannique, statut « Active –
  Re-certification under Review », première certification le 20 février 2025,
  prochaine échéance le 3 mars 2027, pas de cadre suisse. La page est affichée par
  JavaScript et n'a pas pu être lue directement : **à confirmer en l'ouvrant dans
  un navigateur.**
- Même si la certification tombait, les transferts resteraient couverts : le DPA
  inclut les clauses contractuelles types, qui « ne dépendent pas » de la
  certification (page RGPD de Resend).
- Les données de Resend sont stockées aux États-Unis, même avec une région
  d'envoi européenne (eu-west-1) : la région ne règle que l'acheminement.
- 23 sous-traitants ultérieurs, tous aux États-Unis (AWS, Cloudflare, Datadog,
  Anthropic pour des fonctions d'IA non utilisées par l'API d'envoi, etc.) :
  `resend-sous-traitants.html`. Préavis de 14 jours avant tout changement.

### GitHub : sauvegarde sans contrat de sous-traitance

La sauvegarde nocturne (`.github/workflows/sauvegarde.yml`) fait passer la base
**en clair** sur une machine de GitHub, le temps de la chiffrer, puis garde la
copie chiffrée 90 jours. GitHub est donc sous-traitant, mais un compte gratuit
n'a pas de contrat art. 28 avec lui. Pistes, à arbitrer par le responsable :

1. faire le `pg_dump` et le chiffrement **chez alwaysdata** (tâche planifiée),
   et ne confier à GitHub que le fichier déjà chiffré, sans la phrase secrète ;
2. passer à une offre GitHub payante couverte par le Customer Agreement et son
   DPA (à confirmer auprès de GitHub) ;
3. garder les sauvegardes ailleurs, chez un hébergeur européen qui fournit un
   contrat de sous-traitance.

## Fichiers

| Fichier | Source | SHA-256 |
|---|---|---|
| `alwaysdata-conditions-generales.pdf` | <https://www.alwaysdata.com/fr/contrat/36/> | `f84393113b654d617cb560e70c19cac084269a68768446dd40bf1c9a970be023` |
| `alwaysdata-conditions-mutualise.pdf` | <https://www.alwaysdata.com/fr/contrat/28/> | `5cb9b938bfb10afaaa313fc4eff4ccaa26860c95dfca662b05bda41f75486b8d` |
| `alwaysdata-protection-des-donnees.html` | <https://www.alwaysdata.com/fr/protection-des-donnees/> | `9ae5e8b2a1226d1aeceb9cc4a070fcca57021cefb92e1077c3df624405ec4ad2` |
| `cloudflare-dpa-v6.4-2026-04-03.pdf` | <https://www.cloudflare.com/cloudflare-customer-dpa/> (PDF lié depuis la page) | `7c778ab8510c5db073768b105805d88024e82ea4feb8ad19b559f236d51d0be3` |
| `cloudflare-dpa.html` | <https://www.cloudflare.com/cloudflare-customer-dpa/> | `d793a57885658e5304fc349b13b3e268e50921140507427de4d9b0de40e1890a` |
| `github-dpa.html` | <https://github.com/customer-terms/github-data-protection-agreement> | `6eb4b5d99fd53541ac58b2609be1a38ec29716b74f6fef2621d3712def1966ef` |
| `github-conditions.html` | <https://docs.github.com/en/site-policy/github-terms/github-terms-of-service> (en vigueur au 27 avril 2026) | `59d844abfce09063a9321b02065556d9bb84769aa9ab8749bbc782d6449f23e9` |
| `resend-dpa-signe.pdf` | <https://resend.com/static/documents/resend-dpa-signed.pdf> | `f028a0d8c49850dca8ca2959ecd6e853095c55017bf72395567b787dd44c42ef` |
| `resend-dpa.html` | <https://resend.com/legal/dpa> | `3374a15d05be366d7be78ca2f7a09f885dce7d4323b0e369c84fd43eecc07f80` |
| `resend-sous-traitants.html` | <https://resend.com/legal/subprocessors> | `9254c9c3957bd4891c90cb3826ed44066364bf84cd96520a4b81381dfda44d25` |
