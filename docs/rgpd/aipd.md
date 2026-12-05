# Analyse d'impact relative à la protection des données (AIPD) — VEGALIM

*RGPD, article 35. Méthode de la CNIL, simplifiée. Version du 4 décembre 2026.*

## 1. Pourquoi une analyse d'impact

La CNIL demande une AIPD quand un traitement remplit au moins deux critères de sa
liste. VEGALIM en remplit deux, peut-être trois :

| Critère CNIL | VEGALIM |
|---|---|
| Données sensibles | **Oui** : objectif nutritionnel (diabète…), allergies, phase du cycle, ménopause |
| Évaluation ou profilage | **Oui** : suggestions de recettes calculées d'après le profil et l'historique |
| Personnes vulnérables | En partie : membres dès 15 ans ; personnes atteintes d'une maladie chronique |
| Grande échelle | Non, aujourd'hui |
| Croisement de données | Non |
| Usage innovant, décision automatisée aux effets juridiques, exclusion d'un service | Non |

Le traitement est de petite taille au lancement. L'analyse est faite quand même,
avant l'ouverture, et sera revue si le nombre de membres grandit beaucoup ou si
l'abonnement payant arrive.

## 2. Description du traitement

Le détail des données, durées et prestataires est dans le [registre](registre.md).
En résumé :

- **Sans compte** : consultation libre ; réglages gardés dans le navigateur ; rien sur le serveur sauf le journal d'accès (IP, 14 jours).
- **Avec compte** : e-mail, mot de passe (empreinte argon2id), profil, historique, contributions.
- **Santé, avec consentement explicite** : objectif et allergies chiffrés en base. Phase du cycle et ménopause : jamais enregistrées sur le serveur ; envoyées dans le corps d'une requête, le temps de calculer la liste de recettes. Depuis le 5 décembre 2026 la page est réservée au compte Premium : la requête porte le jeton de connexion, qui sert seulement à vérifier l'accès ; la phase n'est pas associée au compte.
- **Hébergement** : alwaysdata (France) ; site sur Cloudflare ; e-mails par Resend ; sauvegardes sur GitHub. Trois prestataires américains (voir section 5).

## 3. Nécessité et proportionnalité

| Principe | Ce qui est fait | Appréciation |
|---|---|---|
| Finalités déterminées | Suggestions de recettes, communauté, sécurité, sauvegarde | Conforme |
| Minimisation | Pas de nom, pas de date de naissance (case « 15 ans et plus »), pas de géolocalisation, pas de mesure d'audience. Le prénom saisi à l'inscription n'est pas enregistré. Données du cycle gardées dans le navigateur. | Conforme |
| Exactitude | Le membre modifie son profil à tout moment | Conforme |
| Durées limitées | Durées en jours, purge quotidienne, comptes inactifs supprimés après 3 ans | Conforme |
| Base légale | Contrat ; intérêt légitime pour la sécurité ; consentement explicite et distinct pour la santé ; obligation légale pour les signalements | Conforme |
| Information | Politique de confidentialité, conditions, encadré santé sur les pages concernées | Conforme |
| Droits | Export et suppression en libre-service ; autres droits par e-mail sous un mois ; retrait du consentement santé = effacement immédiat | Conforme |
| Sous-traitants | Liste publiée ; contrats rangés dans `contrats/` (5 décembre 2026) | alwaysdata, Cloudflare et Resend couverts ; GitHub sans contrat art. 28 en offre gratuite, d'où la sauvegarde chiffrée sur le serveur avant envoi |
| Transferts hors UE | Cloudflare, Resend, GitHub | Voir le risque 5 |

**Choix qui réduisent le risque à la source :**
- le service fonctionne sans compte ; la santé est facultative et séparée ;
- l'appli ne déduit rien de sensible qui ne lui ait été donné (pas de profilage publicitaire) ;
- les suggestions n'ont aucun effet juridique : la personne voit une liste de recettes, rien n'est décidé pour elle.

## 4. Mesures existantes

**Sur les données :** chiffrement des données de santé par l'application (clé
`HEALTH_DATA_KEY`, distincte des accès à la base) ; mots de passe hachés en argon2id ; clés
d'API stockées en empreinte SHA-256 ; adresses e-mail pseudonymisées dans les
journaux ; durées de conservation appliquées chaque jour.

**Sur les accès :** HTTPS et HSTS ; CSP ; adresse confirmée avant toute publication ;
anti-robot à l'inscription ; limitation des tentatives par adresse IP réelle
(réglée et vérifiée le 4 décembre 2026) ; jetons de 24 heures, révocables ; modération
réservée aux comptes administrateurs à l'adresse confirmée.

**Sur la continuité :** sauvegarde nocturne chiffrée hors de l'hébergeur, 90 jours,
restauration testée le 4 décembre 2026 ; sondes de disponibilité (UptimeRobot).

**Organisation :** secrets hors du dépôt ; procédure en cas de violation
([violation.md](violation.md)) ; tests automatisés de la plupart de ces règles.

## 5. Risques

Échelle de la CNIL : négligeable, limitée, importante, maximale.

### Risque 1 — Accès illégitime aux données (fuite)

| | |
|---|---|
| Ce qui pourrait arriver | Vol des identifiants alwaysdata, GitHub ou d'un compte administrateur ; faille dans l'API ; fuite de la base |
| Conséquences pour les personnes | Adresse e-mail et préférences alimentaires exposées (hameçonnage ciblé, gêne) ; si la clé de chiffrement fuit aussi : objectif de santé et allergies révélés |
| Sources | Pirate, mot de passe réutilisé, erreur de configuration |
| Mesures | Chiffrement des données de santé, argon2id, secrets hors du dépôt, limitation des tentatives, CSP |
| Point faible | La clé `HEALTH_DATA_KEY` est dans les variables d'environnement du même serveur que la base : une prise de contrôle complète du compte alwaysdata donnerait les deux. Changement de clé possible depuis le 5 décembre 2026 (rechiffrement par l'API au démarrage, `services/cle_sante.py`). |
| Gravité | Importante (données de santé, même peu nombreuses) |
| Vraisemblance | Limitée |

### Risque 2 — Modification non désirée des données

| | |
|---|---|
| Ce qui pourrait arriver | Un tiers modifie un profil, publie au nom d'un membre, altère des recettes ou des valeurs nutritionnelles |
| Conséquences | Recette proposée à tort comme compatible avec une allergie ou un objectif de santé : risque pour la santé de la personne |
| Mesures | Authentification, modération avant publication, historique des décisions, avertissement « vérifiez toujours les étiquettes » sur les pages santé |
| Gravité | Importante (allergies) |
| Vraisemblance | Limitée |

### Risque 3 — Disparition des données

| | |
|---|---|
| Ce qui pourrait arriver | Panne ou fermeture du compte alwaysdata, erreur de manipulation, rançongiciel |
| Conséquences | Perte des comptes et des contributions ; gêne, pas d'atteinte grave |
| Mesures | Sauvegarde quotidienne chiffrée hors de l'hébergeur, 90 jours, restauration testée |
| Gravité | Limitée |
| Vraisemblance | Négligeable à limitée |

### Risque 4 — Données de santé déduites ou exposées hors de la base

| | |
|---|---|
| Ce qui pourrait arriver | La phase du cycle ou la ménopause apparaissent dans des journaux ; un avis public révèle une maladie |
| Mesures | Phase envoyée dans le corps de la requête, hors des journaux (corrigé le 4 décembre 2026) ; journaux sans e-mail ; modération des avis ; motif de signalement « données personnelles » |
| Risque restant | Le texte libre (avis, recettes) peut contenir une information de santé écrite par le membre lui-même, publiée sous son pseudo |
| Gravité | Limitée |
| Vraisemblance | Limitée |

### Risque 5 — Transferts vers les États-Unis

| | |
|---|---|
| Ce qui pourrait arriver | Accès d'autorités américaines aux données gérées par Cloudflare, Resend ou GitHub |
| Données exposées | Cloudflare : IP des visiteurs du site. Resend : adresses e-mail et contenu des e-mails (aucune donnée de santé). GitHub : seulement la sauvegarde déjà chiffrée sur le serveur (AES-256), sans la phrase. |
| Mesures | Cloudflare et Resend : clauses contractuelles types et Data Privacy Framework. GitHub : certifié DPF ; sans contrat de sous-traitance en offre gratuite, il ne reçoit que du chiffré. Aucune donnée de santé lisible chez ces prestataires |
| Gravité | Limitée |
| Vraisemblance | Négligeable |

### Risque 6 — Mineurs

| | |
|---|---|
| Ce qui pourrait arriver | Une personne de moins de 15 ans crée un compte et enregistre des données de santé |
| Mesures | Case « 15 ans et plus » obligatoire ; aucune collecte de date de naissance ; consultation sans compte ouverte à tous |
| Gravité | Limitée |
| Vraisemblance | Limitée |

## 6. Plan d'action

| Action | Risque | Priorité | État |
|---|---|---|---|
| Activer la double authentification sur alwaysdata, GitHub, Cloudflare, OVH, Resend et la boîte Proton Mail | 1 | Haute | À vérifier par le responsable |
| Garder la phrase des sauvegardes et la `HEALTH_DATA_KEY` dans un gestionnaire de mots de passe, hors du serveur | 1, 3 | Haute | À vérifier par le responsable |
| Outil de changement de `HEALTH_DATA_KEY` (déchiffrer avec l'ancienne, rechiffrer avec la nouvelle) | 1 | Moyenne | Fait le 5 décembre 2026 (`services/cle_sante.py`, marche à suivre dans `MISE_EN_LIGNE.md`) |
| Télécharger et ranger les contrats de sous-traitance (DPA) d'alwaysdata, Cloudflare, Resend et GitHub ; vérifier la certification DPF de Resend | 5 | Moyenne | Fait le 5 décembre 2026 (`contrats/`) ; fiche DPF n° 8907 à confirmer dans un navigateur |
| Sauvegarde : ne plus faire passer la base en clair chez GitHub | 5 | Moyenne | Fait et mis en service le 5 décembre 2026 (`sauvegarde_chiffree.py`) ; anciens secrets GitHub supprimés |
| Demander à alwaysdata (dpo@alwaysdata.com) sa liste de sous-traitants ultérieurs (annexe V) | 5 | Basse | À faire |
| Refaire une restauration d'essai sur une sauvegarde contenant des comptes | 3 | Moyenne | Fait le 5 décembre 2026 sur la sauvegarde chiffrée par le serveur (19 tables, 1 compte, schéma à jour). Aucun profil de santé en base ce jour-là : le déchiffrement des données de santé reste à essayer quand il y en aura |
| Revoir cette analyse à 1 000 membres, ou à l'arrivée du paiement | Tous | — | Prévu |

## 7. Conclusion

Avec les mesures déjà en place, le risque restant est jugé **acceptable** :
peu de données sensibles, chiffrées, facultatives et séparées ; aucune décision
automatisée qui produise d'effet juridique ; sauvegardes testées. Le point le plus
sensible est l'accès aux comptes d'administration (risque 1) : la double
authentification partout est l'action la plus utile.

Consultation préalable de la CNIL (art. 36) : non nécessaire, le risque résiduel
n'étant pas élevé.

| | |
|---|---|
| Rédigée le | 4 décembre 2026 |
| Validée par le responsable de traitement | *(date et nom à compléter après relecture)* |
| Prochaine revue | Décembre 2027, ou plus tôt (voir plan d'action) |
