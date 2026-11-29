import { fireEvent, render, screen } from '@testing-library/react-native';

import '@/i18n';
import { ClarifyBubble } from '@/components/ClarifyBubble';

const props = () => ({
  question: 'Where do you want to go?',
  onReply: jest.fn(),
  onUseForm: jest.fn(),
  onStartOver: jest.fn(),
});

describe('ClarifyBubble', () => {
  it('shows the one question', async () => {
    await render(<ClarifyBubble {...props()} />);
    expect(screen.getByText('Where do you want to go?')).toBeTruthy();
    expect(screen.queryByTestId('transcript')).toBeNull();
    expect(screen.queryByTestId('speaker')).toBeNull();
  });

  it('sends the trimmed answer once and clears the box', async () => {
    const p = props();
    await render(<ClarifyBubble {...p} />);
    await fireEvent.changeText(screen.getByTestId('clarify-answer'), '  COEP  ');
    await fireEvent.press(screen.getByTestId('clarify-reply'));
    expect(p.onReply).toHaveBeenCalledTimes(1);
    expect(p.onReply).toHaveBeenCalledWith('COEP');
    expect(screen.getByTestId('clarify-answer').props.value).toBe('');
  });

  it('does not send an empty answer', async () => {
    const p = props();
    await render(<ClarifyBubble {...p} />);
    await fireEvent.press(screen.getByTestId('clarify-reply'));
    await fireEvent(screen.getByTestId('clarify-answer'), 'submitEditing');
    expect(p.onReply).not.toHaveBeenCalled();
  });

  it('offers the form and a fresh start', async () => {
    const p = props();
    await render(<ClarifyBubble {...p} />);
    await fireEvent.press(screen.getByTestId('clarify-form'));
    await fireEvent.press(screen.getByTestId('clarify-restart'));
    expect(p.onUseForm).toHaveBeenCalled();
    expect(p.onStartOver).toHaveBeenCalled();
  });

  it('echoes the voice transcript and offers to play the question', async () => {
    await render(<ClarifyBubble {...props()} transcript="कॉलेज" audioUrl="http://localhost:8001/media/abc" />);
    expect(screen.getByTestId('transcript').props.children).toContain('कॉलेज');
    expect(screen.getByTestId('speaker')).toBeTruthy();
  });
});
