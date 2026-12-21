import { beforeEach, describe, expect, it, vi } from 'vitest';
import { NextRequest } from 'next/server';

const { getSessionUser } = vi.hoisted(() => ({ getSessionUser: vi.fn() }));
vi.mock('../lib/auth', () => ({ getSessionUser }));

import {
  canOverride,
  canReport,
  canSubmit,
  canTelemetry,
  requireUser,
  visibleUnits,
  type AccessUser,
} from '../lib/access';

const staff1: AccessUser = { role: 'staff', unit: 'U1' };
const staff2: AccessUser = { role: 'staff', unit: 'U2' };
const reviewer1: AccessUser = { role: 'reviewer', unit: null };
const admin1: AccessUser = { role: 'admin', unit: null };

describe('G12 role access', () => {
  it('limits staff2 to U2 and denies submission-adjacent reviewer/admin permissions', () => {
    expect(visibleUnits(staff2)).toEqual(['U2']);
    expect(visibleUnits(staff2)).not.toContain('U1');
    expect(canSubmit(staff2)).toBe(true);
    expect(canOverride(staff2)).toBe(false);
    expect(canReport(staff2)).toBe(false);
    expect(canTelemetry(staff2)).toBe(false);
  });

  it('allows reviewer1 to see both units, override results, and view reports', () => {
    expect(visibleUnits(reviewer1)).toEqual(['U1', 'U2']);
    expect(canSubmit(reviewer1)).toBe(false);
    expect(canOverride(reviewer1)).toBe(true);
    expect(canReport(reviewer1)).toBe(true);
    expect(canTelemetry(reviewer1)).toBe(false);
  });

  it('denies admin1 submission and overrides while allowing telemetry', () => {
    expect(visibleUnits(admin1)).toEqual([]);
    expect(canSubmit(admin1)).toBe(false);
    expect(canOverride(admin1)).toBe(false);
    expect(canReport(admin1)).toBe(false);
    expect(canTelemetry(admin1)).toBe(true);
  });

  it('denies staff1 access to telemetry', () => {
    expect(visibleUnits(staff1)).toEqual(['U1']);
    expect(canTelemetry(staff1)).toBe(false);
  });

  it('returns 401 without a session and 403 when the role check fails', async () => {
    const req = new NextRequest('http://localhost/api/test');
    getSessionUser.mockResolvedValueOnce(null);
    const anonymous = await requireUser(req, () => true);
    expect('response' in anonymous && (anonymous as any).response.status).toBe(401);

    getSessionUser.mockResolvedValueOnce({ id: 1, username: 'staff1', ...staff1 });
    const forbidden = await requireUser(req, canTelemetry);
    expect('response' in forbidden && (forbidden as any).response.status).toBe(403);
  });
});
