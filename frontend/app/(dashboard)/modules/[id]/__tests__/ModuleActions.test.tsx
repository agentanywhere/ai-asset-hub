import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { ModuleActions } from '../ModuleActions';

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push: jest.fn(), refresh: jest.fn() }),
}));

jest.mock('@/lib/api', () => ({
  api: {
    createModuleVersion: jest.fn(),
    archiveAsset: jest.fn(),
    verifyVersionContent: jest.fn(),
    setVersionLifecycle: jest.fn(),
    uploadVersionContent: jest.fn(),
    attachVersionExternalUri: jest.fn(),
    deleteModuleVersion: jest.fn(),
  },
}));

import { api } from '@/lib/api';

const versions = [
  {
    id: 'v1',
    module_id: 'm1',
    version: '1.0',
    changelog: null,
    content_kind: 'uploaded',
    storage_path: 'modules/m1/1.0/pkg.tgz',
    checksum_sha256: 'abc',
    publish_status: 'pending_approval',
    lifecycle_status: 'draft',
    created_at: '2026-01-01T00:00:00Z',
  },
];

describe('ModuleActions', () => {
  beforeEach(() => jest.clearAllMocks());

  it('calls deleteModuleVersion with the right arguments', async () => {
    (api.deleteModuleVersion as jest.Mock).mockResolvedValue(undefined);
    render(
      <ModuleActions moduleId="m1" moduleName="pkg" versions={versions as never} />
    );
    fireEvent.click(screen.getByRole('button', { name: 'Delete draft version 1.0' }));
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete version' }));
    await waitFor(() => expect(api.deleteModuleVersion).toHaveBeenCalledWith('m1', 'v1'));
  });
});
