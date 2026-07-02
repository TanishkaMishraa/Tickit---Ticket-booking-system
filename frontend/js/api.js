/**
 * Thin wrapper around fetch() that:
 *  - prefixes requests with the API base URL
 *  - attaches the JWT from localStorage as a Bearer token
 *  - throws an Error with a `.detail` property on non-2xx responses,
 *    mirroring the FastAPI error body shape ({ detail: "..." })
 */
const api = {
  async request(method, path, { body, params } = {}) {
    let url = CONFIG.API_URL + path;
    if (params) {
      const qs = new URLSearchParams(
        Object.fromEntries(Object.entries(params).filter(([, v]) => v !== undefined && v !== ""))
      ).toString();
      if (qs) url += "?" + qs;
    }

    const headers = { "Content-Type": "application/json" };
    const token = localStorage.getItem("access_token");
    if (token) headers["Authorization"] = "Bearer " + token;

    const res = await fetch(url, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });

    let data = null;
    const text = await res.text();
    if (text) {
      try { data = JSON.parse(text); } catch { data = text; }
    }

    if (!res.ok) {
      const err = new Error((data && data.detail) || `Request failed (${res.status})`);
      err.status = res.status;
      err.detail = data && data.detail;
      throw err;
    }

    return data;
  },

  get(path, opts) { return this.request("GET", path, opts); },
  post(path, body, opts = {}) { return this.request("POST", path, { ...opts, body }); },
  delete(path, opts) { return this.request("DELETE", path, opts); },
};
