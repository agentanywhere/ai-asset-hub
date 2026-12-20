import { render, screen, fireEvent } from '@testing-library/react';
import { HelpIcon } from '../HelpIcon';

describe('HelpIcon', () => {
  it('renders a button with aria-label from title', () => {
    render(<HelpIcon title="Help text">Content</HelpIcon>);
    const btn = screen.getByRole('button', { name: 'Help text' });
    expect(btn).toBeInTheDocument();
  });

  it('shows tooltip content when button is clicked', () => {
    render(<HelpIcon title="Help">Tooltip content here</HelpIcon>);
    const btn = screen.getByRole('button', { name: 'Help' });
    fireEvent.click(btn);
    expect(screen.getByRole('tooltip')).toHaveTextContent('Tooltip content here');
  });
});
