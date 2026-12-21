// /submit — staff only (G12). Server component checks the session; the form is plain HTML
// enhanced by a small inline script so this stays a single file. No client-side size/count
// validation on purpose: the API (G1/G2/G6) decides and the message is shown in submit-error.
import { cookies } from 'next/headers';
import { forbidden, redirect } from 'next/navigation';
import { getSessionUser } from '@/lib/auth';
import { canSubmit } from '@/lib/access';
import NavBar from '@/components/NavBar';

export const dynamic = 'force-dynamic';

const SCRIPT = `
(function () {
  var form = document.getElementById('submit-form');
  var err = document.getElementById('submit-error');
  var btn = document.getElementById('submit-send');
  var files = document.getElementById('submit-files');
  var urgent = document.getElementById('submit-urgent');
  function show(msg) { err.textContent = msg; err.hidden = !msg; }
  form.addEventListener('submit', function (ev) {
    ev.preventDefault();
    show('');
    var fd = new FormData();
    for (var i = 0; i < files.files.length; i++) fd.append('files', files.files[i]);
    fd.append('urgent', urgent.checked ? 'true' : 'false');
    btn.disabled = true;
    fetch('/api/submit', { method: 'POST', body: fd, credentials: 'same-origin' })
      .then(function (res) {
        return res.json().catch(function () { return {}; }).then(function (body) {
          if (res.status === 201) { window.location.href = '/results'; return; }
          var msg = (body && body.error) || ('ส่งงานไม่สำเร็จ (HTTP ' + res.status + ')');
          if (res.status === 429) {
            var s = res.headers.get('Retry-After') || (body && body.retryAfter);
            if (s) msg += ' · รอ ' + s + ' วินาทีแล้วลองใหม่ (Retry-After: ' + s + ')';
          }
          if (res.status === 401) { window.location.href = '/login'; return; }
          show(msg);
        });
      })
      .catch(function () { show('เชื่อมต่อเซิร์ฟเวอร์ไม่ได้'); })
      .then(function () { btn.disabled = false; });
  });
})();
`;

export default async function SubmitPage() {
  const user = await getSessionUser(await cookies());
  if (!user) redirect('/login');

  if (!canSubmit(user)) forbidden();

  return (
    <>
      <NavBar user={user} />
      <div className="mx-auto max-w-2xl p-6">
        <h1 className="mb-4 text-xl font-bold">ส่งรูปตู้แช่ ({user.unit})</h1>
        <form id="submit-form" className="space-y-4">
          <input
            id="submit-files"
            data-testid="submit-files"
            type="file"
            multiple
            accept=".jpg,.jpeg,.png"
          />
          <label className="flex items-center gap-2">
            <input id="submit-urgent" data-testid="submit-urgent" type="checkbox" />
            ด่วน (urgent)
          </label>
          <button
            id="submit-send"
            data-testid="submit-send"
            type="submit"
            className="rounded bg-blue-600 px-4 py-2 text-white disabled:opacity-50"
          >
            ส่ง
          </button>
          <p
            id="submit-error"
            data-testid="submit-error"
            role="alert"
            hidden
            className="text-red-600"
          />
        </form>
        <script dangerouslySetInnerHTML={{ __html: SCRIPT }} />
      </div>
    </>
  );
}
