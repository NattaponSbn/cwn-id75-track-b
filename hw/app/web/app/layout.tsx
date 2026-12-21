import type { ReactNode } from 'react';
import './globals.css';

// build-stamp ต้องแสดงเวลา UTC ปัจจุบันของเซิร์ฟเวอร์ ทุกหน้าจึงต้อง render ตอน request
export const dynamic = 'force-dynamic';

export const metadata = {
  title: 'ShopSnap',
  description: 'ตรวจสต็อกตู้แช่น้ำอัดลมจากภาพถ่าย',
};

function buildStamp(): string {
  const tag = process.env.STUDENT_TAG ?? '';
  const mode = process.env.AI_MODE ?? 'mock';
  const commit = (process.env.GIT_COMMIT ?? 'dev').slice(0, 7);
  const utc = new Date().toISOString();
  const parts = [tag, mode, commit, utc];
  // โหมด gpu แสดง instance id ของ Vast.ai ด้วย (ไม่แสดงตัวแปรโหมดทดสอบ)
  if (mode === 'gpu' && process.env.VAST_INSTANCE_ID) {
    parts.push(process.env.VAST_INSTANCE_ID);
  }
  return parts.join(' · ');
}

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="th">
      <body>
        <nav aria-label="เมนูหลัก">
          <a href="/submit">ส่งงาน</a> <a href="/results">ผล</a> <a href="/report">รายงาน</a>{' '}
          <a href="/telemetry">สถานะระบบ</a>
        </nav>
        <main>{children}</main>
        <footer data-testid="build-stamp">{buildStamp()}</footer>
      </body>
    </html>
  );
}
