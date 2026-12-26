const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');
const GUEST_KEY = 'parkvision-guest-capability-v1';

async function readResponse(response) {
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw Object.assign(new Error(data?.error?.message || data?.detail || `Spacesync API request failed (${response.status}).`), {
      status: response.status, code: data?.error?.code,
    });
  }
  return data;
}

function connectionError(error) {
  if (error instanceof TypeError || error?.name === 'AbortError') {
    return new Error('Cannot reach the Spacesync backend. Start FastAPI on port 8000 and check the API URL/proxy.');
  }
  return error;
}

async function createGuestSession() {
  let response;
  try { response = await fetch(`${API_BASE}/api/v1/guest-sessions`, { method: 'POST', cache: 'no-store' }); }
  catch (error) { throw connectionError(error); }
  const data = await readResponse(response);
  if (!data?.guest_token || !data?.guest_session_id) throw new Error('The backend did not return a valid guest session.');
  try { localStorage.setItem(GUEST_KEY, data.guest_token); }
  catch { throw new Error('Browser storage is disabled; enable it to start a guest parking session.'); }
  return data.guest_token;
}

export async function getGuestToken() {
  try {
    const saved = localStorage.getItem(GUEST_KEY);
    return saved || await createGuestSession();
  } catch (error) { throw connectionError(error); }
}

export async function publicFetch(path) {
  try { return await readResponse(await fetch(`${API_BASE}${path}`, { cache: 'no-store' })); }
  catch (error) { throw connectionError(error); }
}

export async function publicFetchWithHeaders(path, headers, { method = 'GET', body } = {}) {
  try {
    return await readResponse(await fetch(`${API_BASE}${path}`, {
      method, cache: 'no-store',
      headers: { ...headers, ...(body ? { 'Content-Type': 'application/json' } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    }));
  } catch (error) { throw connectionError(error); }
}

// Demo workflow endpoints use an isolated in-memory store and intentionally do
// not create a Firebase guest capability or send Firebase credentials.
export async function demoFetch(path, options = {}) {
  try {
    const response = await fetch(`${API_BASE}/api/v1/demo${path}`, {
      ...options,
      cache: 'no-store',
      headers: {
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...options.headers,
      },
    });
    return response.status === 204 ? null : await readResponse(response);
  } catch (error) { throw connectionError(error); }
}

export async function customerFetch(path, options = {}) {
  let guestToken = await getGuestToken();
  for (let attempt = 0; attempt < 2; attempt += 1) {
    let response;
    try {
      response = await fetch(`${API_BASE}${path}`, {
        ...options,
        cache: 'no-store',
        headers: {
          ...(options.body ? { 'Content-Type': 'application/json' } : {}),
          ...options.headers,
          'X-ParkVision-Guest': guestToken,
        },
      });
    } catch (error) { throw connectionError(error); }
    try { return response.status === 204 ? null : await readResponse(response); }
    catch (error) {
      if (attempt === 0 && error.status === 401 && error.code === 'unauthorized') {
        localStorage.removeItem(GUEST_KEY);
        guestToken = await createGuestSession();
        continue;
      }
      throw error;
    }
  }
  throw new Error('Could not validate the guest session. Please retry.');
}
