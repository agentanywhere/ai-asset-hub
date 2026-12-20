import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { VersionLifecycleControl } from '../VersionLifecycleControl';

describe('VersionLifecycleControl', () => {
  it('renders current stage', () => {
    render(<VersionLifecycleControl stage="published" versionLabel="1.0" />);
    expect(screen.getByLabelText('Current stage: published')).toBeInTheDocument();
    expect(screen.getByText('Published')).toBeInTheDocument();
  });

  it('shows permitted transitions from draft', () => {
    render(<VersionLifecycleControl stage="draft" versionLabel="1.0" />);
    expect(screen.getByLabelText('Promote to published')).toBeInTheDocument();
    expect(screen.queryByLabelText('Promote to deprecated')).toBeNull();
  });

  it('shows permitted transitions from published', () => {
    render(<VersionLifecycleControl stage="published" versionLabel="1.0" />);
    expect(screen.getByLabelText('Promote to deprecated')).toBeInTheDocument();
  });

  it('does not show transition buttons in readOnly mode', () => {
    render(<VersionLifecycleControl stage="draft" versionLabel="1.0" readOnly />);
    expect(screen.queryByRole('button')).toBeNull();
  });

  it('calls onTransition with the new stage', async () => {
    const onTransition = jest.fn().mockResolvedValue(undefined);
    render(
      <VersionLifecycleControl
        stage="draft"
        versionLabel="1.0"
        onTransition={onTransition}
      />
    );
    fireEvent.click(screen.getByLabelText('Promote to published'));
    await waitFor(() => expect(onTransition).toHaveBeenCalledWith('published'));
  });

  it('shows error when onTransition rejects', async () => {
    const onTransition = jest.fn().mockRejectedValue(new Error('Permission denied'));
    render(
      <VersionLifecycleControl
        stage="draft"
        versionLabel="1.0"
        onTransition={onTransition}
      />
    );
    fireEvent.click(screen.getByLabelText('Promote to published'));
    await waitFor(() => expect(screen.getByText('Permission denied')).toBeInTheDocument());
  });

  it('maps legacy production label to published', () => {
    render(<VersionLifecycleControl stage="production" versionLabel="1.0" readOnly />);
    expect(screen.getByLabelText('Current stage: published')).toBeInTheDocument();
  });
});
