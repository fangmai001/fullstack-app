// 前後端同網域，一律用相對路徑呼叫 /api

export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

const UNSAFE = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])

async function request(path, { method = 'GET', body } = {}) {
  const headers = {}
  if (UNSAFE.has(method)) headers['X-Requested-With'] = 'XMLHttpRequest'
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  return fetch(`/api${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: 'same-origin',
  })
}

async function parse(res) {
  if (!res.ok) {
    let detail
    try {
      detail = (await res.json()).detail
    } catch {
      /* 非 JSON 回應 */
    }
    throw new ApiError(res.status, typeof detail === 'string' ? detail : `請求失敗（HTTP ${res.status}）`)
  }
  return res.status === 204 ? null : res.json()
}

/** 一般 API 呼叫：401 時統一導回登入頁。 */
export async function api(path, options) {
  const res = await request(path, options)
  if (res.status === 401) {
    window.location.assign('/login')
    throw new ApiError(401, '未登入')
  }
  return parse(res)
}

/** 取得目前使用者；未登入回 null（給路由守衛用，不自動導向）。 */
export async function fetchMe() {
  const res = await request('/auth/me')
  if (res.status === 401) return null
  return parse(res)
}

export function logout() {
  return api('/auth/logout', { method: 'POST' })
}

/** 直接 PUT 到 R2 的 presigned URL，回報上傳進度。 */
export function uploadToStorage(url, file, headers, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('PUT', url)
    for (const [k, v] of Object.entries(headers)) xhr.setRequestHeader(k, v)
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total)
    xhr.onload = () =>
      xhr.status >= 200 && xhr.status < 300
        ? resolve()
        : reject(new ApiError(xhr.status, `上傳失敗（HTTP ${xhr.status}）`))
    xhr.onerror = () => reject(new ApiError(0, '上傳失敗，請檢查網路或 R2 CORS 設定'))
    xhr.send(file)
  })
}
