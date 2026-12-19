import type { APIRoute } from 'astro';
import { readFileSync } from 'node:fs';

export const prerender = true;

export const GET: APIRoute = () => {
  const file = new URL('../../../../config/reserved_names.txt', import.meta.url);
  return new Response(readFileSync(file, 'utf8'), {
    headers: { 'Content-Type': 'text/plain; charset=utf-8' },
  });
};
