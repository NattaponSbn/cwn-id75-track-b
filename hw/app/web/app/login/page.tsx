'use client';
// /login — testids: login-username · login-password · login-submit · login-error (shown on 401).
import { useState, type FormEvent } from 'react';

export default function LoginPage() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
        credentials: 'same-origin',
      });
      if (res.ok) {
        // "/" redirects by role (staff→/submit, reviewer→/results, admin→/telemetry)
        window.location.assign('/');
        return;
      }
      if (res.status === 401) setError('ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง');
      else setError(`เข้าสู่ระบบไม่สำเร็จ (${res.status})`);
    } catch {
      setError('เชื่อมต่อเซิร์ฟเวอร์ไม่ได้');
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-[70vh] max-w-md items-center justify-center p-6">
      <form onSubmit={onSubmit} className="w-full space-y-4 rounded-2xl border border-slate-200 bg-white p-8 shadow-lg">
        <div className="flex flex-col items-center text-center">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/logo.png" alt="ShopSnap" className="mb-3 h-16 w-16 rounded-2xl" />
          <h1 className="text-2xl font-bold text-slate-900">เข้าสู่ระบบ ShopSnap</h1>
        </div>
        <label className="block text-sm font-medium text-slate-700">
          ชื่อผู้ใช้
          <input
            data-testid="login-username"
            name="username"
            autoComplete="username"
            required
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
          />
        </label>
        <label className="block text-sm font-medium text-slate-700">
          รหัสผ่าน
          <input
            data-testid="login-password"
            name="password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
          />
        </label>
        {error && (
          <p data-testid="login-error" role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
            {error}
          </p>
        )}
        <button
          data-testid="login-submit"
          type="submit"
          disabled={busy}
          className="w-full rounded-lg bg-sky-700 px-4 py-2 font-semibold text-white disabled:opacity-60"
        >
          เข้าสู่ระบบ
        </button>
      </form>
    </main>
  );
}
