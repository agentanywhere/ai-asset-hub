import { render, screen, fireEvent } from '@testing-library/react';
import { ArchiveDialog } from '../ArchiveDialog';

const baseProps = {
  open: true,
  assetName: 'fraud-classifier',
  onConfirm: jest.fn(),
  onCancel: jest.fn(),
};

describe('ArchiveDialog', () => {
  beforeEach(() => jest.clearAllMocks());

  it('renders nothing when open=false', () => {
    const { container } = render(
      <ArchiveDialog {...baseProps} open={false} action="archive" />
    );
    expect(container.firstChild).toBeNull();
  });

  it('shows archive title and description', () => {
    render(<ArchiveDialog {...baseProps} action="archive" />);
    expect(screen.getByText('Archive asset?')).toBeInTheDocument();
    expect(screen.getByText(/hidden from the catalogue/)).toBeInTheDocument();
  });

  it('shows purge title and description', () => {
    render(<ArchiveDialog {...baseProps} action="purge" />);
    expect(screen.getByText('Permanently delete asset?')).toBeInTheDocument();
    expect(screen.getByText(/permanently deleted/)).toBeInTheDocument();
  });

  it('calls onConfirm when confirm button clicked', () => {
    render(<ArchiveDialog {...baseProps} action="archive" />);
    fireEvent.click(screen.getByRole('button', { name: 'Archive' }));
    expect(baseProps.onConfirm).toHaveBeenCalled();
  });

  it('calls onCancel when cancel button clicked', () => {
    render(<ArchiveDialog {...baseProps} action="archive" />);
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(baseProps.onCancel).toHaveBeenCalled();
  });

  it('calls onCancel on Escape key', () => {
    render(<ArchiveDialog {...baseProps} action="archive" />);
    fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' });
    expect(baseProps.onCancel).toHaveBeenCalled();
  });

  it('disables buttons when loading', () => {
    render(<ArchiveDialog {...baseProps} action="archive" loading={true} />);
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeDisabled();
    expect(screen.getByText('Working…')).toBeInTheDocument();
  });

  it('shows error message', () => {
    render(<ArchiveDialog {...baseProps} action="archive" error="Network error" />);
    expect(screen.getByText('Network error')).toBeInTheDocument();
  });

  it('includes aria-modal and role=dialog', () => {
    render(<ArchiveDialog {...baseProps} action="archive" />);
    const dialog = screen.getByRole('dialog');
    expect(dialog).toHaveAttribute('aria-modal', 'true');
  });
});
