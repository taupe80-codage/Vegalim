# Procédure en cas de violation de données — VEGALIM

*RGPD, articles 33 et 34. Version du 4 décembre 2026.*

Une **violation de données**, c'est toute perte de confidentialité, d'intégrité ou
de disponibilité de données personnelles : base copiée par un tiers, compte
administrateur piraté, e-mail envoyé à la mauvaise personne, sauvegarde perdue,
base effacée par erreur.

**La règle :** prévenir la CNIL **dans les 72 heures** après en avoir eu connaissance,
sauf si la violation ne crée vraisemblablement aucun risque pour les personnes.
Prévenir aussi les personnes elles-mêmes si le risque est élevé. Et **toujours**
inscrire la violation au registre en bas de ce document, même sans notification.

---

## Étape 1 — Repérer (heure 0)

Signes à prendre au sérieux :
- message d'un membre (« j'ai reçu un e-mail bizarre », « mon compte a changé ») ;
- alerte d'un prestataire (alwaysdata, GitHub, Cloudflare, Resend), qui doit nous prévenir sans délai ;
- connexion inconnue signalée par alwaysdata, GitHub ou Proton Mail ;
- dans les journaux (`grep -rh … ~/admin/logs/`) : rafales de 401 ou 429, routes d'administration appelées par une adresse inconnue ;
- sonde UptimeRobot rouge sans explication, base vide ou modifiée.

**Noter tout de suite** dans le registre (section finale) : date et heure de découverte,
ce qu'on a vu. Le délai de 72 heures part de ce moment.

## Étape 2 — Contenir (dans la première heure)

Selon ce qui est touché. Ne rien effacer : on a besoin des traces.

| Ce qui est compromis | Quoi faire |
|---|---|
| **Garder les preuves, dans tous les cas** | Copier les journaux tout de suite : alwaysdata les efface après 14 jours. En SSH : `tar -czf ~/incident-$(date +%F).tar.gz ~/admin/logs/`, puis le télécharger. |
| Compte alwaysdata | Changer le mot de passe, activer ou vérifier la double authentification, retirer les clés SSH inconnues (*Accès distant > SSH*). |
| Base PostgreSQL | Changer le mot de passe de l'utilisateur (*Bases de données > PostgreSQL > Utilisateurs*), mettre la nouvelle adresse dans `DATABASE_URL` (variables du site), redémarrer. (La sauvegarde utilise cette même variable, sur le serveur.) |
| Jetons de connexion, compte administrateur | Remplacer `SECRET_KEY` dans les variables du site et redémarrer : toutes les sessions sont coupées, chacun doit se reconnecter. Pour un seul compte : « Me déconnecter de tous les appareils » dans son profil (section « Mes données »). |
| Clé d'API d'administration | `python scripts/api_keys.py list`, puis `revoke` ; en créer une neuve et la mettre dans le secret GitHub `VEGALIM_ADMIN_API_KEY`. |
| Compte GitHub | Changer le mot de passe, vérifier la double authentification, révoquer les jetons et applications inconnus, remplacer les secrets du dépôt (Cloudflare, clé d'API d'administration). Les sauvegardes déposées restent illisibles sans la phrase, qui n'est pas chez GitHub. |
| Phrase des sauvegardes (`BACKUP_PASSPHRASE`) | En générer une nouvelle et la mettre dans les variables du site alwaysdata (et le gestionnaire de mots de passe), puis redémarrer. Les 90 jours de sauvegardes existantes restent chiffrés avec l'ancienne : les supprimer dans *Actions* si la phrase a fui, après avoir fait une sauvegarde neuve. |
| Clé de chiffrement santé (`HEALTH_DATA_KEY`) | Changer la clé ([MISE_EN_LIGNE.md, « Changer la clé des données de santé »](../MISE_EN_LIGNE.md)) : nouvelle clé en tête de `HEALTH_DATA_KEY`, redémarrage, vérification par `GET /admin/cle-sante`, puis retrait de l'ancienne. Si la base a pu être copiée avec la clé, le changement ne protège que l'avenir : traiter les données de santé comme exposées et prévenir les membres concernés. |
| Fuite en cours, cause inconnue | Arrêter le site API dans alwaysdata (*Web > Sites*). Le site statique reste en ligne ; les comptes sont indisponibles le temps de comprendre. |
| Erreur d'envoi (e-mail à la mauvaise personne) | Demander au destinataire de supprimer le message ; noter au registre. |
| Données effacées ou altérées | Restaurer la dernière sauvegarde saine ([MISE_EN_LIGNE.md, « Restaurer une sauvegarde »](../MISE_EN_LIGNE.md)). |

## Étape 3 — Évaluer le risque (avant la 48e heure)

Répondre par écrit, dans le registre :
1. **Quelles données ?** E-mails, mots de passe (empreintes argon2id), profils, contributions, **données de santé** ?
2. **Combien de personnes ?** Requête SQL sur la copie de la base, ou ordre de grandeur.
3. **Lisibles ?** Données de santé : chiffrées ; la clé a-t-elle fui aussi ? Sauvegardes : la phrase a-t-elle fui ?
4. **Conséquences possibles** : hameçonnage ciblé, révélation d'une maladie ou d'une allergie, perte de contributions.

| Niveau de risque | Exemple | Obligations |
|---|---|---|
| Aucun risque vraisemblable | Sauvegarde chiffrée perdue, phrase sûre ; base effacée puis restaurée sans perte | Registre seulement |
| Risque | Adresses e-mail et préférences copiées | Registre + **CNIL sous 72 heures** |
| Risque élevé | Données de santé lisibles (clé fuitée), ou mots de passe exposés | Registre + CNIL sous 72 heures + **prévenir chaque personne** sans tarder |

## Étape 4 — Prévenir la CNIL (avant la 72e heure)

- Téléservice : **notifications.cnil.fr**, formulaire de notification de violation.
- Si tout n'est pas encore connu, faire une **notification initiale** dans les 72 heures, puis la compléter.
- Au-delà de 72 heures, notifier quand même en expliquant le retard.
- Contenu demandé : nature de la violation, catégories et nombre approximatif de personnes et de données, conséquences probables, mesures prises, contact (sciencaroma@protonmail.com).

## Étape 5 — Prévenir les personnes (si risque élevé)

Message en clair, par e-mail. Il n'existe pas d'outil d'envoi groupé dans
l'appli : exporter la liste des adresses concernées depuis la base et passer par
Resend (envoi par lots), ou publier un avis sur le site si on ne peut pas joindre
tout le monde.

Modèle :

> **Objet : VEGALIM — incident de sécurité concernant votre compte**
>
> Bonjour,
>
> Le [date], nous avons découvert [ce qui s'est passé, en une phrase simple].
> Les données concernées sont : [liste]. [Les données de santé de votre profil
> étaient / n'étaient pas lisibles.]
>
> Ce que nous avons fait : [mesures]. Ce que nous vous conseillons : [changer
> votre mot de passe sur VEGALIM et partout où vous utilisez le même ; se méfier
> des e-mails qui se réclameraient de VEGALIM ; …].
>
> Pour toute question : sciencaroma@protonmail.com. Vous pouvez aussi saisir la
> CNIL (cnil.fr).
>
> Thomas Rognon, VEGALIM

## Étape 6 — Après

- Corriger la cause, et ajouter un test automatisé quand c'est une faille du code.
- Mettre à jour l'[AIPD](aipd.md) et le [registre](registre.md) si un risque était sous-estimé.
- Compléter la ligne du registre ci-dessous (date de clôture, leçons).

---

## Registre des violations

*À tenir même pour les violations non notifiées (art. 33-5). Une ligne par incident.*

| Découverte (date, heure) | Ce qui s'est passé | Données et nombre de personnes | Risque | CNIL notifiée (date) | Personnes prévenues (date) | Mesures prises | Clôture |
|---|---|---|---|---|---|---|---|
| — | Aucune violation à ce jour | — | — | — | — | — | — |
