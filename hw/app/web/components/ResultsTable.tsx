'use client';

import { useEffect, useState } from 'react';

export type ResultRow = {
  id: string;
  filename: string;
  unit: string;
  urgent: boolean;
  status: string;
  originalStatus: string;
  seq: string;
  attempts: number;
  upstream: string;
  requestId: string;
  // ShopSnap fields returned by /api/results. Optional because the SSR page
  // still supplies its pre-migration shape until that page is updated.
  imageShortSide?: number | null;
  category?: string | null;
  gender?: string | null;
  colour?: string | null;
  confPct?: number | null;
  descLen?: number | null;
  // Legacy SSR fields; retained only for structural compatibility.
  cola?: number | null;
  fanta?: number | null;
  sprite?: number | null;
};

type Props = { initialRows: ResultRow[]; canOverride: boolean };
const statuses = ['OK', 'WARN', 'ALERT', 'INVALID'] as const;

export default function ResultsTable({ initialRows, canOverride }: Props) {
  const [rows, setRows] = useState(initialRows);
  const [selected, setSelected] = useState<ResultRow | null>(null);
  const [status, setStatus] = useState<(typeof statuses)[number]>('OK');
  const [reason, setReason] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;
    const refresh = async () => {
      try {
        const response = await fetch('/api/results', { cache: 'no-store' });
        if (response.status === 401 || response.status === 403) return;
        if (!response.ok) return;
        const body: unknown = await response.json();
        const next = Array.isArray(body) ? body : (body as { rows?: unknown })?.rows;
        if (active && Array.isArray(next)) setRows(next as ResultRow[]);
      } catch {
        // Keep the last server-rendered rows while the network is unavailable.
      }
    };
    const timer = window.setInterval(refresh, 2000);
    return () => { active = false; window.clearInterval(timer); };
  }, []);

  function openOverride(row: ResultRow) {
    setSelected(row);
    setStatus(statuses.includes(row.status as (typeof statuses)[number]) ? row.status as (typeof statuses)[number] : 'OK');
    setReason('');
    setError('');
  }

  async function submitOverride(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || saving) return;
    setSaving(true);
    setError('');
    try {
      const response = await fetch('/api/override', {
        method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ itemId: selected.id, status, reason }),
      });
      const body = await response.json().catch(() => ({}));
      if (!response.ok) {
        setError(typeof body.error === 'string' ? body.error : `แก้ผลไม่สำเร็จ (${response.status})`);
        return;
      }
      setRows((current) => current.map((row) => row.id === selected.id ? { ...row, status } : row));
      setSelected(null);
    } catch {
      setError('เชื่อมต่อเซิร์ฟเวอร์ไม่ได้ กรุณาลองอีกครั้ง');
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <div className="overflow-x-auto">
        <table className="w-full border-collapse bg-white text-left text-sm">
          <thead><tr>
            {['ไฟล์', 'เขต', 'ด่วน', 'สถานะ', 'สถานะเดิม', 'ลำดับ', 'ครั้ง', 'Upstream', 'Request ID', 'category', 'gender', 'colour', 'conf_pct', 'desc_len', ...(canOverride ? ['แก้ผล'] : [])].map((label) => <th key={label} className="border-b p-2">{label}</th>)}
          </tr></thead>
          <tbody>{rows.map((row) => (
            <tr key={row.id} data-testid="result-row" data-item={row.filename} data-unit={row.unit}
              data-urgent={String(row.urgent)} data-status={row.status} data-original-status={row.originalStatus}
              data-seq={row.seq} data-attempts={String(row.attempts)} data-upstream={row.upstream}
              data-request-id={row.requestId} data-category={row.category ?? ''} data-gender={row.gender ?? ''}
              data-colour={row.colour ?? ''} data-conf-pct={row.confPct == null ? '' : String(row.confPct)}
              data-desc-len={row.descLen == null ? '' : String(row.descLen)} className="border-b align-top">
              <td className="p-2">{row.filename}</td><td className="p-2">{row.unit}</td>
              <td className="p-2">{row.urgent ? 'ใช่' : 'ไม่'}</td><td className="p-2">{row.status}</td>
              <td className="p-2">{row.originalStatus}</td><td className="p-2">{row.seq}</td>
              <td className="p-2">{row.attempts}</td><td className="p-2">{row.upstream}</td><td className="p-2">{row.requestId}</td>
              <td className="p-2">{row.category ?? '—'}</td><td className="p-2">{row.gender ?? '—'}</td>
              <td className="p-2">{row.colour ?? '—'}</td><td className="p-2">{row.confPct ?? '—'}</td>
              <td className="p-2">{row.descLen ?? '—'}</td>
              {canOverride && <td className="p-2">{statuses.includes(row.status as (typeof statuses)[number]) && <button type="button" data-testid="override-open" onClick={() => openOverride(row)} className="rounded border px-2 py-1">แก้ผล</button>}</td>}
            </tr>
          ))}</tbody>
        </table>
        {rows.length === 0 && <p className="p-4 text-gray-600">ยังไม่มีรายการ</p>}
      </div>
      {selected && <div role="dialog" aria-modal="true" aria-labelledby="override-title" className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
        <form onSubmit={submitOverride} className="w-full max-w-md rounded-lg bg-white p-5 shadow-xl">
          <h2 id="override-title" className="mb-4 text-lg font-bold">แก้ผล: {selected.filename}</h2>
          <label className="mb-3 block">สถานะใหม่
            <select data-testid="override-status" value={status} onChange={(event) => setStatus(event.target.value as (typeof statuses)[number])} className="mt-1 block w-full rounded border p-2">
              {statuses.map((value) => <option key={value}>{value}</option>)}
            </select>
          </label>
          <label className="mb-3 block">เหตุผล
            <textarea data-testid="override-reason" value={reason} onChange={(event) => setReason(event.target.value)} className="mt-1 block w-full rounded border p-2" rows={3} />
          </label>
          {error && <p data-testid="override-error" role="alert" className="mb-3 text-red-700">{error}</p>}
          <div className="flex justify-end gap-2"><button type="button" onClick={() => setSelected(null)} className="rounded border px-3 py-2">ยกเลิก</button>
            <button type="submit" data-testid="override-submit" disabled={saving} className="rounded bg-blue-700 px-3 py-2 text-white">{saving ? 'กำลังบันทึก…' : 'บันทึก'}</button></div>
        </form>
      </div>}
    </>
  );
}
