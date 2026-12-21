import Link from 'next/link';
import type { SessionUser } from '@/lib/auth';

type NavItem = { href: string; label: string };

function itemsFor(user: SessionUser): NavItem[] {
  switch (user.role) {
    case 'staff':
      return [
        { href: '/submit', label: 'ส่งงาน' },
        { href: '/results', label: 'ผลการตรวจ' },
      ];
    case 'reviewer':
      return [
        { href: '/results', label: 'ผลการตรวจ' },
        { href: '/report', label: 'รายงาน' },
      ];
    case 'admin':
      return [{ href: '/telemetry', label: 'สถานะระบบ' }];
  }
}

const roleLabels: Record<SessionUser['role'], string> = {
  staff: 'ผู้ส่งงาน',
  reviewer: 'ผู้ตรวจทาน',
  admin: 'ผู้ดูแลระบบ',
};

/** Role-aware navigation for authenticated ShopSnap pages (G12). */
export default function NavBar({ user }: { user: SessionUser }) {
  const items = itemsFor(user);

  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-4 px-4 py-3 sm:px-6">
        <Link href="/" className="flex items-center gap-3 text-slate-900 no-underline">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/logo.png" alt="ShopSnap" className="h-10 w-10 rounded-lg object-contain" />
          <span className="text-lg font-bold tracking-tight">ShopSnap</span>
        </Link>

        <nav aria-label="เมนูหลัก" className="flex flex-wrap items-center gap-1">
          {items.map(({ href, label }) => (
            <Link
              key={href}
              href={href}
              className="rounded-md px-3 py-2 text-sm font-medium text-slate-700 no-underline hover:bg-slate-100 hover:text-slate-950"
            >
              {label}
            </Link>
          ))}
        </nav>

        <div className="ml-auto flex items-center gap-2 text-sm text-slate-600">
          <span className="font-medium text-slate-900">{user.username}</span>
          <span aria-label={`บทบาท ${roleLabels[user.role]}`} className="rounded-full bg-slate-100 px-2.5 py-1">
            {roleLabels[user.role]}
          </span>
          {user.unit && <span className="text-slate-500">{user.unit}</span>}
        </div>
      </div>
    </header>
  );
}
