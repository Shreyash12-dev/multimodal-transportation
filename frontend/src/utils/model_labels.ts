// model_versions -> plain words (Frontend Guide §6, "How we estimated this").

export type ModelKind = 'rule' | 'learned' | 'unknown';

export interface ModelLabel {
  kind: ModelKind;
  /** i18n key of the plain-words label. */
  key: 'model.rule' | 'model.learned' | 'model.unknown';
  /** Trained on simulated data (CLAUDE.md rule 11): never present such a model as accurate. */
  simulated: boolean;
}

// rules/buffer/passthrough/osm-weights: Frontend Guide §6. rto (fare formula) and default (the scoring
// agent's conservative values) are rules too.
const RULE = ['rules', 'buffer', 'passthrough', 'osm-weights', 'rto', 'default'];
const LEARNED = ['lgbm', 'sim'];

export function modelLabel(version: string): ModelLabel {
  const parts = version.toLowerCase();
  // A version "has" a word when it stands between separators: "v0.2.0-sim", "crowd-v0.1.0-mode-rules".
  const has = (word: string) => new RegExp(`(^|[-_.])${word}($|[-_.])`).test(parts);
  const simulated = has('sim');
  if (RULE.some(has)) return { kind: 'rule', key: 'model.rule', simulated };
  if (LEARNED.some(has) || parts.includes('lgbm')) return { kind: 'learned', key: 'model.learned', simulated };
  return { kind: 'unknown', key: 'model.unknown', simulated };
}
