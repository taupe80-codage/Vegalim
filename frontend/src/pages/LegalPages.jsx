/**
 * LegalPages.jsx — Mentions légales, politique de confidentialité, conditions d'utilisation.
 *
 * Rédigées le 2026-11-27 sur le modèle de Sciencaroma (même éditeur), d'après
 * ce que le code enregistre réellement. Les informations qui changent avec
 * l'hébergement sont dans ../legal.js.
 */
import { Link } from '../Router';
import {
  AGE_MINIMUM, CONTACT, DATE_MAJ, EDITEUR, HEBERGEURS, INACTIVITE_ANS, SITE, SITE_URL, SOUS_TRAITANTS, JOURNAUX_JOURS,
} from '../legal';

function Page({ title, children }) {
  return (
    <article className="legal-page">
      <h1>{title}</h1>
      {children}
      <p className="legal-maj">Dernière mise à jour : {DATE_MAJ}.</p>
      <nav className="legal-nav" aria-label="Pages légales">
        <Link to="/mentions-legales">Mentions légales</Link>
        {' · '}
        <Link to="/confidentialite">Confidentialité</Link>
        {' · '}
        <Link to="/conditions">Conditions d'utilisation</Link>
      </nav>
    </article>
  );
}

const Mail = () => <a href={`mailto:${CONTACT}`}>{CONTACT}</a>;

// ── Mentions légales ──────────────────────────────────────────────────────────

export function MentionsLegalesPage() {
  return (
    <Page title="Mentions légales">
      <p>Conformément à la loi n° 2004-575 du 21 juin 2004 pour la confiance dans l'économie numérique (LCEN).</p>

      <h2>Éditeur</h2>
      <p>
        {SITE} ({SITE_URL}) est édité par {EDITEUR.nom}, {EDITEUR.statut.toLowerCase()},
        {' '}{EDITEUR.adresse}.<br />
        {EDITEUR.siret && <>SIRET : {EDITEUR.siret}.<br /></>}
        {EDITEUR.tva && <>TVA intracommunautaire : {EDITEUR.tva}.<br /></>}
        Directeur de la publication : {EDITEUR.nom}.<br />
        Contact : <Mail />.
      </p>

      <h2>Hébergement</h2>
      <ul>
        {HEBERGEURS.map(h => (
          <li key={h.nom}><strong>{h.role}</strong> : {h.nom}, {h.adresse} — <a href={h.url}>{h.url.replace('https://', '')}</a></li>
        ))}
      </ul>

      <h2>Nature du service</h2>
      <p>
        {SITE} propose des recettes végétariennes, des menus, des listes de courses et des
        informations nutritionnelles. La recherche et les fiches sont gratuites ; certaines fonctions
        demandent un compte, gratuit ou Premium (voir les <Link to="/conditions">conditions d'utilisation</Link>). <strong>Ces informations sont indicatives</strong> : elles ne
        constituent pas un avis médical ou diététique et ne remplacent pas une consultation. Les modes
        « diabète », « FODMAP » ou « cycle » aident à choisir des recettes ; ils ne prescrivent rien. En
        cas d'allergie, vérifiez toujours l'étiquette des produits.
      </p>

      <h2>Sources des données nutritionnelles</h2>
      <ul>
        <li>Table de composition nutritionnelle des aliments Ciqual, Anses (licence ouverte Etalab 2.0).</li>
        <li>Fichier canadien sur les éléments nutritifs, Santé Canada (licence du gouvernement ouvert – Canada).</li>
        <li>FoodData Central, ministère de l'Agriculture des États-Unis (USDA, domaine public).</li>
        <li>AGRIBALYSE 3.2, ADEME (licence ouverte Etalab 2.0), pour l'empreinte carbone.</li>
        <li>Open Food Facts et Open Prices (Open Database License), pour les prix indicatifs : les prix qui en dérivent restent sous cette licence.</li>
      </ul>
      <p>Le détail, avec les liens vers chaque licence, est sur la page <Link to="/credits">Crédits et sources</Link>.</p>
      <p>Les valeurs des recettes sont calculées par {SITE} à partir de ces tables ; les organismes cités n'en sont pas responsables.</p>

      <h2>Propriété intellectuelle</h2>
      <p>
        Les textes, la structure et les calculs du site appartiennent à {EDITEUR.nom}, sauf mention contraire.
        Les photographies sous licence libre sont créditées sur la page <Link to="/credits">Crédits photos</Link>.
        Les recettes, photos et avis publiés par les membres restent leur propriété ; ils accordent à {SITE}
        le droit de les publier dans les conditions décrites dans les <Link to="/conditions">conditions d'utilisation</Link>.
      </p>
    </Page>
  );
}

// ── Politique de confidentialité ─────────────────────────────────────────────

export function ConfidentialitePage() {
  return (
    <Page title="Politique de confidentialité">
      <p>
        Consulter les recettes ne demande aucun compte et ne laisse aucune donnée personnelle sur nos
        serveurs. Créer un compte implique de conserver votre adresse e-mail et ce que vous enregistrez.
        Cette page décrit ce qui est collecté, pourquoi, combien de temps, et comment exercer vos droits.
      </p>

      <h2>1. Qui traite vos données</h2>
      <p>Le responsable du traitement est {EDITEUR.nom}, éditeur de {SITE} ({EDITEUR.adresse}). Contact : <Mail />.</p>

      <h2>2. Sans compte</h2>
      <p>
        Vos réglages restent dans le stockage local de votre navigateur : thème, filtres, contenu du frigo,
        menus, budget et liste de courses de la semaine, sexe et signe astrologique choisis dans le profil,
        profil et journal de la page Nutrition, brouillon d'une recette que vous proposez. <strong>Rien de cela n'est envoyé à nos serveurs</strong> (sauf
        la recette, quand vous l'envoyez). Vous
        l'effacez en vidant les données du site dans votre navigateur.
      </p>
      <p>
        Les informations de la page Cycle (phase, date de début, ménopause) sont des données de santé :
        par défaut, le navigateur les oublie quand vous fermez l'onglet. Elles ne restent sur l'appareil
        que si vous cochez « Mémoriser sur cet appareil » dans votre profil, où un bouton les efface.
        Pour afficher les recettes adaptées, la phase choisie (ou « ménopause ») est envoyée au serveur
        dans le corps de la requête. La page Cycle étant réservée au compte Premium, la requête porte
        votre jeton de connexion, qui sert seulement à vérifier cet accès : la phase n'est pas associée
        à votre compte, elle sert au calcul puis est oubliée.
        Elle n'est ni enregistrée en base ni inscrite dans les journaux, qui ne gardent que l'adresse
        de la page appelée.
      </p>
      <p>
        Pour limiter les abus, l'adresse IP de chaque requête est gardée en mémoire par le serveur une
        heure au plus, puis oubliée. Le journal d'accès du serveur (adresse IP, date, page demandée),
        tenu par notre hébergeur alwaysdata pour la sécurité et le diagnostic, est effacé après
        {JOURNAUX_JOURS} jours ; nos journaux applicatifs ne contiennent pas votre adresse e-mail,
        seulement un pseudonyme. Cloudflare, qui sert les pages du site, garde ses propres journaux
        techniques selon ses durées.
      </p>

      <h2>3. Si vous créez un compte</h2>
      <ul>
        <li><strong>Identification</strong> : adresse e-mail, mot de passe (jamais stocké en clair : seule une empreinte argon2id est gardée), dates de création, de confirmation de l'adresse et de dernière connexion. Le prénom saisi à l'inscription n'est pas enregistré en base.</li>
        <li><strong>Profil</strong> : régime, budget, nombre de convives, ingrédients aimés ou évités.</li>
        <li><strong>Personnalisation</strong> : recettes aimées, écartées ou consultées, pour adapter les suggestions ; versions de recettes que vous avez modifiées et enregistrées.</li>
        <li><strong>Contributions</strong> : recettes et photos proposées, avis et notes, réponses, signalements, corrections d'ingrédients (avec leur source), prix proposés pour la liste de courses. Elles sont publiées sous le pseudo que vous choisissez, jamais sous votre adresse.</li>
        <li><strong>Notifications et e-mails</strong> de suivi de vos contributions, désactivables.</li>
      </ul>
      <p>
        Base légale : l'exécution du service que vous demandez en créant un compte ; notre intérêt légitime
        pour la sécurité et la lutte contre les abus (anti-robot à l'inscription, limitation des requêtes) ;
        votre consentement pour les données de santé (section 4).
      </p>

      <h2>4. Données de santé</h2>
      <p>
        Votre <strong>objectif nutritionnel</strong> (par exemple « diabète ») et vos <strong>allergies</strong>,
        si vous les enregistrez dans votre profil, sont des données de santé au sens de l'article 9 du RGPD.
        Elles ne sont enregistrées qu'avec votre <strong>consentement explicite</strong>, donné par une case
        à cocher distincte dans votre profil. Elles sont <strong>chiffrées</strong> en base et ne servent qu'à
        choisir les recettes qui vous conviennent. Décocher la case retire votre consentement et
        <strong> efface immédiatement</strong> ces données.
      </p>
      <p>Les informations de la page Cycle restent sur votre appareil ; seule la phase choisie transite par le serveur, sans y être conservée (section 2).</p>

      <h2>5. Destinataires, sous-traitants et transferts hors Union européenne</h2>
      <p>Vos données ne sont ni vendues, ni louées, ni transmises à des fins commerciales. Elles sont traitées par :</p>
      <table className="legal-table">
        <thead><tr><th>Prestataire</th><th>Rôle</th><th>Localisation</th></tr></thead>
        <tbody>
          {SOUS_TRAITANTS.map(s => <tr key={s.nom}><td>{s.nom}</td><td>{s.role}</td><td>{s.lieu}</td></tr>)}
        </tbody>
      </table>
      <p>
        Les transferts vers les États-Unis sont encadrés par les clauses contractuelles types de la
        Commission européenne et, le cas échéant, par la certification de ces prestataires au Data Privacy
        Framework. Le widget anti-robot Turnstile, affiché seulement sur le formulaire d'inscription, traite
        des données techniques de votre navigateur (dont l'adresse IP) pour distinguer un humain d'un robot.
      </p>
      <p>
        Ce que vous publiez (recette, photo, avis) est visible de tous, sous votre pseudo. Les personnes
        chargées de la modération voient les contributions en attente, avec l'adresse de leur auteur.
      </p>

      <h2>6. Durées de conservation</h2>
      <ul>
        <li>Compte : tant que vous l'utilisez. <strong>Sans connexion pendant {INACTIVITE_ANS} ans</strong>, un e-mail vous prévient, puis le compte est supprimé 30 jours plus tard s'il n'a toujours pas servi.</li>
        <li>Recettes consultées : 180 jours. Les recettes que vous avez aimées ou écartées restent tant que le compte existe, puisqu'elles règlent vos suggestions.</li>
        <li>Notifications : 90 jours. Compteurs de requêtes des clés d'API : 2 jours.</li>
        <li>Signalements de contenus : un an après la décision de la modération, puis effacés.</li>
        <li>Sauvegardes chiffrées de la base : 90 jours, puis effacées. Un compte supprimé disparaît donc des sauvegardes au plus tard 90 jours après.</li>
        <li>Version des conditions d'utilisation acceptée à l'inscription, et date : tant que le compte existe.</li>
        <li>Lien de confirmation de l'adresse : 48 heures. Lien de réinitialisation du mot de passe : 30 minutes. Chacun ne sert qu'une fois.</li>
        <li>À la suppression du compte : profil, données de santé, historique, versions modifiées, avis, notifications, recettes proposées et photos non publiées sont effacés. <strong>Les photos déjà publiées restent en ligne sous leur pseudo</strong>, les corrections d'ingrédients et les prix acceptés restent intégrés aux fiches, sans lien avec votre adresse, et vos signalements sont gardés sans votre adresse jusqu'à la fin de leur durée.</li>
      </ul>

      <h2>7. Cookies et stockage local</h2>
      <p>
        {SITE} ne dépose <strong>aucun cookie de mesure d'audience ni de publicité</strong> et n'utilise aucun
        outil de suivi. Le navigateur garde seulement, dans son stockage local, votre jeton de connexion et
        vos réglages (section 2) : strictement nécessaires au service, ils ne demandent pas de consentement
        préalable.
      </p>

      <h2>8. Vos droits</h2>
      <p>
        Vous disposez des droits d'accès, de rectification, d'effacement, de limitation, de portabilité et
        d'opposition, ainsi que du droit de retirer votre consentement à tout moment. Depuis votre
        <Link to="/profil"> profil</Link>, vous pouvez <strong>télécharger vos données</strong> et
        <strong> supprimer votre compte</strong> (suppression immédiate et définitive). Pour le reste,
        écrivez à <Mail /> : réponse sous un mois.
      </p>
      <p>
        Si vous estimez que vos droits ne sont pas respectés, vous pouvez saisir la Commission nationale de
        l'informatique et des libertés (CNIL), 3 place de Fontenoy, TSA 80715, 75334 Paris Cedex 07 —{' '}
        <a href="https://www.cnil.fr">cnil.fr</a>.
      </p>

      <h2>9. Âge minimum</h2>
      <p>
        Le compte est réservé aux personnes de <strong>{AGE_MINIMUM} ans et plus</strong>, âge du consentement
        au traitement des données en France (loi Informatique et Libertés, art. 45). La consultation sans
        compte est ouverte à tous.
      </p>

      <h2>10. Sécurité</h2>
      <p>
        Connexions chiffrées (HTTPS), mots de passe protégés par argon2id, données de santé chiffrées en base,
        adresse confirmée par e-mail avant toute publication, anti-robot à l'inscription, limitation des
        tentatives, sauvegardes de la base.
      </p>

      <h2>11. Modifications</h2>
      <p>Cette politique peut évoluer avec le service. La date de mise à jour figure en bas de page ; en cas de changement important, les membres sont prévenus par e-mail.</p>
    </Page>
  );
}

// ── Conditions d'utilisation ─────────────────────────────────────────────────

export function ConditionsPage() {
  return (
    <Page title="Conditions d'utilisation">
      <h2>1. Objet</h2>
      <p>
        {SITE} est un service de recettes végétariennes, de menus et d'informations nutritionnelles,
        édité par {EDITEUR.nom} (voir les <Link to="/mentions-legales">mentions légales</Link>). Utiliser le
        site vaut acceptation des présentes conditions.
      </p>

      <h2>2. Formules</h2>
      <ul>
        <li>
          <strong>Sans compte</strong> : la recherche, les fiches recettes et les fiches ingrédients sont
          ouvertes à tous, gratuitement.
        </li>
        <li>
          <strong>Compte gratuit</strong> : il ajoute le profil, les favoris, Mon frigo, les avis et les
          propositions de recettes et de photos.
        </li>
        <li>
          <strong>Premium</strong> : il ajoute les autres fonctions (planning des repas, liste de courses,
          mode cuisine, suivi nutritionnel, modes cycle, FODMAP et « Sur place », versions modifiées des
          recettes, entre autres). Le détail de chaque formule est sur la page <Link to="/premium">Formules</Link>.
        </li>
      </ul>
      <p>
        Le Premium n'est pas encore en vente. En attendant, {SITE} peut l'accorder gratuitement, par exemple
        pour un essai ou aux personnes qui modèrent le site, et le retirer ensuite. Quand il sera en vente, le
        prix, la durée, le paiement et le droit de rétractation figureront dans des conditions générales de
        vente, présentées avant tout paiement.
      </p>
      <p>
        Le contenu des formules peut évoluer avec le service. Si une fonction passe d'une formule à une autre,
        ce que vous avez enregistré (profil, favoris, versions de recettes, contributions) reste dans votre compte et
        reste téléchargeable depuis votre profil.
      </p>

      <h2>3. Compte</h2>
      <ul>
        <li>Le compte est réservé aux personnes de {AGE_MINIMUM} ans et plus. Une personne, un compte.</li>
        <li>L'adresse e-mail doit être la vôtre : elle est confirmée par un lien avant de pouvoir publier quoi que ce soit.</li>
        <li>Vous êtes responsable de la confidentialité de votre mot de passe.</li>
        <li>Vous pouvez supprimer votre compte à tout moment depuis votre profil.</li>
      </ul>

      <h2>4. Ce que vous publiez</h2>
      <ul>
        <li>Vous publiez sous un pseudo. Il ne doit pas usurper l'identité d'une personne ni de {SITE}.</li>
        <li>Vous garantissez que les photos sont les vôtres et que les recettes, avis et corrections sont de vous et n'enfreignent les droits de personne.</li>
        <li>
          Vous accordez gratuitement à {SITE} le droit de reproduire, d'adapter (recadrage, calcul des valeurs
          nutritionnelles, mise en forme) et de diffuser vos contributions sur le site et ses pages publiques,
          pour la durée de leur publication. Les <strong>photos publiées restent en ligne sous votre pseudo</strong>
          après la suppression de votre compte ; vous pouvez demander leur retrait à <Mail />.
        </li>
        <li>Sont interdits : contenus illicites, injurieux ou discriminatoires, publicité, données personnelles d'autrui, informations de santé présentées comme des conseils médicaux.</li>
      </ul>

      <h2>5. Modération</h2>
      <p>
        Les recettes, photos et corrections sont relues avant publication. Chaque avis a un bouton
        « Signaler », et chaque fiche recette un lien « Signaler cette recette ou sa photo » (compte
        nécessaire ; sans compte, écrivez à <Mail />). Vous recevez un accusé de réception puis la
        décision, avec sa raison, dans vos notifications. L'auteur d'un contenu retiré est prévenu,
        avec la raison, et peut y répondre à la même adresse.
        {SITE} peut refuser, retirer ou masquer une contribution qui ne respecte pas ces conditions, et
        suspendre un compte en cas d'abus répétés.
      </p>

      <h2>6. Informations nutritionnelles et santé</h2>
      <p>
        Les valeurs nutritionnelles, prix et empreintes carbone sont des estimations calculées à partir de
        tables publiques ; elles peuvent comporter des erreurs. {SITE} ne remplace ni un médecin ni un
        diététicien. En cas d'allergie ou de régime médical, vérifiez les étiquettes et demandez conseil à un
        professionnel de santé.
      </p>

      <h2>7. Responsabilité et disponibilité</h2>
      <p>
        Le service est fourni sans garantie de disponibilité permanente. {SITE} ne saurait être
        tenu responsable d'un usage des informations publiées contraire à ces conditions.
      </p>

      <h2>8. Données personnelles</h2>
      <p>Voir la <Link to="/confidentialite">politique de confidentialité</Link>.</p>

      <h2>9. Droit applicable</h2>
      <p>Ces conditions sont soumises au droit français. Pour toute question : <Mail />.</p>
    </Page>
  );
}
