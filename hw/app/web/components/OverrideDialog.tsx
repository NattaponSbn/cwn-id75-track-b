'use client';

import { useState } from 'react';

const STATUSES = ['OK', 'WARN', 'ALERT', 'INVALID'] as const;
type Status = (typeof STATUSES)[number];

type Props = {
  itemId: string;
  filename: string;
  initialStatus: string;
  onClose: () => void;
  onSaved?: () => void;
};

/** Reviewer dialog for changing an item's final status (G8). */
export default function OverrideDialog({ itemId, filename, initialStatus, onClose, onSaved }: Props) {
  const [status, setStatus] = useState<Status>(
    STATUSES.includes(initialStatus as Status) ? (initialStatus as Status) : 'OK',
  );
  const [reason, setReason] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving) return;
    setSaving(true);
    setError('');
    try {
      const response = await fetch('/api/override', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ itemId, status, reason }),
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => null) as { error?: unknown } | null;
        setError(typeof payload?.error === 'string' ? payload.error : `แก้ผลไม่สำเร็จ (HTTP ${response.status})`);
        return;
      }
      onSaved?.();
      onClose();
    } catch {
      setError('เชื่อมต่อระบบไม่ได้ กรุณาลองอีกครั้ง');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onMouseDown={(event) => {
      if (event.target === event.currentTarget && !saving) onClose();
    }}>
      <form role="dialog" aria-modal="true" aria-labelledby="override-title" onSubmit={submit} className="w-full max-w-md rounded-lg bg-white p-5 shadow-xl">
        <h2 id="override-title" className="mb-4 text-lg font-bold">แก้ผล: {filename}</h2>
        <label className="mb-3 block">สถานะใหม่
          <select data-testid="override-status" value={status} onChange={(event) => setStatus(event.target.value as Status)} className="mt-1 block w-full rounded border p-2">
            {STATUSES.map((value) => <option key={value} value={value}>{value}</option>)}
          </select>
        </label>
        <label className="mb-3 block">เหตุผล
          <textarea data-testid="override-reason" value={reason} onChange={(event) => setReason(event.target.value)} className="mt-1 block w-full rounded border p-2" rows={3} />
        </label>
        {error && <p data-testid="override-error" role="alert" className="mb-3 text-red-700">{error}</p>}
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} disabled={saving} className="rounded border px-3 py-2">ยกเลิก</button>
          <button type="submit" data-testid="override-submit" disabled={saving} className="rounded bg-blue-700 px-3 py-2 text-white">{saving ? 'กำลังบันทึก…' : 'บันทึก'}</button>
        </div>
      </form>
    </div>
  );
}
