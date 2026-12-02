export function getApiBase(): string {
  if (typeof window !== 'undefined') {
    // Isolated Staging / QA environment runs on port 3001 with API on port 8001
    if (window.location.port === '3001') {
      return `${window.location.protocol}//${window.location.hostname}:8001`;
    }
    // Production runs on port 3000 with API on port 8000
    if (window.location.port === '3000') {
      return `${window.location.protocol}//${window.location.hostname}:8000`;
    }
  }
  return process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
}

export function getAuthHeaders(): Record<string, string> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  };

  if (typeof window !== 'undefined') {
    const token = localStorage.getItem('b00k5_token') || localStorage.getItem('token');
    const tenantId =
      localStorage.getItem('b00k5_active_tenant_id') ||
      localStorage.getItem('b00k5_tenant_id') ||
      localStorage.getItem('tenant_id');

    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    if (tenantId) {
      headers['X-Tenant-ID'] = tenantId;
    }
  }

  return headers;
}

export async function fetchRawApi(endpoint: string, options: RequestInit = {}): Promise<Response> {
  const baseHeaders = getAuthHeaders();
  
  // If sending FormData, omit Content-Type so browser sets boundary multipart/form-data
  if (options.body instanceof FormData) {
    delete baseHeaders['Content-Type'];
  }

  const headers = {
    ...baseHeaders,
    ...(options.headers || {}),
  };

  const response = await fetch(`${getApiBase()}${endpoint}`, {
    credentials: 'include',
    ...options,
    headers,
  });

  if (!response.ok) {
    let errorDetail = `API request failed with status ${response.status}`;
    try {
      const errJson = await response.json();
      errorDetail = errJson.detail || errorDetail;
    } catch (e) {
      errorDetail = `${errorDetail} (${response.statusText || 'non-JSON response'})`;
    }
    if (response.status === 404 && errorDetail === 'Not Found') {
      errorDetail = `Endpoint not found: ${endpoint}`;
    }
    throw new Error(errorDetail);
  }

  return response;
}

export async function fetchApi(endpoint: string, options: RequestInit = {}) {
  const response = await fetchRawApi(endpoint, options);
  const contentType = response.headers.get('content-type') || '';

  if (contentType.includes('application/json')) {
    return response.json();
  }
  if (contentType.includes('text/')) {
    return response.text();
  }
  return response.blob();
}
