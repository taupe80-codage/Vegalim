# Mise en ligne de VEGALIM

Montage retenu le 27 novembre 2026 :

| Partie | Où | Adresse |
|---|---|---|
| Pages pour Google, appli, photos | Cloudflare Pages (gratuit) | `https://recettes.sciencaroma.com` |
| API et base PostgreSQL | alwaysdata, offre gratuite (sans carte) | `https://<compte>.alwaysdata.net` |
| E-mails | Resend, même domaine d'envoi que Sciencaroma | `noreply@mail.sciencaroma.com` |

Le site statique est publié par la tâche GitHub « Déployer le site »
(`.github/workflows/deploy-site.yml`), après chaque CI verte sur `master`.
Ensuite, `scripts/check_static_site.py` contrôle les pages, une photo et les
en-têtes de sécurité du site publié.

Faire les étapes **dans l'ordre**. Les crochets `<…>` sont à remplacer.

---

## 1. API sur alwaysdata

1. Créer le compte gratuit sur alwaysdata.com, sans carte. Le nom du compte
   donne l'adresse de l'API : `https://<compte>.alwaysdata.net`.
2. **Base de données** : *Bases de données > PostgreSQL > Ajouter*. Noter le
   nom de la base, l'utilisateur et le mot de passe. Le serveur s'appelle
   `postgresql-<compte>.alwaysdata.net`, port 5432.
3. **Version de Python** : *Environnement > Python*, choisir **3.13**.
4. **Code**, en SSH (*Accès distant > SSH*) :
   ```bash
   git clone https://github.com/taupe80-codage/Vegalim.git vegalim
   cd vegalim
   python -m venv venv
   venv/bin/python -m pip install -r requirements.txt
   ```
   Les photos (Git LFS) ne sont pas nécessaires côté API : elles sont servies par Cloudflare.
5. **Clés secrètes** à générer une fois, en SSH, et à garder de côté :
   ```bash
   venv/bin/python -c "import secrets; print(secrets.token_urlsafe(64))"          # SECRET_KEY
   venv/bin/python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # HEALTH_DATA_KEY
   venv/bin/python -c "import secrets; print(secrets.token_urlsafe(32))"          # METRICS_TOKEN
   ```
   ⚠️ Ne **jamais** reprendre la `HEALTH_DATA_KEY` de la CI : elle est publique.
   Perdre cette clé rend illisibles les données de santé chiffrées.
6. **Site** : *Web > Sites > Ajouter*, type **Programme utilisateur** :
   - Adresse : `<compte>.alwaysdata.net`
   - Commande : `/home/<compte>/vegalim/venv/bin/python -m uvicorn backend.api.main:app --host $IP --port $PORT`
     (un seul processus, sans `--workers` ni `--reload`)
   - Répertoire de travail : `/home/<compte>/vegalim`
   - Environnement (une ligne par variable) :
     ```
     APP_ENV=production
     SECRET_KEY=<clé générée>
     HEALTH_DATA_KEY=<clé générée>
     METRICS_TOKEN=<clé générée>
     DATABASE_URL=postgresql://<utilisateur>:<mot de passe>@postgresql-<compte>.alwaysdata.net:5432/<base>
     CORS_ORIGINS=https://recettes.sciencaroma.com,https://vegalim.pages.dev
     APP_BASE_URL=https://recettes.sciencaroma.com/ui
     ADMIN_EMAILS=<votre adresse>
     SMTP_HOST=smtp.resend.com
     SMTP_PORT=587
     SMTP_SECURITY=starttls
     SMTP_USER=resend
     SMTP_PASSWORD=<clé API Resend>
     SMTP_FROM=VEGALIM <noreply@mail.sciencaroma.com>
     TURNSTILE_SECRET_KEY=<clé secrète Turnstile, étape 3>
     MALLOC_ARENA_MAX=2
     BACKUP_PASSPHRASE=<phrase secrète des sauvegardes, voir ci-dessous>
     HSTS_TOUJOURS=1
     RATE_LIMIT_TRUSTED_HOPS=0
     RATE_LIMIT_IP_HEADER=x-real-ip
     ```
   - Les deux dernières lignes sont mesurées (2026-12-04) : le relais d'alwaysdata
     (`alproxy`) laisse passer tel quel un X-Forwarded-For envoyé par le visiteur, mais
     écrase `X-Real-IP` avec sa vraie adresse. Ne **jamais** mettre
     `RATE_LIMIT_TRUSTED_HOPS=1` ici : chacun choisirait son adresse.
   - `vegalim.pages.dev` est l'adresse de test du site statique. Si Cloudflare en attribue
     une autre (nom déjà pris), mettre celle-là dans `CORS_ORIGINS` (le contrôle de l'étape 5
     l'affiche).
   - `BACKUP_PASSPHRASE` chiffre les sauvegardes **sur le serveur**, avant qu'elles partent
     chez GitHub (rien n'y arrive en clair). La générer une fois
     (`venv/bin/python -c "import secrets; print(secrets.token_urlsafe(48))"`) et la ranger
     **aussi** dans votre gestionnaire de mots de passe : sans elle, aucune sauvegarde ne se
     relit. Si une phrase existait déjà dans les secrets GitHub, reprendre la même : les
     anciennes sauvegardes restent lisibles avec elle.
   - *Avancé* : temps d'inactivité avant arrêt = **0** (jamais arrêté).
   - *SSL* : cocher **Forcer HTTPS**.
   - **Durée des journaux** (compte, pas le site) : *Avancé > Journaux*, conservation
     **14 jours**. C'est la durée annoncée dans la politique de confidentialité
     (`JOURNAUX_JOURS` dans `frontend/src/legal.js`) : les deux doivent concorder.
     Le journal d'accès contient l'adresse IP des visiteurs ; les journaux de l'API,
     eux, remplacent les adresses e-mail par un pseudonyme (`backend/core/logger.py`).
7. Ouvrir `https://<compte>.alwaysdata.net/healthz` : la réponse doit indiquer
   que la base est joignable. Les migrations s'appliquent toutes seules au démarrage.
   Journaux du site : `/home/<compte>/admin/logs/sites/`.

## 2. E-mails (Resend)

Le domaine `mail.sciencaroma.com` est déjà vérifié pour Sciencaroma.
Créer une **clé API** dédiée à VEGALIM (*API Keys > Create*, droit « Sending
access ») et la mettre dans `SMTP_PASSWORD` ci-dessus. Sans e-mails, personne
ne peut confirmer son adresse, donc ni publier ni modérer.

## 3. Anti-robot (Cloudflare Turnstile)

*Cloudflare > Turnstile > Ajouter un widget* :
- Noms d'hôte : `recettes.sciencaroma.com` et `vegalim.pages.dev`
- Mode : géré
- **Clé du site** (publique) : variable GitHub `VITE_TURNSTILE_SITE_KEY` (étape 4).
- **Clé secrète** : `TURNSTILE_SECRET_KEY` sur alwaysdata (étape 1).

## 4. GitHub (dépôt VEGALIM > Settings > Secrets and variables > Actions)

| Type | Nom | Valeur |
|---|---|---|
| Secret | `CLOUDFLARE_API_TOKEN` | Jeton Cloudflare : *Mon profil > Jetons d'API > Créer*, modèle personnalisé, autorisation **Compte > Cloudflare Pages > Modifier** |
| Secret | `CLOUDFLARE_ACCOUNT_ID` | Identifiant du compte, visible dans le tableau de bord Cloudflare (colonne de droite) |
| Variable | `VEGALIM_API_URL` | `https://<compte>.alwaysdata.net` (sans barre oblique finale) |
| Variable | `VITE_TURNSTILE_SITE_KEY` | Clé du site Turnstile |
| Secret | `VEGALIM_ADMIN_API_KEY` | Pour la purge mensuelle des comptes inactifs, la sauvegarde et le déploiement (reprise du contenu publié en ligne) : en SSH, `venv/bin/python scripts/api_keys.py create <votre adresse>` (adresse listée dans `ADMIN_EMAILS`) |

Facultatif : `CLOUDFLARE_PAGES_PROJECT` (défaut `vegalim`), `VEGALIM_SITE_URL`
(défaut `https://recettes.sciencaroma.com`).

Ni l'adresse de la base ni la phrase des sauvegardes ne vont dans GitHub : depuis le
2026-12-05, la sauvegarde est chiffrée sur le serveur. Les anciens secrets
`DATABASE_URL_BACKUP` et `BACKUP_PASSPHRASE` sont à **supprimer** s'ils existent (la tâche
« Sauvegarde » le rappelle par un avertissement tant qu'ils sont là).

## 5. Premier déploiement

*Actions > Déployer le site > Run workflow*. La tâche :
1. récupère les photos (mises en cache pour les fois suivantes) ;
2. reprend auprès de l'API le contenu publié en ligne (voir ci-dessous) ;
3. compile l'appli avec l'adresse de l'API ;
4. produit les 1 386 pages ;
5. crée le projet Pages au besoin et publie ;
6. contrôle `https://vegalim.pages.dev` (pages, photo, en-têtes).

Elle repart ensuite seule après chaque CI verte sur `master`, et **chaque nuit**
(05 h 17 UTC). Ce que les membres publient (recettes, photos acceptées) et les
décisions de la modération (corrections, prix) vivent sur l'API : le déploiement
les télécharge (`GET /admin/contenu-public`, contenu public seulement) et les met
dans les pages. Une recette ou une photo acceptée apparaît donc sur le site au plus
tard le lendemain matin. Les prix modérés et la nutrition recalculée ne sont repris
que si l'API tourne sur le même commit que le site : juste après un push, tant que
le serveur n'est pas mis à jour, les pages gardent les données du dépôt (le journal
de la tâche le signale).

Regarder la ligne `/idees : …` du contrôle. On attend 200 ; une redirection
vers `/idees/` voudrait dire qu'il faut ajuster la structure des fichiers.

## 6. Domaine `recettes.sciencaroma.com`

Dans cet ordre (sinon Cloudflare répond une erreur 522) :
1. *Cloudflare > Workers et Pages > vegalim > Domaines personnalisés >
   Configurer* : `recettes.sciencaroma.com`.
2. Chez **OVH**, zone DNS de `sciencaroma.com` : ajouter un enregistrement
   **CNAME** `recettes` → `vegalim.pages.dev.`
3. Attendre que Cloudflare indique le domaine « Actif » (certificat compris).

## 7. Tout de suite après

1. **Créer votre compte administrateur en premier** sur
   `https://recettes.sciencaroma.com`, puis cliquer sur le lien de confirmation reçu.
   Tant que l'adresse n'est pas confirmée, la modération reste fermée, même pour vous.
2. **Mesurer `RATE_LIMIT_TRUSTED_HOPS`** :
   - provoquer un refus (11 connexions ratées en une minute) ;
   - lire la ligne `ratelimit.exceeded … xff=… peer=… cand=[…] hdrs=…` dans les
     journaux (`grep -rh "ratelimit.exceeded" ~/admin/logs/ | tail -3`) ;
   - si `xff` contient votre adresse en dernier, passer la variable à `1` et redémarrer le site ;
   - si `xff=-` (cas d'alwaysdata le 2026-12-04 : `peer=::1`, réglé par
     `RATE_LIMIT_IP_HEADER=x-real-ip`), chercher votre adresse
     dans `cand=[…]` et mettre le nom de cet en-tête dans `RATE_LIMIT_IP_HEADER`
     (par exemple `x-real-ip`), puis redémarrer ;
   - refaire l'essai en envoyant un faux en-tête : l'adresse `ip=` du journal doit
     rester la vôtre.
3. Vérifier les en-têtes de l'API : `curl -sI https://<compte>.alwaysdata.net/healthz`
   doit montrer `strict-transport-security`.
4. Ajouter des sondes UptimeRobot : `https://<compte>.alwaysdata.net/healthz`
   et `https://recettes.sciencaroma.com/idees`.
5. Google Search Console : déclarer le sous-domaine (ou vérifier qu'il est couvert
   par une propriété « domaine » `sciencaroma.com`) et envoyer
   `https://recettes.sciencaroma.com/sitemap.xml`.
6. **Sauvegardes** : l'offre gratuite d'alwaysdata n'en garde que 3 jours. La tâche
   « Sauvegarde » (`.github/workflows/sauvegarde.yml`) en fait une chaque nuit, hors
   d'alwaysdata, gardée 90 jours. Elle comprend la base et les fichiers que l'API écrit
   sur son disque (photos des membres notamment), chiffrées **sur le serveur** : GitHub ne
   voit que le fichier chiffré. Vérifier d'abord que le serveur a ce qu'il faut :
   ```bash
   curl -s -H "X-API-Key: <clé admin>" https://<compte>.alwaysdata.net/admin/sauvegarde-chiffree/verifier
   ```
   La réponse doit dire `"pret": true` : `pg_dump` au moins de la version du serveur
   PostgreSQL, `gpg` présent, phrase configurée. Sinon, désigner les bons outils avec les
   variables `PG_DUMP` et `GPG` (chemin complet) dans l'environnement du site. Lancer ensuite
   la tâche une première fois à la main (*Actions > Sauvegarde > Run workflow*) et vérifier
   qu'elle passe au vert, puis
   **faire une restauration d'essai** (section suivante) : une sauvegarde jamais relue
   n'est pas une sauvegarde.

## Restaurer une sauvegarde

1. *Actions > Sauvegarde* > choisir une exécution > télécharger l'artefact
   `vegalim-AAAA-MM-JJ` (un `.zip`).
2. Sur votre ordinateur (Linux, WSL ou Git Bash), avec la phrase `BACKUP_PASSPHRASE` :
   ```bash
   unzip vegalim-AAAA-MM-JJ.zip
   gpg --decrypt vegalim-AAAA-MM-JJ.tar.gpg | tar -xf -
   ```
   On obtient `base.sql.gz` (la base) et `fichiers.tar.gz` (les fichiers de l'API).
3. **Base** : la recharger dans une base **vide** (en créer une neuve dans
   *Bases de données > PostgreSQL*, ou vider l'ancienne) :
   ```bash
   gunzip -c base.sql.gz | psql "postgresql://<utilisateur>:<mot de passe>@postgresql-<compte>.alwaysdata.net:5432/<base>"
   ```
4. **Fichiers** : envoyer `fichiers.tar.gz` sur le serveur (SFTP), puis en SSH :
   ```bash
   cd /home/<compte>/vegalim && tar -xzf ~/fichiers.tar.gz
   ```
   Le fichier `sauvegarde.json` de l'archive indique sa date et le nombre de fichiers.
5. Redémarrer le site depuis *Web > Sites* (bouton de redémarrage du site). Au
   démarrage, l'API rejoue les prix et corrections d'ingrédients acceptés, gardés en
   base : ces fichiers-là ne sont pas dans l'archive. La `HEALTH_DATA_KEY` doit
   contenir la clé en service à la date de la sauvegarde, sinon les données de santé
   restent illisibles. Sauvegarde antérieure à un changement de clé : mettre
   `HEALTH_DATA_KEY=<clé actuelle>,<ancienne clé>`, l'API rechiffre au démarrage.

Essai sans toucher à la production : charger `base.sql.gz` dans une base locale
(`createdb essai && gunzip -c base.sql.gz | psql essai`) et ouvrir `fichiers.tar.gz`.

Essai fait le 2026-12-04 sous Windows (sauvegarde du jour : base PostgreSQL 17.12,
dump par pg_dump 19) :
- déchiffrer dans PowerShell avec le gpg de Git (la phrase est demandée dans une fenêtre) :
  `& "C:\Program Files\Git\usr\bin\gpg.exe" --output sauvegarde.tar --decrypt vegalim-AAAA-MM-JJ.tar.gpg`,
  puis `tar -xf sauvegarde.tar` ;
- base jetable dans Docker, de la même version que la production :
  `docker run -d --name vegalim-essai -p 127.0.0.1:55432:5432 -e POSTGRES_PASSWORD=essai -e POSTGRES_DB=essai postgres:17`,
  puis `gunzip -c base.sql.gz | docker exec -i vegalim-essai psql -v ON_ERROR_STOP=1 -U postgres -d essai` ;
- le dump commence par une ligne `\restrict` : il faut un `psql` récent (17.6 ou plus),
  d'où celui du conteneur ;
- vérifier que l'API accepte la base : `DATABASE_URL=postgresql://postgres:essai@127.0.0.1:55432/essai`
  puis `python -m alembic upgrade head` (passé sans erreur ce jour-là) ;
- à la fin : `docker rm -f vegalim-essai` et effacer les fichiers déchiffrés.

Essai refait le 2026-12-05 sur la première sauvegarde chiffrée par le serveur
(`vegalim-2026-12-05.tar.gpg`, 20 Ko) : même méthode, déchiffrement par gpg de Git,
base rechargée sans erreur dans PostgreSQL 17 (19 tables, 1 compte, migration
`b5c6d7e8f9a0` = la dernière), comptes relus par l'API ; `fichiers.tar.gz` contient
`community_recipes.json`, `ingredient_corrections.json` et `sauvegarde.json`.

## Changer la clé des données de santé

À faire si `HEALTH_DATA_KEY` a pu fuir (voir `docs/rgpd/violation.md`), ou par
précaution. Les allergies, objectifs santé et phases du cycle sont repassés sous la
nouvelle clé par l'API elle-même, au démarrage (`backend/services/cle_sante.py`) :
la clé n'existe que dans les variables du site, pas en SSH.

1. Nouvelle clé, en SSH :
   ```bash
   cd ~/vegalim && venv/bin/python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
   La ranger tout de suite dans le gestionnaire de mots de passe.
2. *Web > Sites > Modifier > Environnement* : remplacer la ligne par
   `HEALTH_DATA_KEY=<nouvelle clé>,<ancienne clé>` (nouvelle **en premier**, une
   virgule, sans espace), puis redémarrer le site. Au démarrage, la nouvelle clé
   chiffre, les deux déchiffrent, et tout est rechiffré avec la nouvelle : ligne
   `cle_sante.rechiffrement … illisibles=0` dans le journal du site.
3. Vérifier (une seule ligne, en SSH, avec la clé d'API d'administration) :
   ```bash
   curl -s -H "X-API-Key: <clé admin>" https://vegalim.alwaysdata.net/admin/cle-sante
   ```
   Attendu : `"anciennes_cles":0`, `"illisibles":0`, `"peut_retirer_anciennes_cles":true`.
   La réponse ne contient que des nombres, jamais de clé ni de donnée. Puis
   `history -c && history -w` (la clé admin a été tapée).
4. Remettre `HEALTH_DATA_KEY=<nouvelle clé>` seule, redémarrer, revérifier.
5. **Garder l'ancienne clé 90 jours** dans le gestionnaire de mots de passe : les
   sauvegardes d'avant le changement en ont besoin (voir « Restaurer une sauvegarde »).

Si `illisibles` n'est pas à 0 : une valeur a été chiffrée par une clé qui n'est pas
dans la liste. Elle n'est jamais réécrite ni effacée ; remettre la bonne clé en fin
de liste suffit. En attendant, l'appli l'affiche comme vide.

## Mettre à jour l'API

Ne **pas** faire un simple `git pull` sur le serveur. L'API réécrit en marche
plusieurs fichiers suivis par git : le catalogue de prix quand la modération accepte
un prix, la nutrition précalculée quand elle accepte une correction d'ingrédient.
`git pull` refuserait toute mise à jour qui touche ces fichiers. Les décisions, elles,
sont gardées en base. En SSH :

```bash
cd /home/<compte>/vegalim && bash scripts/mettre_a_jour_serveur.sh
```

Le script :
1. s'arrête s'il n'y a rien de nouveau, ou si un autre fichier a été modifié sur le serveur ;
2. remet ces fichiers à l'état du dépôt, met le code à jour et installe les dépendances.

Ensuite, **redémarrer le site** (*Web > Sites*). Au démarrage, l'API :
1. applique les migrations ;
2. rejoue les prix acceptés, à partir de la version du dépôt ;
3. refait le recalcul nutritionnel des ingrédients corrigés.

Le journal du site le confirme par une ligne `donnees_en_ligne.reappliquer`. Un prix
que le dépôt a changé depuis n'est pas rejoué : c'est le dépôt qui l'emporte, et le
journal le signale (`prix non rejoué`).

Avant une mise à jour qui ajoute une migration, lancer d'abord la tâche
« Sauvegarde » à la main.

Mémoire : le premier démarrage après une mise à jour monte à environ 200 Mo, le
temps du recalcul. C'est le même recalcul que lorsque la modération accepte une
correction. Les redémarrages ordinaires restent vers 160 Mo, car ils sautent le
recalcul déjà fait. (Mesures dans WSL, limite d'alwaysdata gratuit : 256 Mo.)

## Comptes Premium

Trois niveaux depuis le 5 décembre 2026. Sans compte : recherche et fiches. Compte
gratuit : profil, favoris, Mon frigo, avis et propositions. Premium : tout le reste.
Le paiement en ligne n'est pas encore branché : le Premium s'active à la main, en SSH.

```bash
cd /home/<compte>/vegalim
venv/bin/python scripts/comptes_premium.py activer <adresse>    # --plan famille possible
venv/bin/python scripts/comptes_premium.py retirer <adresse>
venv/bin/python scripts/comptes_premium.py liste
```

Le membre voit le changement au prochain chargement de page. Les adresses de
modération (`ADMIN_EMAILS`, confirmées) ont le Premium d'office.

## Limites connues

- Une **photo de membre acceptée** pour une recette du catalogue n'apparaît sur
  le site (appli comprise) qu'au déploiement suivant, au plus tard le lendemain
  matin : Cloudflare sert les photos à l'adresse du site. Les photos des
  **recettes de membres**, elles, sont servies par l'API et s'affichent tout de suite.
- L'offre gratuite d'alwaysdata **interdit l'usage lucratif**. Si VEGALIM gagne
  de l'argent un jour, l'API devra passer sur une offre payante ; le site statique
  ne change pas.
