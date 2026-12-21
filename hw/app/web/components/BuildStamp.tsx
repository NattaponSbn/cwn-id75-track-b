/** Server rendered build and runtime identity shown at the bottom of each page. */
export default function BuildStamp() {
  const tag = process.env.STUDENT_TAG ?? '';
  const mode = process.env.AI_MODE ?? 'mock';
  const commit = (process.env.GIT_COMMIT ?? 'dev').slice(0, 7);
  // Keep seconds only, and always label the timestamp as UTC.
  const utc = new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');
  const parts = [tag, mode, commit, utc];

  if (mode === 'gpu' && process.env.VAST_INSTANCE_ID) {
    parts.push(process.env.VAST_INSTANCE_ID);
  }

  return <footer data-testid="build-stamp">{parts.join(' · ')}</footer>;
}
