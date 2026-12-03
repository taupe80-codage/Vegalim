import { useState, useEffect, useMemo } from 'react';
import { cycle as cycleApi, recipes as recipesApi } from '../api';
import RecipeCard, { computeAlimScore } from '../components/RecipeCard';
import { useFilterState, FiltersBlock, localFilterRecipes } from '../components/RecipeFiltersShared';
import HealthNotice from '../components/HealthNotice';
import { CYCLE_PHASES } from '../cycleData';
import { getHealth, setHealth, HEALTH_KEYS } from '../healthStore';

const CYCLE_KEY      = HEALTH_KEYS.cyclePhase;
const MENOPAUSE_KEY  = HEALTH_KEYS.menopause;

// ── Données ménopause ─────────────────────────────────────────────────────────
const MENO_COLOR     = '#c97eb8';
const MENO_COLOR_DIM = 'rgba(201,126,184,0.12)';

// Textes santé : repères généraux, sans effet thérapeutique affirmé. Les phrases
// sur un nutriment reprennent la formulation des allégations autorisées par le
// règlement (UE) 432/2012 ; aucune n'est rattachée à un aliment ou à une recette
// précise. Pas de plantes, pas de compléments dosés, pas de promesse sur un
// symptôme : ces sujets relèvent d'un médecin.
const MENO_NEEDS = [
  { icon: '🦴', label: 'Calcium',          detail: 'Nécessaire au maintien d\'une ossature normale — fromages, yaourts, tofu au calcium, boissons végétales enrichies, amandes, chou kale', priority: true },
  { icon: '☀️', label: 'Vitamine D',        detail: 'Contribue à l\'absorption du calcium et au maintien d\'une ossature normale — soleil, œufs, aliments enrichis. Une supplémentation se décide avec un médecin.', priority: true },
  { icon: '💪', label: 'Protéines',         detail: 'Contribuent au maintien de la masse musculaire et d\'une ossature normale — légumineuses, tofu, tempeh, œufs, fromage blanc', priority: true },
  { icon: '🌱', label: 'Oméga-3 (ALA)',     detail: 'L\'acide alpha-linolénique contribue au maintien d\'une cholestérolémie normale — graines de lin, chia, noix, huile de colza', priority: true },
  { icon: '🧲', label: 'Magnésium',        detail: 'Contribue à réduire la fatigue et au fonctionnement normal du système nerveux — noix, graines, céréales complètes, chocolat noir', priority: false },
  { icon: '🥬', label: 'Vitamine K',       detail: 'Contribue au maintien d\'une ossature normale — légumes verts à feuilles, chou kale, brocoli', priority: false },
  { icon: '🧬', label: 'Vitamine B12',     detail: 'Contribue à réduire la fatigue ; à surveiller en alimentation végétarienne — œufs, laitages, aliments enrichis', priority: false },
  { icon: '🌿', label: 'Fibres',           detail: 'Les repères de santé publique conseillent d\'en manger davantage — légumineuses, céréales complètes, légumes, fruits', priority: false },
  { icon: '🍊', label: 'Vitamines C et E', detail: 'Contribuent à protéger les cellules contre le stress oxydatif — agrumes, poivron, noix, huiles végétales', priority: false },
];

const MENO_FAVOR = [
  'Légumineuses plusieurs fois par semaine',
  'Soja : tofu, tempeh, edamame',
  'Graines de lin moulues, chia, noix',
  'Laitages ou boissons végétales enrichies en calcium',
  'Légumes verts et crucifères (brocoli, chou kale)',
  'Fruits frais variés',
  'Céréales complètes et avoine',
  'Huiles d\'olive et de colza',
];

// Repères du Programme national nutrition santé (mangerbouger.fr), valables pour tous.
const MENO_AVOID = [
  'Alcool',
  'Sel',
  'Sucres ajoutés et boissons sucrées',
  'Produits ultra-transformés',
  'Graisses saturées (beurre, fritures)',
];

const MENO_ACTIVITY = 'Les repères de santé publique conseillent au moins 30 minutes d\'activité physique modérée par jour (marche rapide, vélo, natation) et du renforcement musculaire deux fois par semaine. Demandez conseil à votre médecin avant de reprendre une activité intense.';

const MENO_INGREDIENTS = [
  'Graines de lin', 'Edamame', 'Tofu soyeux', 'Graines de chia', 'Graines de chanvre',
  'Amandes', 'Graines de courge', 'Kale', 'Brocoli', 'Avoine',
  'Myrtilles', 'Grenade', 'Avocat', 'Noix', 'Tempeh',
];

const MENO_TIPS = [
  {
    icon: '💧', title: 'Hydratation',
    content: 'Buvez régulièrement dans la journée, de l\'eau de préférence. Les tisanes, les bouillons et les soupes comptent aussi.',
  },
  {
    icon: '🍽️', title: 'Des repas complets',
    content: 'Une source de protéines, des légumes et un féculent complet à chaque repas : c\'est la base d\'un menu équilibré, et les recettes de cette page vont dans ce sens.',
  },
  {
    icon: '🌿', title: 'Plantes et compléments',
    content: 'Ne prenez pas de compléments alimentaires ni de plantes (sauge, trèfle rouge, valériane…) sans en parler à votre médecin ou à votre pharmacien : certains interagissent avec des traitements ou sont déconseillés selon les antécédents.',
  },
  {
    icon: '🫀', title: 'Suivi médical',
    content: 'Les bilans, les dépistages et les traitements éventuels se décident avec votre médecin ou votre gynécologue. Cette page ne donne que des repères alimentaires généraux.',
  },
];

// ── Cycle Beads ───────────────────────────────────────────────────────────────

const BEAD_COLORS = {
  menstrual:  '#f47373',
  follicular: '#4cba8a',
  ovulatory:  '#f5c542',
  luteal:     '#9b6fd4',
};

const PHASE_DAY_RANGES = [
  { id: 'menstrual',  from: 1,  to: 5  },
  { id: 'follicular', from: 6,  to: 14 },
  { id: 'ovulatory',  from: 15, to: 17 },
  { id: 'luteal',     from: 18, to: 28 },
];

const CYCLE_START_KEY = HEALTH_KEYS.cycleStart;

function dayToPhase(day) {
  return PHASE_DAY_RANGES.find(p => day >= p.from && day <= p.to) || null;
}

function CycleBeads({ activePhase, onPhaseSelect }) {
  const [startDate, setStartDate] = useState(() => getHealth(CYCLE_START_KEY) || null);
  const [hoveredDay, setHoveredDay] = useState(null);
  const [editDay, setEditDay]       = useState('');

  const currentDay = useMemo(() => {
    if (!startDate) return null;
    const start = new Date(startDate + 'T00:00:00');
    const today = new Date(); today.setHours(0, 0, 0, 0);
    const diff  = Math.round((today - start) / 86400000);
    if (diff < 0 || diff > 365) return null;
    return (diff % 28) + 1;
  }, [startDate]);

  const applyDay = (day) => {
    const today = new Date(); today.setHours(0, 0, 0, 0);
    const start = new Date(today);
    start.setDate(today.getDate() - (day - 1));
    const ds = start.toISOString().split('T')[0];
    setHealth(CYCLE_START_KEY, ds);
    setStartDate(ds);
    const p = dayToPhase(day);
    if (p) onPhaseSelect(p.id);
  };

  const N = 28, CX = 190, CY = 120, RX = 162, RY = 86;

  const beads = Array.from({ length: N }, (_, i) => {
    const day   = i + 1;
    const angle = (i / N) * 2 * Math.PI - Math.PI / 2;
    const ph    = dayToPhase(day);
    return { day, angle, x: CX + RX * Math.cos(angle), y: CY + RY * Math.sin(angle), phaseId: ph?.id };
  });

  const displayDay   = hoveredDay || currentDay;
  const displayPhase = displayDay ? dayToPhase(displayDay) : null;
  const displayMeta  = displayPhase ? CYCLE_PHASES.find(p => p.id === displayPhase.id) : null;
  const KEY_DAYS     = new Set([1, 6, 14, 15, 17, 18, 28]);

  return (
    <div className="frigo-panel" style={{ marginBottom: 20 }}>
      <div style={{ fontSize: 10, letterSpacing: '0.1em', textTransform: 'uppercase', color: 'var(--mut)', marginBottom: 16 }}>
        🫧 Collier du cycle
      </div>

      <div style={{ display: 'flex', gap: 28, flexWrap: 'wrap', alignItems: 'flex-start' }}>

        {/* ── Anneau SVG ── */}
        <svg width={CX * 2} height={CY * 2 + 20} viewBox={`0 0 ${CX * 2} ${CY * 2 + 20}`}
          style={{ flex: '0 0 auto', maxWidth: '100%', display: 'block', overflow: 'visible' }}>

          {/* Fil du collier */}
          <ellipse cx={CX} cy={CY} rx={RX} ry={RY}
            fill="none" stroke="rgba(255,255,255,0.06)" strokeWidth="1.5" strokeDasharray="3 2" />

          {beads.map(({ day, angle, x, y, phaseId }) => {
            const color    = BEAD_COLORS[phaseId] || '#555';
            const isCurrent = day === currentDay;
            const isHover   = day === hoveredDay;
            const isPhase   = phaseId === activePhase;
            const r         = isCurrent ? 11 : isHover ? 9.5 : 7;
            const opacity   = (isCurrent || isHover || isPhase) ? 1 : 0.35;
            const lx        = CX + (RX + 22) * Math.cos(angle);
            const ly        = CY + (RY + 22) * Math.sin(angle) + 3.5;

            return (
              <g key={day} style={{ cursor: 'pointer' }}
                onClick={() => applyDay(day)}
                onMouseEnter={() => setHoveredDay(day)}
                onMouseLeave={() => setHoveredDay(null)}>

                {/* Halo pour le jour courant */}
                {isCurrent && <circle cx={x} cy={y} r={19} fill={color} opacity="0.18" />}

                {/* Grain */}
                <circle cx={x} cy={y} r={r} fill={color} opacity={opacity}
                  stroke={isCurrent ? 'rgba(255,255,255,0.9)' : 'none'} strokeWidth="2" />

                {/* Pastille blanche J1 */}
                {day === 1 && (
                  <circle cx={x} cy={y} r={3.5} fill="rgba(255,255,255,0.9)"
                    style={{ pointerEvents: 'none' }} />
                )}

                {/* Étiquettes jours clés */}
                {KEY_DAYS.has(day) && (
                  <text x={lx} y={ly} textAnchor="middle" fontSize="8.5" fill="var(--mut)"
                    style={{ pointerEvents: 'none', userSelect: 'none' }}>
                    J{day}
                  </text>
                )}
              </g>
            );
          })}

          {/* ── Centre : jour + phase ── */}
          <text x={CX} y={CY - 18} textAnchor="middle"
            fill={displayPhase ? BEAD_COLORS[displayPhase.id] : 'var(--txt)'}
            style={{ fontSize: 32, fontWeight: 700, fontFamily: "'Geist', system-ui, sans-serif" }}>
            {displayDay ? `J${displayDay}` : '—'}
          </text>
          <text x={CX} y={CY + 7} textAnchor="middle" fontSize="12.5"
            fill={displayPhase ? BEAD_COLORS[displayPhase.id] : 'var(--mut)'}>
            {displayMeta?.label || (currentDay ? '' : 'cliquez un grain')}
          </text>
          {displayDay && (
            <text x={CX} y={CY + 24} textAnchor="middle" fontSize="10" fill="var(--mut)">
              {displayDay === currentDay
                ? (28 - currentDay > 0 ? `encore ${28 - currentDay} j.` : 'dernier jour')
                : displayMeta?.range || ''}
            </text>
          )}
        </svg>

        {/* ── Légende + contrôles ── */}
        <div style={{ flex: 1, minWidth: 190 }}>

          {/* Légende phases */}
          <div style={{ marginBottom: 16 }}>
            {PHASE_DAY_RANGES.map(p => {
              const meta     = CYCLE_PHASES.find(cp => cp.id === p.id);
              const isActive = p.id === activePhase;
              return (
                <div key={p.id} onClick={() => onPhaseSelect(p.id)}
                  style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '7px 10px',
                    borderRadius: 8, marginBottom: 4, cursor: 'pointer',
                    background: isActive ? `${BEAD_COLORS[p.id]}15` : 'transparent',
                    border: `1px solid ${isActive ? BEAD_COLORS[p.id] + '50' : 'transparent'}`,
                    transition: 'all .12s' }}>
                  <span style={{ width: 10, height: 10, borderRadius: '50%', flexShrink: 0,
                    background: BEAD_COLORS[p.id],
                    boxShadow: isActive ? `0 0 8px ${BEAD_COLORS[p.id]}` : 'none' }} />
                  <span style={{ fontSize: 13, fontWeight: isActive ? 500 : 400 }}>{meta?.label}</span>
                  <span style={{ fontSize: 11, color: 'var(--mut)', marginLeft: 'auto' }}>J{p.from}–{p.to}</span>
                </div>
              );
            })}
          </div>

          {/* Contrôles */}
          <div style={{ borderTop: '1px solid var(--brd)', paddingTop: 14 }}>
            <div style={{ fontSize: 11, color: 'var(--mut)', marginBottom: 10, lineHeight: 1.6 }}>
              {startDate
                ? `Début : ${new Date(startDate + 'T12:00:00').toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })}`
                : 'Indiquez votre position dans le cycle'}
            </div>

            <button onClick={() => applyDay(1)}
              style={{ width: '100%', padding: '9px 14px', borderRadius: 8, fontSize: 12, fontWeight: 500,
                background: 'var(--grn)', color: 'var(--bg)', border: 'none', cursor: 'pointer',
                marginBottom: 10 }}>
              📍 Aujourd'hui = J1 (1er jour des règles)
            </button>

            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span style={{ fontSize: 12, color: 'var(--mut)', whiteSpace: 'nowrap' }}>Je suis au jour :</span>
              <input type="number" min={1} max={28} placeholder="n°"
                aria-label="Jour du cycle (1 à 28)"
                value={editDay}
                onChange={e => setEditDay(e.target.value)}
                onKeyDown={e => {
                  if (e.key === 'Enter') {
                    const d = parseInt(editDay, 10);
                    if (d >= 1 && d <= 28) { applyDay(d); setEditDay(''); }
                  }
                }}
                onBlur={() => {
                  const d = parseInt(editDay, 10);
                  if (d >= 1 && d <= 28) applyDay(d);
                  setEditDay('');
                }}
                style={{ width: 54, padding: '6px 8px', background: 'var(--sur2)',
                  border: '1px solid var(--brd)', borderRadius: 6, color: 'var(--txt)',
                  fontSize: 14, fontFamily: 'inherit', textAlign: 'center' }}
              />
              <span style={{ fontSize: 12, color: 'var(--mut)' }}>/ 28</span>
            </div>
          </div>

          {/* Tip phase active */}
          {displayMeta && (
            <div style={{ marginTop: 16, padding: '10px 12px', borderRadius: 8,
              background: `${BEAD_COLORS[displayPhase.id]}10`,
              border: `1px solid ${BEAD_COLORS[displayPhase.id]}30`, fontSize: 12, lineHeight: 1.6,
              color: 'var(--txt2)' }}>
              <strong style={{ color: BEAD_COLORS[displayPhase.id] }}>{displayMeta.title}</strong>
              <br />
              {displayMeta.needs.map(n => n.icon + ' ' + n.label).join(' · ')}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// ── Composants visuels ────────────────────────────────────────────────────────

function MoonGlyph({ phase, size = 18, color = 'currentColor', bg = 'rgba(0,0,0,0.08)' }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" style={{ flexShrink: 0 }}>
      <circle cx="12" cy="12" r="10" fill={bg} stroke={color} strokeWidth="1" strokeOpacity="0.4" />
      {phase === 1 && <path d="M12 2 a10 10 0 0 1 0 20 z" fill={color} />}
      {phase === 2 && <circle cx="12" cy="12" r="10" fill={color} />}
      {phase === 3 && <path d="M12 2 a10 10 0 0 0 0 20 z" fill={color} />}
    </svg>
  );
}

function MoonOrbit({ activeIndex, color }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
      {[0, 1, 2, 3].map((p, i) => (
        <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <div style={{
            transition: 'transform .3s, filter .3s',
            transform: i === activeIndex ? 'scale(1.35)' : 'scale(0.8)',
            opacity: i === activeIndex ? 1 : 0.4,
            filter: i === activeIndex ? `drop-shadow(0 0 8px ${color})` : 'none',
          }}>
            <MoonGlyph phase={p} size={20} color={color} bg="transparent" />
          </div>
          {i < 3 && <span style={{ width: 20, height: 1, background: color, opacity: 0.2 }} />}
        </div>
      ))}
    </div>
  );
}

function HormoneCurve({ activePhaseId }) {
  const phaseRanges = { menstrual: [0, 5], follicular: [5, 14], ovulatory: [14, 17], luteal: [17, 28] };
  const range = phaseRanges[activePhaseId];
  const estrogen = (d) => {
    if (d < 5)  return 18 + d * 1.5;
    if (d < 13) return 25 + (d - 5) * 6;
    if (d < 15) return 73 + (d - 13) * 12;
    if (d < 17) return 97 - (d - 15) * 18;
    if (d < 22) return 61 + Math.sin((d - 17) * 0.6) * 10;
    return 60 - (d - 22) * 9;
  };
  const progest = (d) => {
    if (d < 14) return 10 + d * 0.4;
    if (d < 21) return 13 + (d - 14) * 11;
    return Math.max(8, 90 - (d - 21) * 11);
  };
  const W = 600, H = 130, pL = 38, pR = 10, pT = 14, pB = 22;
  const xs = d => pL + (d / 28) * (W - pL - pR);
  const ys = v => H - pB - (v / 100) * (H - pT - pB);
  const ep = Array.from({ length: 29 }, (_, d) => `${d === 0 ? 'M' : 'L'}${xs(d)},${ys(estrogen(d))}`).join(' ');
  const pp = Array.from({ length: 29 }, (_, d) => `${d === 0 ? 'M' : 'L'}${xs(d)},${ys(progest(d))}`).join(' ');
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} style={{ display: 'block' }}>
      <rect x={xs(range[0])} y={pT} width={xs(range[1]) - xs(range[0])} height={H - pT - pB}
        fill="var(--grn)" opacity="0.12" rx="4" />
      {[0, 7, 14, 21, 28].map(d => (
        <g key={d}>
          <line x1={xs(d)} x2={xs(d)} y1={pT} y2={H - pB} stroke="var(--brd)" strokeWidth="1" strokeDasharray="2 3" />
          <text x={xs(d)} y={H - 5} textAnchor="middle" fontSize="9" fill="var(--mut)">J{d === 0 ? 1 : d}</text>
        </g>
      ))}
      <text x={pL - 6} y={ys(50)} textAnchor="end" fontSize="9" fill="var(--mut)">moy.</text>
      <text x={pL - 6} y={ys(95)} textAnchor="end" fontSize="9" fill="var(--mut)">pic</text>
      <path d={ep} fill="none" stroke="var(--grn)" strokeWidth="2" />
      <path d={pp} fill="none" stroke="var(--mut)" strokeWidth="2" strokeDasharray="4 3" />
      <g transform={`translate(${pL},${pT - 2})`}>
        <circle cx="4" cy="4" r="3" fill="var(--grn)" />
        <text x="12" y="7" fontSize="10" fill="var(--mut)">Œstrogènes</text>
        <circle cx="82" cy="4" r="3" fill="var(--mut)" />
        <text x="90" y="7" fontSize="10" fill="var(--mut)">Progestérone</text>
      </g>
    </svg>
  );
}

// ── Vue détail d'une phase ────────────────────────────────────────────────────
function CyclePhaseDetail({ phase, phaseIndex, onBack, cycleRecipes }) {
  const phaseRanges = { menstrual: [0, 5], follicular: [5, 14], ovulatory: [14, 17], luteal: [17, 28] };
  const [start, end] = phaseRanges[phase.id];
  const previewRecipes = cycleRecipes.slice(0, 3);

  return (
    <div>
      <button onClick={onBack} style={{
        background: 'transparent', border: 'none', cursor: 'pointer', padding: '4px 0 16px',
        fontSize: 13, color: 'var(--mut)', display: 'inline-flex', alignItems: 'center', gap: 8,
        letterSpacing: '0.04em', textTransform: 'uppercase',
      }}>
        ← Retour aux phases
      </button>

      <div style={{ position: 'relative', overflow: 'hidden', paddingBottom: 28, marginBottom: 8 }}>
        <div style={{ position: 'absolute', right: 0, top: 0, opacity: 0.07, pointerEvents: 'none' }}>
          <MoonGlyph phase={phaseIndex} size={200} color="var(--grn)" bg="transparent" />
        </div>
        <div style={{ position: 'relative' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 10 }}>
            <MoonGlyph phase={phaseIndex} size={26} color="var(--grn)" bg="transparent" />
            <span style={{ fontSize: 11, letterSpacing: '0.1em', textTransform: 'uppercase', color: 'var(--grn)' }}>
              {phase.moonName} · {phase.range} · ~{end - start} jours
            </span>
          </div>
          <h1 style={{ margin: 0, fontSize: 'clamp(32px,5vw,52px)', fontWeight: 500, letterSpacing: '-0.03em', lineHeight: 1 }}>
            Phase <em style={{ color: 'var(--grn)', fontStyle: 'italic' }}>{phase.label.toLowerCase()}</em>
          </h1>
          <div style={{ marginTop: 8, fontSize: 17, color: 'var(--txt2)', fontStyle: 'italic' }}>{phase.title}</div>
        </div>
      </div>

      <div className="frigo-panel" style={{ marginBottom: 20 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 14 }}>
          <h3 className="frigo-panel-title" style={{ margin: 0 }}>Quand dans le cycle ?</h3>
          <span style={{ fontSize: 10, letterSpacing: '0.08em', textTransform: 'uppercase', color: 'var(--mut)' }}>
            HORMONES SUR 28 JOURS
          </span>
        </div>
        <HormoneCurve activePhaseId={phase.id} />
        <p style={{ margin: '8px 0 0', fontSize: 12, color: 'var(--mut)', lineHeight: 1.5 }}>
          Bande surlignée = phase actuelle. Courbes schématiques : le cycle moyen dure 28 jours mais varie de 24 à 35 jours selon les personnes.
        </p>
      </div>

      <div style={{ marginBottom: 20 }}>
        <h2 style={{ fontSize: 20, fontWeight: 500, marginBottom: 12 }}>Ce qui se passe dans le corps</h2>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(260px,1fr))', gap: 14 }}>
          {phase.longDesc.map((p, i) => (
            <div key={i} className="frigo-panel">
              <div style={{ fontSize: 10, letterSpacing: '0.1em', color: 'var(--grn)', marginBottom: 8, textTransform: 'uppercase' }}>
                — {String(i + 1).padStart(2, '0')}
              </div>
              <p style={{ margin: 0, fontSize: 14, lineHeight: 1.7, color: 'var(--txt2)' }}>{p}</p>
            </div>
          ))}
        </div>
      </div>

      <div style={{ marginBottom: 20 }}>
        <h2 style={{ fontSize: 20, fontWeight: 500, marginBottom: 12 }}>Symptômes fréquents</h2>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(220px,1fr))', gap: 12 }}>
          {phase.symptoms.map((s, i) => (
            <div key={i} className="frigo-panel" style={{ display: 'flex', gap: 14, alignItems: 'flex-start' }}>
              <span style={{ fontSize: 26, flexShrink: 0 }}>{s.icon}</span>
              <div>
                <div style={{ fontWeight: 500, marginBottom: 4 }}>{s.label}</div>
                <div style={{ fontSize: 12, color: 'var(--txt2)', lineHeight: 1.5 }}>{s.detail}</div>
              </div>
            </div>
          ))}
        </div>
      </div>

      <div style={{ marginBottom: 20 }}>
        <h2 style={{ fontSize: 20, fontWeight: 500, marginBottom: 12 }}>Côté assiette</h2>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14 }}>
          <div className="frigo-panel" style={{
            background: 'color-mix(in srgb, #3a7d44 8%, var(--sur))',
            border: '1px solid color-mix(in srgb, #3a7d44 25%, transparent)',
          }}>
            <div style={{ fontSize: 10, letterSpacing: '0.1em', color: '#3a7d44', marginBottom: 10, textTransform: 'uppercase' }}>
              ✓ À PRIVILÉGIER
            </div>
            <ul style={{ margin: 0, padding: '0 0 0 18px', fontSize: 14, lineHeight: 1.9, color: 'var(--txt)' }}>
              {phase.favor.map(x => <li key={x}>{x}</li>)}
            </ul>
          </div>
          <div className="frigo-panel" style={{
            background: 'color-mix(in srgb, #c87a4a 8%, var(--sur))',
            border: '1px solid color-mix(in srgb, #c87a4a 25%, transparent)',
          }}>
            <div style={{ fontSize: 10, letterSpacing: '0.1em', color: '#c87a4a', marginBottom: 10, textTransform: 'uppercase' }}>
              ⚠ À MODÉRER
            </div>
            <ul style={{ margin: 0, padding: '0 0 0 18px', fontSize: 14, lineHeight: 1.9, color: 'var(--txt)' }}>
              {phase.avoid.map(x => <li key={x}>{x}</li>)}
            </ul>
          </div>
        </div>
      </div>

      <div className="frigo-panel" style={{ marginBottom: 20, display: 'flex', alignItems: 'center', gap: 18 }}>
        <span style={{ fontSize: 38, flexShrink: 0 }}>🏃‍♀️</span>
        <div>
          <div style={{ fontSize: 10, letterSpacing: '0.1em', textTransform: 'uppercase', color: 'var(--mut)', marginBottom: 6 }}>
            ACTIVITÉ PHYSIQUE
          </div>
          <div style={{ fontSize: 15, lineHeight: 1.6, color: 'var(--txt)' }}>{phase.activity}</div>
        </div>
      </div>

      <div style={{ marginBottom: 20 }}>
        <h2 style={{ fontSize: 20, fontWeight: 500, marginBottom: 12 }}>Nutriments clés</h2>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(160px,1fr))', gap: 12 }}>
          {phase.needs.map((n, i) => (
            <div key={i} className="frigo-panel">
              <span style={{ fontSize: 22 }}>{n.icon}</span>
              <div style={{ fontWeight: 500, marginTop: 8, marginBottom: 4 }}>{n.label}</div>
              <div style={{ fontSize: 12, color: 'var(--txt2)', lineHeight: 1.4 }}>{n.detail}</div>
            </div>
          ))}
        </div>
      </div>

      <div style={{ marginBottom: 20 }}>
        <h2 style={{ fontSize: 20, fontWeight: 500, marginBottom: 12 }}>Ingrédients recommandés</h2>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
          {phase.ingredients.map(ing => (
            <span key={ing} style={{
              padding: '7px 14px',
              background: 'var(--grn-dim)',
              color: 'var(--grn)',
              border: '1px solid color-mix(in srgb, var(--grn) 25%, transparent)',
              borderRadius: 999, fontSize: 13,
            }}>{ing}</span>
          ))}
        </div>
      </div>

      {previewRecipes.length > 0 && (
        <div style={{ marginBottom: 8 }}>
          <h2 style={{ fontSize: 20, fontWeight: 500, marginBottom: 12 }}>Idées de recettes · {phase.label}</h2>
          <div className="recipe-grid">
            {previewRecipes.map(recipe => (
              <RecipeCard key={recipe.id || recipe._id} recipe={recipe} />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

// ── Vue Ménopause ─────────────────────────────────────────────────────────────
function MenopauseView() {
  const [tab, setTab] = useState('nutrition');
  const [recipes, setRecipes] = useState([]);
  const [loadingRecipes, setLoadingRecipes] = useState(true);   // chargement lancé au montage
  const [visible, setVisible] = useState(20);

  useEffect(() => {
    let cancelled = false;
    // « tags » n'existait pas côté serveur : la page montrait le top général
    recipesApi.list({ menopause: true, limit: 500 })
      .catch(() => recipesApi.list({ limit: 200 }))
      .then(data => { if (!cancelled) setRecipes(data.results || []); })
      .catch(() => {})
      .finally(() => { if (!cancelled) setLoadingRecipes(false); });
    return () => { cancelled = true; };
  }, []);

  const TAB_STYLE = (active) => ({
    padding: '10px 22px', borderRadius: 10, fontSize: 14, fontWeight: active ? 600 : 400,
    background: active ? MENO_COLOR : 'transparent',
    color: active ? '#fff' : 'var(--txt2)',
    border: `1px solid ${active ? MENO_COLOR : 'var(--brd)'}`,
    cursor: 'pointer', fontFamily: 'inherit', transition: 'all .15s',
  });

  return (
    <div>
      {/* En-tête */}
      <div style={{ position: 'relative', overflow: 'hidden', paddingBottom: 28, marginBottom: 24 }}>
        <div style={{ position: 'absolute', right: -10, top: -10, fontSize: 180, opacity: 0.05, pointerEvents: 'none', lineHeight: 1 }}>
          ♀
        </div>
        <div style={{ position: 'relative' }}>
          <div style={{ fontSize: 11, letterSpacing: '0.1em', textTransform: 'uppercase', color: MENO_COLOR, marginBottom: 10 }}>
            ♀ Mode ménopause activé
          </div>
          <h1 style={{ margin: '0 0 8px', fontSize: 'clamp(28px,5vw,48px)', fontWeight: 500, letterSpacing: '-0.03em', lineHeight: 1 }}>
            Alimentation &{' '}
            <em style={{ color: MENO_COLOR, fontStyle: 'italic' }}>ménopause</em>
          </h1>
          <p style={{ margin: 0, fontSize: 16, color: 'var(--txt2)', maxWidth: 620, lineHeight: 1.6 }}>
            La ménopause n'est pas une maladie : c'est une transition hormonale. Cette page rassemble des repères alimentaires généraux et des recettes qui apportent calcium, protéines, magnésium ou oméga-3.
          </p>
        </div>
      </div>

      {/* Onglets */}
      <div style={{ display: 'flex', gap: 10, marginBottom: 28 }}>
        <button style={TAB_STYLE(tab === 'nutrition')} onClick={() => setTab('nutrition')}>
          🥗 Nutrition
        </button>
        <button style={TAB_STYLE(tab === 'conseils')} onClick={() => setTab('conseils')}>
          💡 Conseils pratiques
        </button>
      </div>

      {/* ── Onglet Nutrition ── */}
      {tab === 'nutrition' && (
        <div>
          {/* Priorités clés */}
          <div style={{ marginBottom: 28 }}>
            <h2 style={{ fontSize: 18, fontWeight: 500, marginBottom: 6 }}>Priorités nutritionnelles</h2>
            <p style={{ fontSize: 13, color: 'var(--mut)', marginBottom: 16 }}>
              Repères généraux : vos besoins précis se voient avec un professionnel de santé.
            </p>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(220px,1fr))', gap: 12 }}>
              {MENO_NEEDS.map((n, i) => (
                <div key={i} className="frigo-panel" style={{
                  border: `1px solid ${n.priority ? MENO_COLOR + '50' : 'var(--brd)'}`,
                  background: n.priority ? MENO_COLOR_DIM : 'var(--sur)',
                }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 8 }}>
                    <span style={{ fontSize: 24, flexShrink: 0 }}>{n.icon}</span>
                    <strong style={{ fontSize: 14, color: n.priority ? MENO_COLOR : 'var(--txt)' }}>{n.label}</strong>
                    {n.priority && (
                      <span style={{ marginLeft: 'auto', fontSize: 9, fontWeight: 700, letterSpacing: '0.08em',
                        textTransform: 'uppercase', color: MENO_COLOR, background: MENO_COLOR + '20',
                        border: `1px solid ${MENO_COLOR}40`, borderRadius: 4, padding: '2px 6px' }}>
                        Prioritaire
                      </span>
                    )}
                  </div>
                  <p style={{ margin: 0, fontSize: 12, color: 'var(--txt2)', lineHeight: 1.5 }}>{n.detail}</p>
                </div>
              ))}
            </div>
          </div>

          {/* À privilégier / À modérer */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14, marginBottom: 28 }}>
            <div className="frigo-panel" style={{
              background: 'color-mix(in srgb, #3a7d44 8%, var(--sur))',
              border: '1px solid color-mix(in srgb, #3a7d44 25%, transparent)',
            }}>
              <div style={{ fontSize: 10, letterSpacing: '0.1em', color: '#3a7d44', marginBottom: 10, textTransform: 'uppercase' }}>
                ✓ À privilégier
              </div>
              <ul style={{ margin: 0, padding: '0 0 0 18px', fontSize: 13, lineHeight: 2, color: 'var(--txt)' }}>
                {MENO_FAVOR.map(x => <li key={x}>{x}</li>)}
              </ul>
            </div>
            <div className="frigo-panel" style={{
              background: 'color-mix(in srgb, #c87a4a 8%, var(--sur))',
              border: '1px solid color-mix(in srgb, #c87a4a 25%, transparent)',
            }}>
              <div style={{ fontSize: 10, letterSpacing: '0.1em', color: '#c87a4a', marginBottom: 10, textTransform: 'uppercase' }}>
                ⚠ À limiter (repères pour tous)
              </div>
              <ul style={{ margin: 0, padding: '0 0 0 18px', fontSize: 13, lineHeight: 2, color: 'var(--txt)' }}>
                {MENO_AVOID.map(x => <li key={x}>{x}</li>)}
              </ul>
            </div>
          </div>

          {/* Activité physique */}
          <div className="frigo-panel" style={{ marginBottom: 28, display: 'flex', alignItems: 'flex-start', gap: 18 }}>
            <span style={{ fontSize: 36, flexShrink: 0 }}>🏋️‍♀️</span>
            <div>
              <div style={{ fontSize: 10, letterSpacing: '0.1em', textTransform: 'uppercase', color: 'var(--mut)', marginBottom: 6 }}>
                ACTIVITÉ PHYSIQUE — REPÈRES GÉNÉRAUX
              </div>
              <div style={{ fontSize: 14, lineHeight: 1.7, color: 'var(--txt)' }}>{MENO_ACTIVITY}</div>
            </div>
          </div>

          {/* Ingrédients recommandés */}
          <div style={{ marginBottom: 28 }}>
            <h2 style={{ fontSize: 18, fontWeight: 500, marginBottom: 12 }}>Ingrédients à intégrer</h2>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              {MENO_INGREDIENTS.map(ing => (
                <span key={ing} style={{
                  padding: '7px 14px', borderRadius: 999, fontSize: 13,
                  background: MENO_COLOR_DIM, color: MENO_COLOR,
                  border: `1px solid ${MENO_COLOR}35`,
                }}>{ing}</span>
              ))}
            </div>
          </div>

          {/* Recettes */}
          <div>
            <h2 style={{ fontSize: 18, fontWeight: 500, marginBottom: 6 }}>Idées de recettes</h2>
            <p style={{ fontSize: 13, color: 'var(--mut)', marginBottom: 14 }}>
              Recettes qui réunissent au moins deux de ces apports : calcium, protéines, magnésium, soja ou lin, oméga-3 (calcul sur leur composition).
            </p>
            {loadingRecipes ? (
              <div className="recipe-grid">
                {[1,2,3,4,5,6].map(i => (
                  <div key={i} className="skeleton-card"><div className="skeleton skeleton-img" /></div>
                ))}
              </div>
            ) : recipes.length > 0 ? (
              <>
                <div className="recipe-grid">
                  {recipes.slice(0, visible).map(r => (
                    <RecipeCard key={r.id || r._id} recipe={r} />
                  ))}
                </div>
                {visible < recipes.length && (
                  <button className="frigo-search-btn" onClick={() => setVisible(v => v + 20)} style={{ marginTop: 16 }}>
                    Voir plus ({recipes.length - visible} restantes)
                  </button>
                )}
              </>
            ) : (
              <p style={{ color: 'var(--mut)' }}>Aucune recette trouvée.</p>
            )}
          </div>
        </div>
      )}

      {/* ── Onglet Conseils ── */}
      {tab === 'conseils' && (
        <div>
          {/* Conseils pratiques */}
          <div>
            <h2 style={{ fontSize: 18, fontWeight: 500, marginBottom: 16 }}>Conseils pratiques</h2>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(280px,1fr))', gap: 14 }}>
              {MENO_TIPS.map((t, i) => (
                <div key={i} className="frigo-panel">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10 }}>
                    <span style={{ fontSize: 24 }}>{t.icon}</span>
                    <strong style={{ fontSize: 14, color: MENO_COLOR }}>{t.title}</strong>
                  </div>
                  <p style={{ margin: 0, fontSize: 13, color: 'var(--txt2)', lineHeight: 1.7 }}>{t.content}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

// ── Page principale ───────────────────────────────────────────────────────────
const SORT_OPTIONS = [
  { value: 'score',      label: 'Score NRF ↓',   icon: '◆' },
  { value: 'alpha',      label: 'A → Z',          icon: '🔤' },
  { value: 'time_asc',   label: 'Temps ↑',        icon: '⏱' },
  { value: 'iron',       label: 'Fer',             icon: '🩸' },
  { value: 'protein',    label: 'Protéines',       icon: '💪' },
  { value: 'fiber',      label: 'Fibres',          icon: '🌾' },
  { value: 'magnesium',  label: 'Magnésium',       icon: '🧲' },
  { value: 'vitamin_c',  label: 'Vit. C',          icon: '🍊' },
  { value: 'zinc',       label: 'Zinc',            icon: '⚡' },
];


function sortRecipes(list, sortKey, maxTime) {
  let filtered = [...list];
  if (maxTime) {
    const mt = parseInt(maxTime);
    filtered = filtered.filter(r => (r.timing?.total_min || r.total_time_min || 999) <= mt);
  }
  switch (sortKey) {
    case 'score':    filtered.sort((a, b) => computeAlimScore(b) - computeAlimScore(a)); break;
    case 'alpha':    filtered.sort((a, b) => (a.titles?.fr || '').localeCompare(b.titles?.fr || '')); break;
    case 'time_asc': filtered.sort((a, b) => (a.timing?.total_min || 999) - (b.timing?.total_min || 999)); break;
    case 'iron': case 'protein': case 'fiber': case 'magnesium':
    case 'vitamin_c': case 'zinc': case 'calcium': case 'potassium':
      filtered.sort((a, b) => (b._nutrition?.[sortKey]?.pct_ajr || 0) - (a._nutrition?.[sortKey]?.pct_ajr || 0));
      break;
    default: break;
  }
  return filtered;
}

const GENDER_KEY      = 'alim_gender';
const COOK_FOR_HER_KEY = 'alim_cook_for_her';

function CookForHerLanding({ onActivate }) {
  return (
    <div style={{ padding: '0 24px', maxWidth: 700, margin: '0 auto' }}>
      {/* En-tête */}
      <div style={{ textAlign: 'center', padding: '48px 0 36px' }}>
        <div style={{ fontSize: 64, marginBottom: 20, lineHeight: 1 }}>🍳</div>
        <h1 style={{ margin: '0 0 14px', fontSize: 'clamp(26px,5vw,40px)', fontWeight: 500, letterSpacing: '-0.02em', lineHeight: 1.15 }}>
          Et si vous cuisiniez{' '}
          <em style={{ color: MENO_COLOR, fontStyle: 'italic' }}>pour elle ?</em>
        </h1>
        <p style={{ margin: '0 auto', fontSize: 16, color: 'var(--txt2)', maxWidth: 500, lineHeight: 1.7 }}>
          Le cycle s'accompagne de changements que beaucoup de personnes ressentent, et d'une perte de fer pendant les règles. Ce guide propose des idées de repas phase par phase.
        </p>
      </div>

      {/* 4 raisons visuelles */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(200px,1fr))', gap: 14, marginBottom: 36 }}>
        {[
          { icon: '🩸', title: 'Phase menstruelle', desc: 'Des plats chauds avec des lentilles ou des pois chiches et une source de vitamine C : une bonne façon d\'apporter du fer.' },
          { icon: '⚡', title: 'Phase folliculaire', desc: 'Des repas légers, croquants et colorés pour varier les menus.' },
          { icon: '🌕', title: 'Phase ovulatoire', desc: 'Fruits rouges, crucifères, graines : des idées de menus colorés.' },
          { icon: '🍫', title: 'Phase lutéale', desc: 'Les envies de sucré sont fréquentes : des repas réguliers et rassasiants, un carré de chocolat noir.' },
        ].map((card, i) => (
          <div key={i} className="frigo-panel" style={{ textAlign: 'center' }}>
            <div style={{ fontSize: 32, marginBottom: 10 }}>{card.icon}</div>
            <div style={{ fontWeight: 600, fontSize: 14, marginBottom: 8, color: MENO_COLOR }}>{card.title}</div>
            <p style={{ margin: 0, fontSize: 12, color: 'var(--txt2)', lineHeight: 1.6 }}>{card.desc}</p>
          </div>
        ))}
      </div>

      {/* Citation */}
      <div className="frigo-panel" style={{
        textAlign: 'center', marginBottom: 36,
        background: 'linear-gradient(135deg, rgba(201,126,184,0.08), rgba(88,166,255,0.04))',
        border: `1px solid ${MENO_COLOR}30`,
      }}>
        <p style={{ margin: 0, fontSize: 15, fontStyle: 'italic', color: 'var(--txt2)', lineHeight: 1.8 }}>
          "Cuisiner pour quelqu'un en comprenant son corps,<br />c'est une forme d'intelligence — et de soin."
        </p>
      </div>

      {/* CTA */}
      <div style={{ textAlign: 'center', paddingBottom: 48 }}>
        <button onClick={onActivate} style={{
          padding: '16px 40px', borderRadius: 999, fontSize: 16, fontWeight: 600,
          background: `linear-gradient(135deg, ${MENO_COLOR}, #a855a8)`,
          color: '#fff', border: 'none', cursor: 'pointer',
          boxShadow: `0 6px 24px ${MENO_COLOR}50`, fontFamily: 'inherit',
          transition: 'transform .15s, box-shadow .15s',
        }}>
          Accéder au guide du cycle féminin →
        </button>
        <p style={{ marginTop: 12, fontSize: 12, color: 'var(--mut)' }}>
          Vous pouvez désactiver cet accès à tout moment dans Mon profil.
        </p>
      </div>
    </div>
  );
}

export default function CyclePage() {
  const gender         = localStorage.getItem(GENDER_KEY) || '';
  const [isMenopause] = useState(() => getHealth(MENOPAUSE_KEY) === 'true');
  const [cookForHer, setCookForHer] = useState(
    () => localStorage.getItem(COOK_FOR_HER_KEY) === 'true'
  );

  const activateCookForHer = () => {
    localStorage.setItem(COOK_FOR_HER_KEY, 'true');
    setCookForHer(true);
  };
  const [view, setView] = useState('overview');
  const [phase, setPhase] = useState(() => {
    const saved = getHealth(CYCLE_KEY);
    return CYCLE_PHASES.some(p => p.id === saved) ? saved : 'menstrual';
  });
  const [, setCycleData]    = useState(null);
  const [, setLoadingCycle] = useState(false);
  const [, setErrorCycle]   = useState(null);
  const [cycleRecipes, setCycleRecipes] = useState([]);
  const [loadingCycleRecipes, setLoadingCycleRecipes] = useState(false);
  const [cycleVisible, setCycleVisible] = useState(20);
  const [cycleSort,    setCycleSort]    = useState('score');
  const fs = useFilterState();

  // Persist phase selection
  useEffect(() => { setHealth(CYCLE_KEY, phase); }, [phase]);

  useEffect(() => {
    let cancelled = false;
    const run = async () => {
      setLoadingCycle(true); setErrorCycle(null);
      try {
        const res = await cycleApi.getIngredients(phase);
        if (!cancelled) setCycleData(res);
      } catch (err) {
        if (!cancelled) setErrorCycle(err.message);
      } finally {
        if (!cancelled) setLoadingCycle(false);
      }
      setLoadingCycleRecipes(true);
      try {
        const data = await recipesApi.list({ cycle_phase: phase, limit: 500, include_components: true });
        if (!cancelled) { setCycleRecipes(data.results || []); setCycleVisible(20); }
      } catch { /* ignore */ } finally {
        if (!cancelled) setLoadingCycleRecipes(false);
      }
    };
    run();
    return () => { cancelled = true; };
  }, [phase]);

  const activePhase = CYCLE_PHASES.find(p => p.id === phase);
  const phaseIndex  = CYCLE_PHASES.findIndex(p => p.id === phase);
  const filteredCycle = localFilterRecipes(cycleRecipes, fs.filterState);
  const sortedCycle   = sortRecipes(filteredCycle, cycleSort);

  // Profil masculin sans activation "cuisine pour elle" → landing
  if (gender === 'male' && !cookForHer) {
    return (
      <div className="page-home">
        <CookForHerLanding onActivate={activateCookForHer} />
      </div>
    );
  }

  if (isMenopause) {
    return (
      <div className="page-home" style={{ padding: '0 24px', maxWidth: 1100, margin: '0 auto' }}>
        <div className="page-header" style={{ marginBottom: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
            <h1 className="page-title" style={{ margin: 0 }}>
              <span className="page-icon" style={{ color: MENO_COLOR }}>♀</span> Cycle Féminin
            </h1>
            <span style={{ fontSize: 12, color: 'var(--mut)', padding: '5px 12px', borderRadius: 8,
              background: MENO_COLOR_DIM, border: `1px solid ${MENO_COLOR}35` }}>
              Mode ménopause · Modifiable dans Mon profil
            </span>
          </div>
        </div>
        <HealthNotice topic="menopause" />
        <MenopauseView />
      </div>
    );
  }

  if (view === 'detail') {
    return (
      <div className="page-home" style={{ padding: '0 24px', maxWidth: 1100, margin: '0 auto' }}>
        <HealthNotice topic="cycle" />
        <CyclePhaseDetail
          phase={activePhase}
          phaseIndex={phaseIndex}
          onBack={() => setView('overview')}
          cycleRecipes={cycleRecipes}
        />
      </div>
    );
  }

  return (
    <div className="page-home" style={{ padding: '0 24px', maxWidth: 1100, margin: '0 auto' }}>

      {/* En-tête */}
      <div className="page-header" style={{ marginBottom: 20 }}>
        <h1 className="page-title"><span className="page-icon">🌑</span> Cycle Féminin</h1>
        <p className="page-sub">Des idées de repas phase par phase.</p>
        {gender === 'male' && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginTop: 10,
            padding: '8px 14px', borderRadius: 10, background: `${MENO_COLOR}10`,
            border: `1px solid ${MENO_COLOR}30`, width: 'fit-content' }}>
            <span style={{ fontSize: 16 }}>🍳</span>
            <span style={{ fontSize: 13, color: 'var(--txt2)' }}>Mode "cuisiner pour elle" activé</span>
            <button onClick={() => { localStorage.setItem(COOK_FOR_HER_KEY, 'false'); setCookForHer(false); }}
              style={{ marginLeft: 8, fontSize: 11, color: 'var(--mut)', background: 'transparent',
                border: '1px solid var(--brd)', borderRadius: 6, padding: '2px 8px',
                cursor: 'pointer', fontFamily: 'inherit' }}>
              Désactiver
            </button>
          </div>
        )}
      </div>

      {/* Collier du cycle */}
      <HealthNotice topic="cycle" />

      <CycleBeads activePhase={phase} onPhaseSelect={p => { setPhase(p); setView('overview'); }} />

      {/* ── 4 colonnes fusionnées : sélecteur + contenu phase + En savoir plus ── */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 12, marginBottom: 24 }}>
        {CYCLE_PHASES.map((p, i) => {
          const isActive = phase === p.id;
          const c = BEAD_COLORS[p.id];
          return (
            <div key={p.id} onClick={() => setPhase(p.id)} style={{
              borderRadius: 16, overflow: 'hidden',
              border: `1px solid ${isActive ? c + '70' : 'var(--brd)'}`,
              background: isActive ? `color-mix(in srgb, ${c} 10%, var(--sur))` : 'var(--sur)',
              boxShadow: isActive ? `0 4px 24px ${c}22` : 'none',
              transition: 'all .2s', display: 'flex', flexDirection: 'column', cursor: 'pointer',
            }}>

              {/* Bande header colorée */}
              <div style={{
                padding: '12px 14px',
                background: `color-mix(in srgb, ${c} ${isActive ? 18 : 10}%, transparent)`,
                borderBottom: `1px solid ${c}22`,
                display: 'flex', alignItems: 'center', gap: 9,
                position: 'relative', overflow: 'hidden',
              }}>
                <span style={{
                  position: 'absolute', right: -6, top: -10, fontSize: 52,
                  opacity: 0.12, lineHeight: 1, pointerEvents: 'none', userSelect: 'none',
                }}>{p.moon}</span>
                <MoonGlyph phase={i} size={20} color={c} bg="transparent" />
                <div style={{ position: 'relative' }}>
                  <div style={{ fontSize: 14, fontWeight: 700, color: isActive ? c : 'var(--txt)', lineHeight: 1.1 }}>
                    {p.label}
                  </div>
                  <div style={{ fontSize: 10, color: 'var(--mut)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                    {p.range} · {p.moonName}
                  </div>
                </div>
              </div>

              {/* Corps */}
              <div style={{ padding: '12px 14px', flex: 1, display: 'flex', flexDirection: 'column', gap: 10 }}>

                {/* Titre fonctionnel */}
                <div style={{ fontSize: 13, fontWeight: 600, color: isActive ? c : 'var(--txt)', lineHeight: 1.3 }}>
                  {p.title}
                </div>

                {/* Description courte */}
                <p style={{ fontSize: 12, color: 'var(--txt2)', lineHeight: 1.65, margin: 0 }}>
                  {p.desc}
                </p>

                {/* Nutriments clés */}
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                  {p.needs.map(n => (
                    <span key={n.label} style={{
                      fontSize: 10.5, padding: '2px 8px', borderRadius: 20,
                      background: `color-mix(in srgb, ${c} ${isActive ? 14 : 8}%, transparent)`,
                      color: isActive ? c : 'var(--mut)', fontWeight: 500,
                      border: `1px solid ${c}22`,
                    }}>{n.icon} {n.label}</span>
                  ))}
                </div>

                {/* Ingrédients phare (statiques) */}
                {p.ingredients?.length > 0 && (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                    {p.ingredients.slice(0, 5).map((ing, idx) => (
                      <span key={idx} style={{
                        fontSize: 10, padding: '2px 7px', borderRadius: 6,
                        background: 'var(--sur2)', color: 'var(--txt2)',
                        border: '1px solid var(--brd)',
                      }}>{ing}</span>
                    ))}
                  </div>
                )}
              </div>

              {/* Footer : En savoir plus */}
              <div style={{ padding: '10px 14px', borderTop: `1px solid ${c}18` }}>
                <button
                  onClick={e => { e.stopPropagation(); setPhase(p.id); setView('detail'); }}
                  style={{
                    width: '100%', padding: '8px 12px', borderRadius: 9, fontSize: 12, fontWeight: 600,
                    background: isActive ? c : 'transparent',
                    color: isActive ? '#fff' : c,
                    border: `1px solid ${c}50`,
                    cursor: 'pointer', transition: 'all .15s',
                    fontFamily: 'inherit',
                  }}>
                  En savoir plus →
                </button>
              </div>
            </div>
          );
        })}
      </div>

      {/* Recettes */}
      <div style={{ marginBottom: 24 }}>
        <h3 style={{ marginBottom: 12 }}>Recettes · {activePhase.title}</h3>

        {/* Filtres identiques à la page d'accueil */}
        <FiltersBlock {...fs} onAnyChange={() => setCycleVisible(20)} />

        {/* Tri + temps */}
        <div className="sort-row" style={{ margin: '10px 0 14px' }}>
          {SORT_OPTIONS.map(o => (
            <button key={o.value}
              className={`pill pill--sm ${cycleSort === o.value ? 'pill--active' : ''}`}
              onClick={() => { setCycleSort(o.value); setCycleVisible(20); }}
              aria-pressed={cycleSort === o.value}
            >{o.icon} {o.label}</button>
          ))}
          <div className="time-filter">
            <span className="filter-label-inline">≤</span>
            <input type="number" placeholder="min" value={fs.maxTime}
              onChange={e => { fs.setMaxTime(e.target.value); setCycleVisible(20); }}
              className="time-input" min="5" max="300" step="5"
              aria-label="Temps de préparation maximum, en minutes" />
          </div>
          {(cycleSort !== 'score' || fs.hasActiveFilters) && (
            <button className="filters-clear" onClick={() => {
              setCycleSort('score'); fs.clearAll(); setCycleVisible(20);
            }}>✕ Réinitialiser</button>
          )}
        </div>

        {loadingCycleRecipes ? (
          <div className="recipe-grid">
            {[1, 2, 3, 4, 5, 6].map(i => (
              <div key={i} className="skeleton-card">
                <div className="skeleton skeleton-img" />
              </div>
            ))}
          </div>
        ) : sortedCycle.length > 0 ? (
          <>
            <p style={{ fontSize: 12, color: 'var(--mut)', marginBottom: 12 }}>
              {sortedCycle.length} recette{sortedCycle.length > 1 ? 's' : ''} — {Math.min(cycleVisible, sortedCycle.length)} affichées
            </p>
            <div className="recipe-grid">
              {sortedCycle.slice(0, cycleVisible).map(recipe => (
                <RecipeCard key={recipe.id || recipe._id} recipe={recipe} />
              ))}
            </div>
            {cycleVisible < sortedCycle.length && (
              <button className="frigo-search-btn" onClick={() => setCycleVisible(v => v + 20)} style={{ marginTop: 16 }}>
                Voir plus ({sortedCycle.length - cycleVisible} restantes)
              </button>
            )}
          </>
        ) : (
          <p style={{ color: 'var(--mut)' }}>Aucune recette trouvée pour ces filtres.</p>
        )}
      </div>

      {/* Cartes phases */}
      <div>
        <h3 style={{ marginBottom: 14, fontSize: 18 }}>Explorer chaque phase en détail</h3>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(200px,1fr))', gap: 12 }}>
          {CYCLE_PHASES.map((p, i) => {
            const isActive = p.id === phase;
            return (
              <button key={p.id} onClick={() => { setPhase(p.id); setView('detail'); }}
                style={{
                  background: 'var(--sur)', border: `1px solid ${isActive ? 'var(--grn)' : 'var(--brd)'}`,
                  borderRadius: 14, padding: 18, textAlign: 'left', cursor: 'pointer',
                  fontFamily: 'inherit', color: 'var(--txt)',
                  display: 'flex', flexDirection: 'column', gap: 10, transition: 'all .15s',
                }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <MoonGlyph phase={i} size={26} color="var(--grn)" bg="transparent" />
                  <span style={{ fontSize: 10, letterSpacing: '0.06em', textTransform: 'uppercase', color: 'var(--mut)' }}>{p.range}</span>
                </div>
                <div style={{ fontWeight: 500, fontSize: 16 }}>{p.label}</div>
                <div style={{ fontSize: 12, color: 'var(--txt2)', lineHeight: 1.5, minHeight: 40 }}>{p.title}</div>
                <div style={{
                  marginTop: 'auto', paddingTop: 8, borderTop: '1px solid var(--brd)',
                  fontSize: 10, letterSpacing: '0.06em', textTransform: 'uppercase',
                  color: 'var(--grn)', display: 'flex', justifyContent: 'space-between',
                }}>
                  <span>{p.symptoms.length} SYMPTÔMES</span>
                  <span>→</span>
                </div>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
