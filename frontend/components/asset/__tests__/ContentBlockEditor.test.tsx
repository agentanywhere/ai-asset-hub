import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { ContentBlockEditor } from '../ContentBlockEditor';

jest.mock('@/lib/api', () => ({
  api: {
    attachVersionEndpoint: jest.fn(),
    attachVersionExternalUri: jest.fn(),
    attachVersionArtifactRef: jest.fn(),
    attachVersionInline: jest.fn(),
    uploadVersionContent: jest.fn(),
    detachVersionContent: jest.fn(),
  },
}));

import { api } from '@/lib/api';

const baseProps = {
  assetType: 'applications' as const,
  assetId: 'app-1',
  versionId: 'ver-1',
  allowedKinds: ['endpoint', 'external_uri', 'uploaded', 'none'] as ('endpoint' | 'external_uri' | 'uploaded' | 'none')[],
};

const uploadedWithStorage = {
  initialKind: 'uploaded' as const,
  initialStoragePath: 'applications/app-1/ver-1/model.bin',
};

describe('ContentBlockEditor', () => {
  beforeEach(() => jest.clearAllMocks());

  it('renders with default props and content kind radios', () => {
    render(<ContentBlockEditor {...baseProps} />);
    expect(screen.getByRole('radiogroup', { name: 'Content kind' })).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: 'Kind Endpoint URL' })).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: 'Kind External URI' })).toBeInTheDocument();
  });

  it('renders endpoint sub-form by default when initialKind is endpoint', () => {
    render(<ContentBlockEditor {...baseProps} initialKind="endpoint" />);
    expect(screen.getByRole('textbox', { name: 'Endpoint URL' })).toBeInTheDocument();
    expect(screen.getByLabelText('Deployment environment')).toBeInTheDocument();
  });

  it('clears previous source when switching content kind', () => {
    render(<ContentBlockEditor {...baseProps} initialKind="endpoint" initialEndpointUrl="https://old.example" />);
    expect(screen.getByDisplayValue('https://old.example')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('radio', { name: 'Kind External URI' }));
    expect(screen.queryByDisplayValue('https://old.example')).toBeNull();
    expect(screen.getByRole('textbox', { name: 'External URI' })).toBeInTheDocument();
  });

  it('validates endpoint URL before save', async () => {
    render(<ContentBlockEditor {...baseProps} initialKind="endpoint" />);
    fireEvent.click(screen.getByRole('button', { name: 'Save content' }));
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent(/required/i));
    expect(api.attachVersionEndpoint).not.toHaveBeenCalled();
  });

  it('calls attachVersionEndpoint on primary save', async () => {
    (api.attachVersionEndpoint as jest.Mock).mockResolvedValue({
      id: 'ver-1',
      version: '1.0',
      content_kind: 'endpoint',
      endpoint_url: 'https://svc.example/v1',
    });
    const onSaved = jest.fn();
    render(
      <ContentBlockEditor
        {...baseProps}
        initialKind="endpoint"
        onSaved={onSaved}
      />
    );
    fireEvent.change(screen.getByRole('textbox', { name: 'Endpoint URL' }), {
      target: { value: 'https://svc.example/v1' },
    });
    fireEvent.change(screen.getByLabelText('Deployment environment'), {
      target: { value: 'staging' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save content' }));
    await waitFor(() =>
      expect(api.attachVersionEndpoint).toHaveBeenCalledWith(
        'applications',
        'app-1',
        'ver-1',
        'https://svc.example/v1',
        'staging',
        true,
      )
    );
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
  });

  it('shows error state when API rejects', async () => {
    (api.attachVersionEndpoint as jest.Mock).mockRejectedValue(new Error('SSRF blocked'));
    render(<ContentBlockEditor {...baseProps} initialKind="endpoint" initialEndpointUrl="https://x" />);
    fireEvent.click(screen.getByRole('button', { name: 'Save content' }));
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('SSRF blocked'));
  });

  it('disabled state prevents interaction', () => {
    render(<ContentBlockEditor {...baseProps} initialKind="endpoint" disabled />);
    expect(screen.getByRole('textbox', { name: 'Endpoint URL' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Save content' })).toBeDisabled();
  });

  it('supports keyboard focus on radios', () => {
    render(<ContentBlockEditor {...baseProps} />);
    const endpoint = screen.getByRole('radio', { name: 'Kind Endpoint URL' });
    endpoint.focus();
    expect(endpoint).toHaveFocus();
    fireEvent.keyDown(endpoint, { key: 'ArrowRight' });
  });

  it('does not detach when confirmation is cancelled', async () => {
    (api.detachVersionContent as jest.Mock).mockResolvedValue(undefined);
    render(
      <ContentBlockEditor
        {...baseProps}
        {...uploadedWithStorage}
        allowedKinds={['uploaded', 'none']}
      />
    );
    fireEvent.click(screen.getByRole('radio', { name: 'Kind None' }));
    fireEvent.click(screen.getByRole('button', { name: 'Remove stored content' }));
    expect(screen.getByText(/model\.bin will be deleted from storage/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(api.detachVersionContent).not.toHaveBeenCalled());
  });

  it('confirms detach and calls api.detachVersionContent with correct arguments', async () => {
    (api.detachVersionContent as jest.Mock).mockResolvedValue(undefined);
    const onDetached = jest.fn();
    render(
      <ContentBlockEditor
        {...baseProps}
        {...uploadedWithStorage}
        allowedKinds={['uploaded', 'none']}
        onDetached={onDetached}
      />
    );
    fireEvent.click(screen.getByRole('radio', { name: 'Kind None' }));
    fireEvent.click(screen.getByRole('button', { name: 'Remove stored content' }));
    fireEvent.click(screen.getByRole('button', { name: 'Remove permanently' }));
    await waitFor(() =>
      expect(api.detachVersionContent).toHaveBeenCalledWith('applications', 'app-1', 'ver-1')
    );
    await waitFor(() => expect(onDetached).toHaveBeenCalledWith(
      expect.objectContaining({ content_kind: 'none', storage_path: null }),
    ));
  });

  it('kind none with no existing content shows metadata-only message and does not offer detach', () => {
    render(
      <ContentBlockEditor
        {...baseProps}
        initialKind="none"
        allowedKinds={['uploaded', 'none']}
      />
    );
    expect(screen.getByText('No content source. Metadata-only version.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Remove stored content' })).toBeNull();
    expect(api.detachVersionContent).not.toHaveBeenCalled();
  });

  it('surfaces detach API failures without clearing content', async () => {
    (api.detachVersionContent as jest.Mock).mockRejectedValue(new Error('Legal hold active'));
    const onDetached = jest.fn();
    render(
      <ContentBlockEditor
        {...baseProps}
        {...uploadedWithStorage}
        allowedKinds={['uploaded', 'none']}
        onDetached={onDetached}
      />
    );
    fireEvent.click(screen.getByRole('radio', { name: 'Kind None' }));
    fireEvent.click(screen.getByRole('button', { name: 'Remove stored content' }));
    fireEvent.click(screen.getByRole('button', { name: 'Remove permanently' }));
    await waitFor(() => expect(screen.getAllByRole('alert').some((el) => el.textContent?.includes('Legal hold active'))).toBe(true));
    expect(onDetached).not.toHaveBeenCalled();
    expect(screen.getByRole('dialog', { name: 'Remove stored content?' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Remove permanently' })).toBeInTheDocument();
  });
});
