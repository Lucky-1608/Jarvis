import { ReactNode, useEffect } from 'react';
import { AppShell } from '../layout/AppShell';

export function PageShell({
  children,
  title,
  subtitle,
  actions,
}: {
  children: ReactNode;
  title?: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  useEffect(() => {
    document.documentElement.classList.add('dark');
  }, []);

  return (
    <AppShell title={title} subtitle={subtitle} actions={actions}>
      {children}
    </AppShell>
  );
}
