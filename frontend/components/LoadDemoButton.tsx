'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { toast } from 'sonner';
import { api } from '@/lib/api';
import { Button } from '@/components/ui/button';

type LoadDemoButtonProps = {
  /** Visual style; default matches secondary toolbar actions. */
  variant?: 'ghost' | 'primary';
  className?: string;
};

export function LoadDemoButton({ variant = 'ghost', className = '' }: LoadDemoButtonProps) {
  const router = useRouter();
  const [loading, setLoading] = useState(false);
  const [done, setDone] = useState(false);

  async function handleClick() {
    setLoading(true);
    setDone(false);
    try {
      await api.seedDemo();
      setDone(true);
      toast.success('Demo data loaded');
      router.refresh();
    } catch {
      setDone(false);
      toast.error('Could not load demo data');
    } finally {
      setLoading(false);
    }
  }

  return (
    <Button
      type="button"
      variant={variant === 'primary' ? 'default' : 'outline'}
      data-variant={variant === 'primary' ? 'primary' : 'ghost'}
      className={className}
      onClick={handleClick}
      disabled={loading}
    >
      {loading ? 'Loading…' : done ? 'Demo loaded' : 'Load demo data'}
    </Button>
  );
}
