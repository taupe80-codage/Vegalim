/**
 * HealthNotice — avertissement affiché en tête des pages qui touchent à la santé
 * (cycle, ménopause, FODMAP). Les textes de ces pages sont des repères
 * alimentaires généraux : ils ne doivent pas passer pour un avis médical.
 */
const EXTRA = {
  cycle: 'La nutrition adaptée aux phases du cycle repose sur peu d\'études : les suggestions de cette page sont des idées de menus, pas des recommandations médicales.',
  menopause: 'Les besoins de chacune dépendent de son état de santé et de ses traitements.',
  fodmap: 'Les seuils FODMAP indiqués viennent de publications qui citent l\'université Monash ; ils n\'ont pas été vérifiés dans l\'application Monash, et la tolérance varie d\'une personne à l\'autre. Le régime pauvre en FODMAP se suit avec un médecin ou un diététicien, sur une durée limitée, après un diagnostic.',
};

export default function HealthNotice({ topic }) {
  return (
    <div className="health-notice" role="note">
      <strong>Repères généraux, sans valeur médicale.</strong>{' '}
      Ils ne remplacent pas l'avis d'un médecin ou d'un diététicien, en particulier en cas de
      grossesse, de maladie, de traitement ou de trouble digestif.
      {EXTRA[topic] && <> {EXTRA[topic]}</>}
    </div>
  );
}
