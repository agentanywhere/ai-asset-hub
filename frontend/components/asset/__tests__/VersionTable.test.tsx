import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { VersionTable } from '../VersionTable';

const draft = {
  id: 'v-draft',
  version: '1.1',
  lifecycle_status: 'draft',
  created_at: '2026-01-02T00:00:00Z',
};

const published = {
  id: 'v-pub',
  version: '1.0',
  lifecycle_status: 'published',
  created_at: '2026-01-01T00:00:00Z',
};

describe('VersionTable delete control', () => {
  it('renders without actions column by default', () => {
    render(<VersionTable versions={[draft]} />);
    expect(screen.queryByRole('button', { name: /Delete/i })).toBeNull();
  });

  it('enables delete for draft versions', () => {
    render(<VersionTable versions={[draft]} onDeleteVersion={jest.fn()} />);
    expect(screen.getByRole('button', { name: 'Delete draft version 1.1' })).not.toBeDisabled();
  });

  it('disables delete for published versions with deprecate/retire tooltip', () => {
    render(<VersionTable versions={[published]} onDeleteVersion={jest.fn()} />);
    const btn = screen.getByRole('button', { name: /Delete version 1.0 \(disabled/i });
    expect(btn).toBeDisabled();
    expect(btn).toHaveAttribute('title', expect.stringMatching(/Deprecate/i));
  });

  it('primary interaction opens confirm dialog and fires onDeleteVersion', async () => {
    const onDelete = jest.fn().mockResolvedValue(undefined);
    render(<VersionTable versions={[draft]} onDeleteVersion={onDelete} />);
    fireEvent.click(screen.getByRole('button', { name: 'Delete draft version 1.1' }));
    const dialog = screen.getByRole('dialog');
    expect(dialog).toHaveTextContent(/uploaded object/i);
    fireEvent.click(within(dialog).getByRole('button', { name: 'Delete version' }));
    await waitFor(() => expect(onDelete).toHaveBeenCalledWith(expect.objectContaining({ id: 'v-draft' })));
  });

  it('shows error state when delete rejects', async () => {
    const onDelete = jest.fn().mockRejectedValue(new Error('Only draft versions may be deleted'));
    render(<VersionTable versions={[draft]} onDeleteVersion={onDelete} />);
    fireEvent.click(screen.getByRole('button', { name: 'Delete draft version 1.1' }));
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete version' }));
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent(/Only draft/i));
  });

  it('cancel dismisses the dialog without deleting', () => {
    const onDelete = jest.fn();
    render(<VersionTable versions={[draft]} onDeleteVersion={onDelete} />);
    fireEvent.click(screen.getByRole('button', { name: 'Delete draft version 1.1' }));
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(onDelete).not.toHaveBeenCalled();
  });

  it('supports keyboard focus on the draft delete control', () => {
    render(<VersionTable versions={[draft]} onDeleteVersion={jest.fn()} />);
    const btn = screen.getByRole('button', { name: 'Delete draft version 1.1' });
    btn.focus();
    expect(btn).toHaveFocus();
  });
});
