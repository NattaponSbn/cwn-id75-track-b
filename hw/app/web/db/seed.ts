/** Seed the four documented ShopSnap demo accounts (DESIGN §2). */
import { hashPassword } from '../lib/auth';
import { closePool, pool } from '../lib/db';

const PASSWORD = 'Hw-test-pass';

const ACCOUNTS = [
  { username: 'staff1', role: 'staff', unit: 'U1' },
  { username: 'staff2', role: 'staff', unit: 'U2' },
  { username: 'reviewer1', role: 'reviewer', unit: null },
  { username: 'admin1', role: 'admin', unit: null },
] as const;

async function seed(): Promise<void> {
  const passwordHash = await hashPassword(PASSWORD);
  const db = pool();

  for (const account of ACCOUNTS) {
    await db.query(
      `INSERT INTO users (username, password_hash, role, unit)
       VALUES ($1, $2, $3, $4)
       ON CONFLICT (username) DO UPDATE
         SET password_hash = EXCLUDED.password_hash,
             role = EXCLUDED.role,
             unit = EXCLUDED.unit`,
      [account.username, passwordHash, account.role, account.unit],
    );
  }
}

seed()
  .then(() => {
    console.log('Seeded 4 ShopSnap accounts.');
  })
  .catch((error: unknown) => {
    console.error('Failed to seed ShopSnap accounts:', error);
    process.exitCode = 1;
  })
  .finally(async () => {
    await closePool();
  });
