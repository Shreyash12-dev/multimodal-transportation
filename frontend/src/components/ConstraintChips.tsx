// Budget, deadline and walking limit as tappable chips (S05, later S07). Only what the user set is shown;
// the plan response does not carry parsed limits.
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useDistance, usePrefs } from '@/store/prefs';
import { formatInr, formatTime } from '@/utils/format';
import type { ChipValues } from '@/utils/request';
import { parseClock } from '@/utils/time';

import { BottomSheet, Button, Chip, Input, Row, type IconName } from './ui';

export type ChipKey = 'maxCostInr' | 'arriveBy' | 'maxWalkM' | 'departAt';

const SPEC: Record<ChipKey, { name: string; value: string; input: string; icon: IconName; clock: boolean }> = {
  departAt: { name: 'departAt', value: 'departAtValue', input: 'clock', icon: 'play-circle-outline', clock: true },
  arriveBy: { name: 'arriveBy', value: 'arriveByValue', input: 'clock', icon: 'clock-outline', clock: true },
  maxCostInr: { name: 'budget', value: 'budgetValue', input: 'rupees', icon: 'cash', clock: false },
  maxWalkM: { name: 'maxWalk', value: 'maxWalkValue', input: 'metres', icon: 'walk', clock: false },
};

export function ConstraintChips({
  values,
  onChange,
  keys = ['maxCostInr', 'arriveBy', 'maxWalkM'],
}: {
  values: ChipValues;
  onChange: (patch: ChipValues) => void;
  keys?: ChipKey[];
}) {
  const { t } = useTranslation();
  const lang = usePrefs((s) => s.language);
  const distance = useDistance();
  const [editing, setEditing] = useState<ChipKey | null>(null);
  const [draft, setDraft] = useState('');
  const [error, setError] = useState<string | null>(null);

  const shown = (key: ChipKey, value: string | number): string => {
    if (key === 'maxCostInr') return formatInr(Number(value), lang);
    if (key === 'maxWalkM') return distance(Number(value));
    return formatTime(String(value), lang);
  };

  const open = (key: ChipKey) => {
    const value = values[key];
    setDraft(value == null ? '' : String(value));
    setError(null);
    setEditing(key);
  };

  const apply = () => {
    if (!editing) return;
    if (SPEC[editing].clock) {
      const clock = parseClock(draft);
      if (!clock) return setError(t('chips.invalidClock'));
      onChange({ [editing]: clock });
    } else {
      const number = Number(draft.trim());
      if (!draft.trim() || !Number.isFinite(number) || number < 0) return setError(t('chips.invalidNumber'));
      onChange({ [editing]: Math.round(number) });
    }
    setEditing(null);
  };

  return (
    <>
      <Row>
        {keys.map((key) => {
          const spec = SPEC[key];
          const value = values[key];
          const name = t(`chips.${spec.name}`);
          const label =
            value == null
              ? t('chips.add', { name })
              : t(`chips.${spec.value}`, { value: shown(key, value) });
          return (
            <Chip
              key={key}
              testID={`chip-${key}`}
              icon={value == null ? 'plus' : spec.icon}
              label={label}
              accessibilityLabel={value == null ? label : `${label}. ${t('chips.edit', { name })}`}
              onPress={() => open(key)}
            />
          );
        })}
      </Row>
      <BottomSheet
        visible={editing !== null}
        title={editing ? t(`chips.${SPEC[editing].name}`) : ''}
        onClose={() => setEditing(null)}
      >
        {editing ? (
          <>
            <Input
              testID="chip-input"
              label={t(`chips.${SPEC[editing].input}`)}
              value={draft}
              onChangeText={(text) => {
                setDraft(text);
                setError(null);
              }}
              error={error}
              keyboardType={SPEC[editing].clock ? 'numbers-and-punctuation' : 'number-pad'}
              autoFocus
              onSubmitEditing={apply}
            />
            <Button label={t('common.done')} onPress={apply} testID="chip-apply" />
            {values[editing] != null ? (
              <Button
                label={t('chips.remove')}
                variant="ghost"
                testID="chip-remove"
                onPress={() => {
                  onChange({ [editing]: null });
                  setEditing(null);
                }}
              />
            ) : null}
          </>
        ) : null}
      </BottomSheet>
    </>
  );
}
