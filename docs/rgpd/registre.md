# Registre des activités de traitement — VEGALIM

*RGPD, article 30. Tenu à jour par le responsable de traitement. Version du 4 décembre 2026.*

Le registre est obligatoire ici malgré la petite taille de la structure : VEGALIM
traite des données de santé (article 9), ce qui écarte l'exemption de l'article 30-5.

## Responsable de traitement

| | |
|---|---|
| Responsable | Thomas Rognon, personne physique (entreprise en cours de création) |
| Adresse | Puycornet, 82220, France |
| Contact pour les données personnelles | sciencaroma@protonmail.com |
| Délégué à la protection des données | Aucun : non obligatoire (pas d'autorité publique, pas de suivi à grande échelle ni de traitement de données de santé à grande échelle). À réexaminer si le service grandit. |
| Service | VEGALIM, `https://recettes.sciencaroma.com` (site) et `https://vegalim.alwaysdata.net` (API) |

## Prestataires (sous-traitants) et transferts hors Union européenne

| Prestataire | Ce qu'il fait | Données concernées | Lieu | Encadrement du transfert |
|---|---|---|---|---|
| alwaysdata (SARL, Paris) | Héberge l'API, la base PostgreSQL et les fichiers envoyés (photos) ; tient le journal d'accès | Toutes les données des comptes ; adresse IP des requêtes à l'API | France | Pas de transfert ; clauses types art. 28 dans ses conditions générales (art. 17.2) |
| Cloudflare, Inc. | Sert le site statique ; anti-robot Turnstile à l'inscription | Adresse IP et données techniques du navigateur des visiteurs du site | États-Unis (réseau mondial) | DPA v6.4 : Data Privacy Framework et clauses contractuelles types |
| Resend | Envoie les e-mails | Adresse e-mail, contenu des e-mails (liens de confirmation, suivi des contributions) | États-Unis | DPA pré-signé : clauses contractuelles types et Data Privacy Framework (fiche n° 8907) |
| GitHub (Microsoft) | Garde 90 jours la sauvegarde nocturne, **chiffrée sur le serveur avant envoi** (AES-256) ; GitHub n'a ni la base en clair ni la phrase | Copie chiffrée de la base et des fichiers, illisible sans la phrase | États-Unis | GitHub, Inc. certifié Data Privacy Framework ; pas de contrat art. 28 en offre gratuite, d'où le chiffrement préalable (voir `contrats/README.md`) |
| UptimeRobot | Sonde la disponibilité du site et de l'API toutes les 5 minutes | Aucune donnée personnelle des membres | — | Sans objet |

Aucune donnée n'est vendue, louée ni transmise à des fins commerciales ou publicitaires.
Aucun outil de mesure d'audience ni cookie publicitaire.

---

## Traitement 1 — Comptes des membres

| | |
|---|---|
| Finalité | Créer et gérer un compte, s'identifier, confirmer l'adresse e-mail, réinitialiser le mot de passe |
| Base légale | Exécution du service demandé (art. 6-1-b) |
| Personnes concernées | Membres de 15 ans et plus (case à cocher à l'inscription) |
| Données | Adresse e-mail ; empreinte argon2id du mot de passe ; dates de création, de confirmation de l'adresse, de dernière connexion, d'avertissement d'inactivité ; version des conditions acceptée et date ; préférence d'e-mails ; compteur de sessions (déconnexion de tous les appareils) |
| Destinataires | Le responsable ; alwaysdata (hébergement) ; Resend (e-mails) |
| Durée | Tant que le compte sert. Sans connexion pendant 3 ans : e-mail d'avertissement, puis suppression 30 jours après (`services/account_retention.py`, tâche mensuelle). Suppression immédiate à la demande, depuis le profil. Lien de confirmation : 48 heures ; lien de réinitialisation : 30 minutes, usage unique. |
| Source dans le code | `db/models.py` (User, EmailVerificationToken, PasswordResetToken), `api/routes/auth.py` |

## Traitement 2 — Profil et personnalisation

| | |
|---|---|
| Finalité | Adapter les suggestions de recettes, les menus et les courses |
| Base légale | Exécution du service (art. 6-1-b) |
| Données | Régime, budget, nombre de convives, ingrédients aimés ou évités ; recettes aimées, écartées ou consultées ; versions de recettes modifiées et enregistrées |
| Destinataires | Le responsable ; alwaysdata |
| Durée | Recettes consultées : 180 jours (et 500 entrées au plus), purge quotidienne. Recettes aimées ou écartées, profil, versions enregistrées : jusqu'à la suppression du compte. |
| Source | `UserProfile`, `RecipeHistory`, `RecipeVersion` ; `services/retention.py` |

Sans compte, les réglages (filtres, frigo, menus, budget) restent dans le stockage
local du navigateur et ne sont pas envoyés au serveur : pas de traitement côté VEGALIM.

## Traitement 3 — Données de santé

| | |
|---|---|
| Finalité | Proposer des recettes compatibles avec un objectif nutritionnel (par exemple diabète), des allergies, une phase du cycle ou la ménopause |
| Base légale | Consentement explicite (art. 9-2-a), donné par une case distincte dans le profil, retirable à tout moment |
| Données enregistrées | Objectif nutritionnel et allergies, **chiffrés** en base (Fernet : AES-128-CBC et HMAC-SHA256, clé `HEALTH_DATA_KEY` distincte de la base). Un champ « phase du cycle » existe en base mais l'appli ne l'utilise pas. |
| Données non enregistrées | Page Cycle : phase, date de début, ménopause restent dans le navigateur (sessionStorage, ou localStorage si « Mémoriser sur cet appareil »). Pour lister les recettes adaptées, la phase (ou « ménopause ») est envoyée à l'API **dans le corps** d'une requête POST ; elle sert au calcul puis est oubliée. Depuis le 5 décembre 2026 la page Cycle est réservée au compte Premium : la requête porte le jeton de connexion, qui sert seulement à vérifier l'accès (la phase n'est pas associée au compte). Elle n'apparaît ni dans l'adresse, ni dans le journal d'accès, ni dans les journaux de l'API (corrigé le 4 décembre 2026, commit 92afff6). |
| Destinataires | Le responsable ; alwaysdata (données chiffrées) ; GitHub (sauvegarde, données toujours chiffrées par l'application) |
| Durée | Jusqu'au retrait du consentement (effacement immédiat) ou à la suppression du compte. Sauvegardes : 90 jours. |
| Source | `UserProfile.health_consent`, `core/encryption.py`, `api/routes/profile.py`, `frontend/src/healthStore.js` |

## Traitement 4 — Contributions et modération

| | |
|---|---|
| Finalité | Publier les recettes, photos, avis, réponses, corrections d'ingrédients et prix proposés par les membres ; les modérer ; traiter les signalements de contenus (règlement sur les services numériques, art. 16 et 17) |
| Base légale | Exécution du service (art. 6-1-b) ; obligation légale pour le traitement des signalements (art. 6-1-c) |
| Données | Contenu proposé, pseudo affiché, adresse e-mail de l'auteur (jamais publiée), licence accordée, décision de modération, adresse du modérateur ; signalements : motif, explication, auteur du signalement, décision motivée |
| Destinataires | Public : contenu et pseudo. Modérateurs : contenu en attente avec l'adresse de l'auteur. |
| Durée | Jusqu'à la suppression du compte : contributions non publiées effacées ; **photos publiées et corrections acceptées conservées**, sans lien avec l'adresse (annoncé dans les conditions d'utilisation). Signalements traités : 1 an après la décision, puis effacés ; l'auteur d'un signalement est anonymisé si son compte est supprimé. |
| Source | `RecipeSubmission`, `PhotoSubmission`, `RecipeReview`, `ReviewReport`, `IngredientCorrection`, `PriceProposal`, `ContentReport` ; `api/routes/content_reports.py` |

## Traitement 5 — Notifications et e-mails

| | |
|---|---|
| Finalité | Prévenir le membre du suivi de ses contributions et signalements, de l'avertissement d'inactivité |
| Base légale | Exécution du service (art. 6-1-b) |
| Données | Adresse e-mail ; texte de la notification |
| Destinataires | Resend (e-mails) ; alwaysdata |
| Durée | Notifications dans l'appli : 90 jours (et 100 par compte). Les e-mails facultatifs sont désactivables ; chaque e-mail contient un lien de désinscription. |

## Traitement 6 — Sécurité et lutte contre les abus

| | |
|---|---|
| Finalité | Empêcher les inscriptions automatiques, le forçage des mots de passe et la surcharge ; diagnostiquer les pannes |
| Base légale | Intérêt légitime (art. 6-1-f) : sécurité du service et des comptes |
| Données | Adresse IP (limitation des requêtes, lue dans l'en-tête `X-Real-IP` posé par alwaysdata) ; données techniques du navigateur pour Turnstile ; journal d'accès (IP, date, adresse demandée, navigateur) ; journaux de l'API |
| Destinataires | alwaysdata (journal d'accès) ; Cloudflare (Turnstile, journaux du site) |
| Durée | Compteurs de limitation : en mémoire, une heure au plus. Journal d'accès alwaysdata : 14 jours (réglé dans *Avancé > Journaux*). Journaux de l'API : les adresses e-mail y sont remplacées par un pseudonyme (`core/logger.py`). Journaux de Cloudflare : selon ses durées. |

## Traitement 7 — Sauvegardes

| | |
|---|---|
| Finalité | Pouvoir restaurer le service après une panne, une erreur ou une attaque |
| Base légale | Intérêt légitime (art. 6-1-f) ; obligation de sécurité (art. 32) |
| Données | Toute la base et les fichiers envoyés par les membres |
| Destinataires | alwaysdata (fabrication et chiffrement) ; GitHub (stockage du fichier chiffré seulement) |
| Durée | 90 jours, puis effacement automatique par GitHub. Un compte supprimé disparaît donc des sauvegardes au plus tard 90 jours après. |
| Sécurité | pg_dump et chiffrement AES-256 (GPG) **sur le serveur alwaysdata**, puis relecture ; phrase secrète dans l'environnement du serveur et dans le gestionnaire de mots de passe du responsable, jamais chez GitHub ; dépôt public mais artefact illisible sans la phrase. Restauration d'essai réussie le 4 décembre 2026. |
| Source | `backend/services/sauvegarde_chiffree.py`, `.github/workflows/sauvegarde.yml`, `docs/MISE_EN_LIGNE.md` |

## Traitement 8 — API pour les professionnels

| | |
|---|---|
| Finalité | Donner accès au catalogue à des services tiers, par clé d'API, avec quotas |
| Base légale | Exécution du contrat (art. 6-1-b) |
| Données | Adresse e-mail du client, offre, empreinte SHA-256 des clés (jamais la clé en clair), compteurs quotidiens |
| Durée | Compte client : jusqu'à la fin de la relation. Compteurs : 2 jours. |
| Source | `ApiUser`, `ApiKey`, `DailyQuota` ; `scripts/api_keys.py` |

## Traitement 9 — Demandes d'exercice des droits

| | |
|---|---|
| Finalité | Répondre aux demandes d'accès, de rectification, d'effacement, d'opposition, de portabilité |
| Base légale | Obligation légale (art. 6-1-c, articles 12 à 22) |
| Données | Adresse e-mail, objet de la demande, réponse |
| Destinataires | Le responsable (boîte Proton Mail) |
| Durée | Réponse sous un mois. Garder l'échange 5 ans (preuve en cas de contestation), puis le supprimer. |
| Outils en libre-service | Téléchargement de toutes ses données et suppression du compte depuis le profil (« Mes données ») |

---

## Mesures de sécurité communes (art. 32)

- HTTPS partout, HSTS ; en-têtes de sécurité (CSP, `X-Frame-Options`, `nosniff`).
- Mots de passe : argon2id (les anciennes empreintes bcrypt sont remplacées à la connexion suivante). Jetons de connexion signés, 24 heures, révocables (déconnexion de tous les appareils).
- Données de santé chiffrées par l'application, avec une clé distincte des accès à la base.
- Adresse e-mail confirmée avant toute publication ; anti-robot à l'inscription ; limitation des tentatives par adresse IP réelle.
- Secrets hors du dépôt (`.env`, variables alwaysdata, secrets GitHub) ; journaux sans adresse e-mail.
- Purge quotidienne des données expirées ; suppression des comptes inactifs.
- Sauvegardes chiffrées hors de l'hébergeur, avec restauration testée.
- Procédure en cas de violation : [violation.md](violation.md). Analyse des risques : [aipd.md](aipd.md).

## Historique

| Date | Modification |
|---|---|
| 4 décembre 2026 | Première version, d'après la production en ligne. Ajout de GitHub aux prestataires de la politique de confidentialité ; phase du cycle sortie des adresses de requêtes. |
| 5 décembre 2026 | Contrats des prestataires rangés dans `contrats/` ; Resend certifié DPF ; écart relevé pour GitHub (pas de DPA en offre gratuite), corrigé le jour même : la sauvegarde est chiffrée sur le serveur, GitHub ne reçoit plus rien en clair. |
