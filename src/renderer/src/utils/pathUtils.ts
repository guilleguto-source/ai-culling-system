export const normalizePath = (p: string): string =>
  (p || '').trim().toLowerCase().replace(/\\/g, '/').replace(/\/+$/, '');

export const getFolderName = (p: string, fallback = ''): string =>
  (p || '').replace(/\\/g, '/').split('/').filter(Boolean).pop() || p || fallback;
