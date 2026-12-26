/* Staff keys are typed in, kept for this browser tab only, and never built into the app. */
import { useState } from 'react';
import { publicFetchWithHeaders } from './api';

export function useKey(name) {
  const [key, setKey] = useState(() => sessionStorage.getItem(name) || '');
  return [key, (value) => { sessionStorage.setItem(name, value); setKey(value); }];
}

export const operatorFetch = (key, path, body) => publicFetchWithHeaders(`/api/v1/operator${path}`,
  { 'X-Operator-Key': key }, body === undefined ? undefined : { method: 'POST', body });
