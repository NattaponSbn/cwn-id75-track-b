import { NextRequest, NextResponse } from 'next/server';
import { withTx } from '@/lib/db';

export const dynamic = 'force-dynamic';

/** Clear test data and restore the dispatcher counters to their initial state. */
export async function POST(request: NextRequest): Promise<NextResponse> {
  if (process.env.ENABLE_TEST_API !== '1') {
    return NextResponse.json({ error: 'Not found' }, { status: 404 });
  }

  const expectedKey = process.env.TEST_KEY;
  if (!expectedKey || request.headers.get('x-test-key') !== expectedKey) {
    return NextResponse.json({ error: 'Forbidden' }, { status: 403 });
  }

  await withTx(async (client) => {
    // Lock order must match the dispatcher (dispatch_state row first, then items) or the two deadlock.
    await client.query(
      'UPDATE dispatch_state SET paused = false, seq_counter = 0, urgent_streak = 0 WHERE id = 1',
    );
    await client.query(
      'TRUNCATE TABLE overrides, attempts, item_blobs, items, batches RESTART IDENTITY CASCADE',
    );
  });

  return NextResponse.json({ ok: true });
}
