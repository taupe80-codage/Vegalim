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
     HSTS_TOUJOURS=1
     RATE_LIMIT_TRUSTED_HOPS=0
     ```
   - `vegalim.pages.dev` est l'adresse de test du site statique. Si Cloudflare en attribue
     une autre (nom déjà pris), mettre celle-là dans `CORS_ORIGINS` (le contrôle de l'étape 5
     l'affiche).
   - *Avancé* : temps d'inactivité avant arrêt = **0** (jamais arrêté).
   - *SSL* : cocher **Forcer HTTPS**.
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
| Secret | `VEGALIM_ADMIN_API_KEY` | Pour la purge mensuelle des comptes inactifs : en SSH, `venv/bin/python scripts/api_keys.py create <votre adresse>` (adresse listée dans `ADMIN_EMAILS`) |

Facultatif : `CLOUDFLARE_PAGES_PROJECT` (défaut `vegalim`), `VEGALIM_SITE_URL`
(défaut `https://recettes.sciencaroma.com`).

## 5. Premier déploiement

*Actions > Déployer le site > Run workflow*. La tâche :
1. récupère les photos (mises en cache pour les fois suivantes) ;
2. compile l'appli avec l'adresse de l'API ;
3. produit les 1 386 pages ;
4. crée le projet Pages au besoin et publie ;
5. contrôle `https://vegalim.pages.dev` (pages, photo, en-têtes).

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
   - lire la ligne `ratelimit.exceeded … xff=… peer=…` dans les journaux ;
   - si `xff` contient votre adresse en dernier, passer la variable à `1` et redémarrer le site.
3. Vérifier les en-têtes de l'API : `curl -sI https://<compte>.alwaysdata.net/healthz`
   doit montrer `strict-transport-security`.
4. Ajouter des sondes UptimeRobot : `https://<compte>.alwaysdata.net/healthz`
   et `https://recettes.sciencaroma.com/idees`.
5. Google Search Console : déclarer le sous-domaine (ou vérifier qu'il est couvert
   par une propriété « domaine » `sciencaroma.com`) et envoyer
   `https://recettes.sciencaroma.com/sitemap.xml`.
6. Sauvegardes : l'offre gratuite garde 3 jours. Prévoir une copie régulière
   hors d'alwaysdata (`pg_dump`).

## Limites connues

- Les **photos de membres acceptées** et les **recettes de la communauté**
  vivent sur l'API. Les pages statiques ne les reprennent pas tant que la
  régénération depuis les données en ligne n'est pas en place.
- L'offre gratuite d'alwaysdata **interdit l'usage lucratif**. Si VEGALIM gagne
  de l'argent un jour, l'API devra passer sur une offre payante ; le site statique
  ne change pas.
