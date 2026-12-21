import { cookies } from 'next/headers';
import { redirect } from 'next/navigation';
import { getSessionUser } from '@/lib/auth';

export const dynamic = 'force-dynamic';

/** Landing page: redirect by role (not logged in → /login). */
export default async function Home() {
  const user = await getSessionUser(await cookies());
  if (!user) redirect('/login');
  if (user.role === 'staff') redirect('/submit');
  if (user.role === 'reviewer') redirect('/results');
  redirect('/telemetry');
}
