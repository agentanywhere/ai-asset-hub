'use client';

import { useRouter } from 'next/navigation';
import { usePathname } from 'next/navigation';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';

const ITEMS = [
  { href: '/settings/profile', label: 'Profile & password', value: 'profile' },
  { href: '/settings/api-keys', label: 'API keys', value: 'api-keys' },
] as const;

/**
 * Real adoption of the Tabs primitive: settings area navigation.
 * Trigger clicks push the existing routes; routing and APIs stay unchanged.
 */
export function SettingsNavTabs() {
  const pathname = usePathname();
  const router = useRouter();
  const current = pathname?.includes('/api-keys') ? 'api-keys' : 'profile';

  return (
    <Tabs
      value={current}
      onValueChange={(value) => {
        const item = ITEMS.find((i) => i.value === value);
        if (item) router.push(item.href);
      }}
      className="mb-4"
    >
      <TabsList aria-label="Settings sections">
        {ITEMS.map((item) => (
          <TabsTrigger key={item.value} value={item.value}>
            {item.label}
          </TabsTrigger>
        ))}
      </TabsList>
    </Tabs>
  );
}
