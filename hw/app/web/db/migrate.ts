/** Apply the idempotent PostgreSQL schema after the database is reachable. */
import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { closePool, pool } from '../lib/db';

const DB_READY_TIMEOUT_MS = 60_000;
const DB_RETRY_INTERVAL_MS = 1_000;

async function waitForDatabase(): Promise<void> {
  const deadline = Date.now() + DB_READY_TIMEOUT_MS;
  let lastError: unknown;

  while (Date.now() < deadline) {
    try {
      await pool().query('SELECT 1');
      return;
    } catch (error) {
      lastError = error;
      await new Promise((resolveWait) => setTimeout(resolveWait, DB_RETRY_INTERVAL_MS));
    }
  }

  const detail = lastError instanceof Error ? `: ${lastError.message}` : '';
  throw new Error(`PostgreSQL was not ready within ${DB_READY_TIMEOUT_MS / 1_000} seconds${detail}`);
}

async function migrate(): Promise<void> {
  const schemaPath = resolve(process.cwd(), 'db/schema.sql');
  const schema = await readFile(schemaPath, 'utf8');
  await waitForDatabase();
  await pool().query(schema);
  console.log('ShopSnap database schema applied.');
}

migrate()
  .catch((error: unknown) => {
    console.error('Failed to migrate ShopSnap database:', error);
    process.exitCode = 1;
  })
  .finally(async () => {
    await closePool();
  });
