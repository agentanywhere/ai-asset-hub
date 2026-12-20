import { render, screen } from '@testing-library/react';
import { ApprovalStatusChip } from '../ApprovalStatusChip';

describe('ApprovalStatusChip', () => {
  it('renders nothing when status is null', () => {
    const { container } = render(<ApprovalStatusChip status={null} />);
    expect(container.firstChild).toBeNull();
  });

  it('renders Approved chip', () => {
    render(<ApprovalStatusChip status="approved" />);
    const chip = screen.getByText('Approved');
    expect(chip).toBeInTheDocument();
    expect(chip).toHaveAttribute('aria-label', 'Status: Approved');
  });

  it('renders Pending chip', () => {
    render(<ApprovalStatusChip status="pending" />);
    expect(screen.getByText('Pending')).toBeInTheDocument();
  });

  it('maps pending_approval to Pending', () => {
    render(<ApprovalStatusChip status="pending_approval" />);
    expect(screen.getByText('Pending')).toBeInTheDocument();
  });

  it('renders Rejected chip', () => {
    render(<ApprovalStatusChip status="rejected" />);
    expect(screen.getByText('Rejected')).toBeInTheDocument();
  });

  it('renders Archived chip', () => {
    render(<ApprovalStatusChip status="archived" />);
    expect(screen.getByText('Archived')).toBeInTheDocument();
  });

  it('is case-insensitive', () => {
    render(<ApprovalStatusChip status="APPROVED" />);
    expect(screen.getByText('Approved')).toBeInTheDocument();
  });

  it('renders unknown status as-is', () => {
    render(<ApprovalStatusChip status="custom-status" />);
    expect(screen.getByText('custom-status')).toBeInTheDocument();
  });
});
