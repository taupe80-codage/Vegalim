/**
 * LegalPage — Mentions légales, politique de confidentialité, conditions d'utilisation.
 *
 * VERSION PROVISOIRE (2026-12-04) : rédigée à partir de ce que fait le code.
 * Les passages <Todo> attendent les décisions du porteur du projet (statut de
 * l'éditeur, hébergeur, contact, âge minimal) ; le tout est à faire relire par
 * un juriste avant la mise en ligne. Toute modification des conditions doit
 * changer TERMS_VERSION (backend/core/legal.py) ; la licence des contributions,
 * CONTRIBUTION_LICENSE_VERSION.
 *
 * Les durées de conservation reprennent backend/services/retention.py.
 */
import { Link, useRouter } from '../Router';

const UPDATED = '4 décembre 2026';

function Todo({ children }) {
  return <mark className="legal-todo">[À compléter : {children}]</mark>;
}

const TABS = [
  { path: '/mentions-legales', label: 'Mentions légales' },
  { path: '/confidentialite',  label: 'Confidentialité' },
  { path: '/conditions',       label: 'Conditions d\'utilisation' },
];

function Mentions() {
  return (
    <>
      <h1>Mentions légales</h1>
      <h2>Éditeur du site</h2>
      <p>
        <Todo>nom et prénom ou dénomination sociale, adresse, numéro de téléphone, adresse e-mail ; numéro
        d'immatriculation (SIREN) si l'activité est déclarée. Un éditeur non professionnel peut ne donner que
        les coordonnées de son hébergeur, à condition de lui avoir communiqué son identité.</Todo>
      </p>
      <h2>Directeur de la publication</h2>
      <p><Todo>nom de la personne responsable des contenus publiés.</Todo></p>
      <h2>Hébergement</h2>
      <p><Todo>nom, adresse et téléphone de l'hébergeur ; pays où sont stockées les données.</Todo></p>
      <h2>Contact</h2>
      <p><Todo>adresse e-mail de contact, utilisée aussi pour les signalements et les demandes sur les données personnelles.</Todo></p>
      <h2>Sources des données</h2>
      <p>
        Les sources des valeurs nutritionnelles, des prix, de l'empreinte carbone et des photos, et leurs
        licences, sont listées sur la page <Link to="/credits">Crédits et sources</Link>.
      </p>
    </>
  );
}

const RETENTION = [
  ['Compte : adresse e-mail, mot de passe (haché, jamais lisible), prénom facultatif', 'Exécution des conditions d\'utilisation', 'Jusqu\'à la suppression du compte'],
  ['Préférences : régime, budget, nombre de portions, ingrédients aimés ou évités', 'Exécution des conditions d\'utilisation', 'Jusqu\'à la suppression du compte'],
  ['Objectif nutritionnel (donnée de santé), chiffré', 'Votre consentement explicite (RGPD art. 9-2-a)', 'Jusqu\'au retrait du consentement, qui l\'efface aussitôt'],
  ['Recettes consultées (pour personnaliser les suggestions)', 'Intérêt légitime : vous proposer des recettes qui vous ressemblent', '180 jours'],
  ['Recettes aimées ou écartées', 'Exécution des conditions d\'utilisation', 'Jusqu\'à la suppression du compte'],
  ['Recettes et photos proposées, avis, corrections d\'ingrédients', 'Exécution des conditions d\'utilisation', 'Jusqu\'à leur retrait ou la suppression du compte (voir plus bas)'],
  ['Notifications dans l\'application', 'Exécution des conditions d\'utilisation', '90 jours'],
  ['Version des conditions acceptées et date', 'Obligation de pouvoir prouver votre accord', 'Jusqu\'à la suppression du compte'],
  ['Journaux techniques (dont l\'adresse IP)', 'Intérêt légitime : sécurité, lutte contre les abus', 'Volume limité, effacés par rotation'],
  ['Sauvegardes de la base', 'Intérêt légitime : reprise après incident', '30 jours'],
];

function Privacy() {
  return (
    <>
      <h1>Politique de confidentialité</h1>
      <p>
        Responsable du traitement : <Todo>identité de l'éditeur, comme dans les mentions légales</Todo>.
        Contact pour vos données : <Todo>adresse e-mail</Todo>.
      </p>

      <h2>Ce que nous gardons, pourquoi et combien de temps</h2>
      <div className="legal-table-wrap">
        <table className="legal-table">
          <thead><tr><th>Données</th><th>Base légale</th><th>Durée</th></tr></thead>
          <tbody>
            {RETENTION.map(([d, b, t]) => <tr key={d}><td>{d}</td><td>{b}</td><td>{t}</td></tr>)}
          </tbody>
        </table>
      </div>
      <p>
        Quand vous supprimez votre compte, nous effaçons le compte, le profil, l'historique, les notifications,
        les recettes que vous avez proposées et vos avis. Les photos de plats déjà publiées restent affichées
        sous votre pseudo, sans lien avec votre adresse e-mail (vous pouvez demander leur retrait). Les
        corrections d'ingrédients acceptées restent dans la base, sans lien avec vous. Les sauvegardes
        disparaissent au bout de 30 jours.
      </p>

      <h2>Données de santé</h2>
      <p>
        L'objectif nutritionnel (par exemple « moins de sucres rapides » ou « plus de fer ») peut révéler un état
        de santé. Il n'est enregistré qu'après votre consentement explicite, donné dans Mon profil, et il est
        chiffré. Décocher la case efface l'objectif. Refuser ne vous prive d'aucune autre fonction.
      </p>
      <p>
        La phase du cycle et le mode ménopause ne quittent jamais votre navigateur : ils ne sont pas envoyés à
        nos serveurs. Ils s'effacent à la fermeture de l'onglet, sauf si vous cochez « Mémoriser sur cet
        appareil ». Le bouton « Effacer ces données » les supprime.
      </p>

      <h2>Ce que garde votre navigateur</h2>
      <p>
        Le site n'utilise ni cookie publicitaire, ni outil de mesure d'audience, ni service tiers qui vous
        suivrait. Il range dans votre navigateur (stockage local) ce qui est nécessaire à son fonctionnement :
        votre jeton de connexion, le thème clair ou sombre, vos favoris, vos réglages de planning et de frigo, et
        les données de cycle décrites plus haut. Ces informations ne servent qu'au service que vous demandez ;
        elles sont dispensées de consentement (article 82 de la loi Informatique et Libertés). Les polices de
        caractères sont servies par le site lui-même.
      </p>

      <h2>Qui reçoit vos données</h2>
      <p>
        Personne ne les achète et elles ne servent à aucune publicité. Nos prestataires techniques y ont accès
        pour faire fonctionner le service : <Todo>hébergeur (pays), prestataire d'envoi d'e-mails</Todo>.
        Votre pseudo et vos contributions publiées sont visibles de tous.
      </p>

      <h2>Vos droits</h2>
      <ul>
        <li>Accès et portabilité : « Télécharger mes données » dans Mon profil (fichier JSON).</li>
        <li>Effacement : « Supprimer mon compte » dans Mon profil.</li>
        <li>Rectification : Mon profil, ou « Mes recettes » pour vos contributions.</li>
        <li>Retrait du consentement aux données de santé : la case dans Mon profil.</li>
        <li>Opposition, limitation, toute autre question : <Todo>adresse e-mail de contact</Todo>.</li>
      </ul>
      <p>
        Vous pouvez aussi adresser une réclamation à la CNIL (cnil.fr).
      </p>

      <h2>Sécurité</h2>
      <p>
        Connexions chiffrées (HTTPS), mots de passe hachés (bcrypt), données de santé chiffrées dans la base,
        nombre de tentatives limité. Aucun système n'est infaillible : en cas de fuite qui vous concerne, nous
        vous préviendrons comme la loi l'exige.
      </p>
      <p className="legal-updated">Dernière mise à jour : {UPDATED}.</p>
    </>
  );
}

function Terms() {
  return (
    <>
      <h1>Conditions d'utilisation</h1>
      <p>
        Ces conditions s'appliquent à l'utilisation du site, avec ou sans compte. Créer un compte suppose de les
        accepter ; la version acceptée et sa date sont enregistrées. Si elles changent, nous vous le dirons et
        vous demanderons de les accepter à nouveau.
      </p>

      <h2>Le service</h2>
      <p>
        Un catalogue de recettes végétariennes et véganes, avec planning, liste de courses, suggestions selon
        votre frigo, informations nutritionnelles, estimations de prix et d'empreinte carbone. Le service est
        gratuit aujourd'hui ; si des fonctions payantes apparaissent, elles feront l'objet de conditions de
        vente séparées et rien ne vous sera facturé sans votre accord. <Todo>âge minimal pour créer un compte</Todo>
      </p>

      <h2>Informations nutritionnelles et santé</h2>
      <p>
        Les valeurs nutritionnelles sont calculées à partir des ingrédients de chaque recette et de bases publiques
        (CIQUAL de l'Anses, entre autres) : ce sont des estimations, qui varient selon les produits, les quantités
        et la cuisson, et qui peuvent comporter des erreurs. Les pages sur le cycle, la ménopause, le régime pauvre
        en FODMAP et les objectifs nutritionnels donnent des repères généraux. <strong>Aucune information du site ne
        remplace l'avis d'un médecin ou d'un diététicien</strong>, en particulier en cas de maladie (dont le diabète),
        de grossesse, de traitement ou de trouble digestif.
      </p>

      <h2>Allergies et régimes</h2>
      <p>
        Les filtres « sans gluten », « sans fruits à coque » et les autres filtres d'allergènes se fondent sur la
        liste des ingrédients de la recette. Ils ne garantissent pas l'absence de traces, ni la composition des
        produits que vous achetez : lisez toujours les étiquettes. La mention « végan » d'une variante n'est pas
        donnée quand elle n'est pas fiable.
      </p>

      <h2>Prix et empreinte carbone</h2>
      <p>
        Les prix sont des estimations tirées de relevés publics (Open Food Facts) et de prix moyens ; ils varient
        selon le magasin et la saison. L'empreinte carbone est estimée avec les facteurs de la base Agribalyse de
        l'Ademe ; elle sert à comparer des recettes entre elles, pas à certifier un impact.
      </p>

      <h2>Vos contributions</h2>
      <p>
        En proposant une recette ou une photo, vous certifiez en être l'auteur et, si une personne est reconnaissable
        sur une photo, avoir son accord. Vous accordez à l'éditeur du site une licence gratuite et non exclusive,
        pour le monde entier, pour la publier sous votre pseudo après relecture, la mettre en forme, la corriger,
        en calculer la nutrition et la montrer dans l'application et ses pages publiques, tant qu'elle est en
        ligne. Vous restez propriétaire de vos contenus et pouvez les retirer depuis « Mes recettes ». Une photo
        publiée reste en ligne si vous supprimez votre compte ; vous pouvez demander son retrait par le contact
        du site.
      </p>
      <p>
        Sont refusés : les contenus copiés sans autorisation, les recettes non végétariennes, les contenus
        illicites, injurieux ou publicitaires, et les données personnelles de tiers.
      </p>

      <h2>Les avis</h2>
      <p>
        Les avis sont publiés dès leur envoi, sans contrôle préalable : nous ne vérifions pas que leur auteur a
        réalisé la recette (la case « J'ai réalisé cette recette » est déclarative). Un avis signalé trois fois
        est masqué automatiquement, puis examiné par la modération, qui peut le rétablir. Par défaut, les avis
        jugés utiles par le plus de lecteurs viennent en premier, puis les plus récents ; vous pouvez aussi les
        trier par date ou par note. Leur date est indiquée. Chacun peut modifier ou supprimer son propre avis,
        et l'auteur d'une recette peut y répondre.
      </p>

      <h2>Signaler un contenu</h2>
      <p>
        Chaque avis peut être signalé avec le bouton prévu. Pour une recette, une photo ou tout autre contenu,
        écrivez à <Todo>adresse e-mail de contact</Todo> en indiquant la page et la raison. Nous examinons chaque
        signalement, prévenons l'auteur du contenu retiré et lui en donnons la raison.
      </p>

      <h2>Responsabilité</h2>
      <p>
        Nous faisons notre possible pour que les informations soient exactes et le service disponible, sans
        pouvoir le garantir. Vous êtes responsable de l'usage que vous faites des recettes et des informations,
        et de vos contributions.
      </p>

      <h2>Droit applicable</h2>
      <p>
        Ces conditions relèvent du droit français. En cas de litige, vous pouvez recourir gratuitement à un
        médiateur de la consommation : <Todo>médiateur, si l'activité devient commerciale</Todo>.
      </p>
      <p className="legal-updated">Dernière mise à jour : {UPDATED}.</p>
    </>
  );
}

export default function LegalPage() {
  const { location } = useRouter();
  const current = TABS.find(t => t.path === location) || TABS[0];
  return (
    <div className="legal-page">
      <p className="legal-draft" role="note">
        Version provisoire, en cours de relecture juridique : les passages surlignés restent à compléter.
      </p>
      <nav className="legal-tabs" aria-label="Pages légales">
        {TABS.map(t => (
          <Link key={t.path} to={t.path} className={`legal-tab${t.path === current.path ? ' legal-tab--active' : ''}`}
            aria-current={t.path === current.path ? 'page' : undefined}>
            {t.label}
          </Link>
        ))}
      </nav>
      <article className="legal-body">
        {current.path === '/mentions-legales' && <Mentions />}
        {current.path === '/confidentialite' && <Privacy />}
        {current.path === '/conditions' && <Terms />}
      </article>
    </div>
  );
}
