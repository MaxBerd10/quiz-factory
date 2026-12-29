const csrf = () => (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || "";

export async function get(url) {
  const r = await fetch(url, { credentials: "same-origin" });
  if (!r.ok) throw new Error(`Request failed (${r.status})`);
  return r.json();
}

export async function post(url, body = {}) {
  const r = await fetch(url, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`Request failed (${r.status})`);
  return r.json();
}
