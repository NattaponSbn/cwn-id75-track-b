import { describe, expect, it } from 'vitest';
import { nextPickUrgent } from '../lib/rules';

type QueuedItem = { id: string; urgent: boolean };

/** Small in-memory model of the dispatcher's queue choice (DESIGN §6.3). */
function drain(urgentCount: number, normalCount: number): string[] {
  const urgent = Array.from({ length: urgentCount }, (_, i) => ({ id: `U${i + 1}`, urgent: true }));
  const normal = Array.from({ length: normalCount }, (_, i) => ({ id: `N${i + 1}`, urgent: false }));
  const done: string[] = [];
  let streak = 0;

  while (urgent.length || normal.length) {
    const takeUrgent = nextPickUrgent({
      urgentWaiting: urgent.length > 0,
      normalWaiting: normal.length > 0,
      streak,
    });
    const item: QueuedItem | undefined = takeUrgent ? urgent.shift() : normal.shift();
    if (!item) throw new Error('queue choice selected an empty queue');
    done.push(item.id);
    streak = item.urgent ? streak + 1 : 0;
  }

  return done;
}

describe('dispatcher queue order (G4)', () => {
  it('uses a 4:1 urgent-to-normal pattern while both queues have work', () => {
    const done = drain(10, 10);
    expect(done).toEqual([
      'U1', 'U2', 'U3', 'U4', 'N1',
      'U5', 'U6', 'U7', 'U8', 'N2',
      'U9', 'U10', 'N3', 'N4', 'N5', 'N6', 'N7', 'N8', 'N9', 'N10',
    ]);
    expect(done.indexOf('N3') + 1).toBe(13);
  });

  it('continues picking urgent items when no normal item is waiting', () => {
    expect(drain(6, 0)).toEqual(['U1', 'U2', 'U3', 'U4', 'U5', 'U6']);
  });
});
