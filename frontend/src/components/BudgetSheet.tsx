// "Raise budget" in the no-route state (S07): one amount, then a new plan.
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { BottomSheet, Button, Input } from './ui';

export function BudgetSheet({
  visible,
  current,
  onClose,
  onApply,
}: {
  visible: boolean;
  /** The budget of the request, when it is known. */
  current?: number | null;
  onClose: () => void;
  onApply: (maxCostInr: number) => void;
}) {
  const { t } = useTranslation();
  const [draft, setDraft] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const value = draft ?? (current == null ? '' : String(current));

  const close = () => {
    setDraft(null);
    setError(null);
    onClose();
  };
  const apply = () => {
    const amount = Number(value.trim());
    if (!value.trim() || !Number.isFinite(amount) || amount <= 0) return setError(t('chips.invalidNumber'));
    close();
    onApply(Math.round(amount));
  };

  return (
    <BottomSheet visible={visible} title={t('results.raiseBudget')} onClose={close}>
      <Input
        testID="budget-input"
        label={t('chips.rupees')}
        value={value}
        onChangeText={(text) => {
          setDraft(text);
          setError(null);
        }}
        error={error}
        keyboardType="number-pad"
        autoFocus
        onSubmitEditing={apply}
      />
      <Button testID="budget-apply" label={t('results.applyWeights')} onPress={apply} />
    </BottomSheet>
  );
}
