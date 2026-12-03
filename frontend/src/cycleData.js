/**
 * cycleData — textes des quatre phases du cycle, partagés par CyclePage et
 * ProfilePage (une seule version à relire).
 */

// ── Données ───────────────────────────────────────────────────────────────────
// La nutrition « par phase du cycle » repose sur peu d'études : les textes
// décrivent la physiologie connue et proposent des idées de menus, sans effet
// promis. Les nutriments cités reprennent les allégations autorisées (UE 432/2012).
export const CYCLE_PHASES = [
  {
    id: 'menstrual', label: 'Menstruelle', range: 'J1 – J5', moon: '🌑', moonName: 'Nouvelle lune',
    title: 'Fer et plats réconfortants',
    desc: 'Les règles entraînent une perte de fer. Des plats chauds à base de légumineuses et de légumes verts, avec une source de vitamine C, aident à couvrir les apports en fer.',
    longDesc: [
      'La phase menstruelle ouvre le cycle : la baisse de la progestérone et des œstrogènes entraîne les règles.',
      'Les règles entraînent une perte de fer, plus ou moins importante selon les personnes. Le fer des végétaux est moins bien absorbé que celui de la viande : l\'associer à une source de vitamine C au même repas (agrumes, poivron, persil) augmente son absorption.',
      'Des règles abondantes, une fatigue inhabituelle ou des douleurs fortes justifient d\'en parler à un médecin.',
    ],
    symptoms: [
      { icon: '😴', label: 'Fatigue', detail: 'Fréquente pendant les règles' },
      { icon: '🌡', label: 'Douleurs', detail: 'Bas-ventre ou bas du dos' },
      { icon: '💧', label: 'Ballonnements', detail: 'Ventre gonflé, sensation de lourdeur' },
      { icon: '🌿', label: 'Sensibilité émotionnelle', detail: 'Variable selon les personnes' },
    ],
    avoid: ['Alcool', 'Aliments très salés', 'Sucres ajoutés en excès'],
    favor: ['Plats chauds et mijotés', 'Lentilles, pois chiches, haricots', 'Légumes verts à feuilles', 'Une source de vitamine C au même repas'],
    activity: 'Selon votre forme : marche, yoga doux, étirements. Écoutez votre fatigue.',
    needs: [
      { icon: '🩸', label: 'Fer', detail: 'Contribue à réduire la fatigue — lentilles, pois chiches, tofu, épinards' },
      { icon: '🍊', label: 'Vitamine C', detail: 'Augmente l\'absorption du fer — agrumes, poivron, persil' },
      { icon: '🧲', label: 'Magnésium', detail: 'Contribue à réduire la fatigue — noix, graines, chocolat noir' },
      { icon: '💪', label: 'Protéines', detail: 'Légumineuses, tofu, œufs' },
    ],
    ingredients: ['Lentilles corail', 'Épinards', 'Betterave', 'Chocolat noir 70%', 'Graines de lin', 'Orange', 'Persil', 'Quinoa'],
  },
  {
    id: 'follicular', label: 'Folliculaire', range: 'J6 – J14', moon: '🌒', moonName: 'Premier croissant',
    title: 'Repas légers et variés',
    desc: 'Après les règles, les œstrogènes remontent progressivement. Une bonne période pour varier crudités, légumineuses et céréales complètes.',
    longDesc: [
      'Les œstrogènes augmentent progressivement pendant que l\'ovaire prépare l\'ovulation, sous l\'effet de l\'hormone FSH.',
      'Beaucoup de personnes se sentent plus en forme pendant cette phase, mais le ressenti varie d\'une personne à l\'autre et d\'un cycle à l\'autre.',
      'Côté assiette, aucune règle particulière : c\'est l\'occasion de varier légumes crus et cuits, légumineuses et céréales complètes.',
    ],
    symptoms: [
      { icon: '⚡', label: 'Énergie', detail: 'Souvent en hausse, selon les personnes' },
      { icon: '💖', label: 'Moral', detail: 'Souvent plus stable qu\'en fin de cycle' },
      { icon: '💪', label: 'Forme physique', detail: 'Ressenti variable d\'un cycle à l\'autre' },
    ],
    avoid: ['Repas très gras ou très lourds', 'Sucres ajoutés en excès'],
    favor: ['Crudités et salades composées', 'Fermentés (miso, kimchi, tempeh)', 'Graines germées', 'Légumineuses et céréales complètes'],
    activity: 'Toutes vos activités habituelles, selon votre forme.',
    needs: [
      { icon: '💪', label: 'Protéines', detail: 'Contribuent au maintien de la masse musculaire — quinoa, tofu, pois chiches' },
      { icon: '🥦', label: 'Folates', detail: 'Contribuent à réduire la fatigue — légumes verts, légumineuses' },
      { icon: '🌾', label: 'Fibres', detail: 'Avoine, légumineuses, légumes' },
      { icon: '💧', label: 'Hydratation', detail: 'Eau, crudités riches en eau' },
    ],
    ingredients: ['Quinoa', 'Tofu', 'Pois chiches', 'Brocoli', 'Avocat', 'Concombre', 'Courgette', 'Avoine'],
  },
  {
    id: 'ovulatory', label: 'Ovulatoire', range: 'J15 – J17', moon: '🌕', moonName: 'Pleine lune',
    title: 'Couleurs et crudités',
    desc: 'Phase courte autour de l\'ovulation, avec un pic d\'œstrogènes et de LH. Côté assiette : fruits et légumes colorés, graines, crucifères.',
    longDesc: [
      'L\'ovulation libère un ovule : c\'est un pic d\'œstrogènes et de l\'hormone LH, sur quelques jours.',
      'Aucune donnée solide ne montre qu\'un aliment particulier soit utile pendant cette phase. Les suggestions sont des idées de menus variés, pas des recommandations médicales.',
      'Certaines personnes ressentent une brève douleur d\'un côté du bas-ventre au moment de l\'ovulation ; une douleur forte ou qui dure doit être signalée à un médecin.',
    ],
    symptoms: [
      { icon: '🌡', label: 'Température', detail: 'Hausse de 0,3 à 0,5 °C au réveil' },
      { icon: '💧', label: 'Glaire cervicale', detail: 'Plus abondante et plus fluide' },
      { icon: '🤕', label: 'Douleur d\'ovulation', detail: 'Possible douleur brève d\'un côté' },
    ],
    avoid: ['Alcool', 'Produits ultra-transformés'],
    favor: ['Crucifères (brocoli, chou-fleur, chou kale)', 'Fruits rouges et agrumes', 'Graines de courge et sésame', 'Légumes verts'],
    activity: 'Toutes vos activités habituelles, selon votre forme.',
    needs: [
      { icon: '🍋', label: 'Vitamine C', detail: 'Contribue à protéger les cellules contre le stress oxydatif — poivron, agrumes' },
      { icon: '⚡', label: 'Zinc', detail: 'Contribue à une fertilité et une reproduction normales — graines de courge, sésame, légumineuses' },
      { icon: '🫐', label: 'Vitamine E', detail: 'Contribue à protéger les cellules contre le stress oxydatif — graines, huiles végétales' },
      { icon: '🌾', label: 'Fibres', detail: 'Légumes, fruits, céréales complètes' },
    ],
    ingredients: ['Myrtilles', 'Grenade', 'Poivron rouge', 'Citron', 'Graines de courge', 'Sésame', 'Chou-fleur', 'Brocoli'],
  },
  {
    id: 'luteal', label: 'Lutéale', range: 'J18 – J28', moon: '🌗', moonName: 'Dernier quartier',
    title: 'Repas réguliers et rassasiants',
    desc: 'La progestérone domine ; l\'appétit et les envies de sucré augmentent souvent en fin de phase. Des repas réguliers à base de féculents complets, de légumineuses et de légumes aident à tenir entre les repas.',
    longDesc: [
      'Après l\'ovulation, le corps jaune sécrète de la progestérone. Sans grossesse, son taux chute en fin de phase, juste avant les règles.',
      'Beaucoup de personnes ont plus faim pendant cette phase, et certaines ressentent un syndrome prémenstruel : irritabilité, seins sensibles, ballonnements, fatigue.',
      'Des symptômes qui gênent la vie quotidienne justifient d\'en parler à un médecin : il existe des prises en charge.',
    ],
    symptoms: [
      { icon: '🍬', label: 'Fringales', detail: 'Envies de sucré plus fréquentes' },
      { icon: '😤', label: 'Irritabilité', detail: 'Fréquente en fin de phase' },
      { icon: '🤰', label: 'Ballonnements', detail: 'Transit souvent plus lent' },
      { icon: '🪞', label: 'Seins sensibles', detail: 'Tensions avant les règles' },
    ],
    avoid: ['Sucres ajoutés en excès', 'Alcool', 'Sel en excès'],
    favor: ['Patate douce, riz complet, avoine', 'Légumineuses', 'Banane, oléagineux', 'Chocolat noir, avec modération'],
    activity: 'Selon votre forme : marche, yoga, natation.',
    needs: [
      { icon: '🧲', label: 'Magnésium', detail: 'Contribue à réduire la fatigue — amandes, chocolat noir, céréales complètes' },
      { icon: '🧠', label: 'Vitamine B6', detail: 'Contribue à réguler l\'activité hormonale — banane, pois chiches, lentilles' },
      { icon: '🌿', label: 'Fibres', detail: 'Légumineuses, céréales complètes, légumes' },
      { icon: '🍠', label: 'Féculents complets', detail: 'Patate douce, riz complet, avoine' },
    ],
    ingredients: ['Patate douce', 'Riz complet', 'Banane', 'Amande', 'Chocolat noir', 'Avoine', 'Lentilles', 'Graines de chia'],
  },
];
