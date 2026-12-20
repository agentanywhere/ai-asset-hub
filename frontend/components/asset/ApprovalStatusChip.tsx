import { Badge } from '@/components/ui/badge';

type ApprovalStatusChipProps = {
  status: string | null | undefined;
};

const STATUS_STYLES: Record<string, { background: string; color: string; label: string }> = {
  approved: { background: 'var(--status-approved-bg)', color: 'var(--status-approved-fg)', label: 'Approved' },
  pending: { background: 'var(--status-pending-bg)', color: 'var(--status-pending-fg)', label: 'Pending' },
  rejected: { background: 'var(--status-rejected-bg)', color: 'var(--status-rejected-fg)', label: 'Rejected' },
  draft: { background: 'var(--status-draft-bg)', color: 'var(--status-draft-fg)', label: 'Draft' },
  archived: { background: 'var(--status-archived-bg)', color: 'var(--status-archived-fg)', label: 'Archived' },
};

export function ApprovalStatusChip({ status }: ApprovalStatusChipProps) {
  if (!status) return null;
  let key = status.toLowerCase();
  // Module hub uses publish_status values; normalise to catalogue chip keys.
  if (key === 'pending_approval') key = 'pending';
  const style = STATUS_STYLES[key] ?? { background: 'var(--bg-hover)', color: 'var(--text-secondary)', label: status };
  return (
    <Badge
      data-testid="approval-status"
      variant="outline"
      style={{ background: style.background, color: style.color, fontWeight: 600, textTransform: 'none' }}
      aria-label={`Status: ${style.label}`}
    >
      {style.label}
    </Badge>
  );
}
