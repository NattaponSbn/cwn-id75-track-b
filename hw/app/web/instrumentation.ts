export async function register() {
  if (process.env.NEXT_RUNTIME === 'nodejs' && process.env.DISPATCHER_ENABLED !== '0') {
    (await import('./lib/dispatcher')).start();
  }
}
