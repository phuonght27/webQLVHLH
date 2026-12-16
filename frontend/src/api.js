let csrf = "";
function formatError(value) {
  if (typeof value === "string") return value;
  if (Array.isArray(value)) return value.map(formatError).join(" ");
  if (value && typeof value === "object")
    return value.message || Object.values(value).map(formatError).join(" ");
  return "Không thể thực hiện thao tác.";
}
export async function api(path, body, method) {
  const response = await fetch("/api/" + path, {
    method: method || (body ? "POST" : "GET"),
    credentials: "same-origin",
    headers:
      body instanceof FormData
        ? { "X-CSRFToken": csrf }
        : { "Content-Type": "application/json", "X-CSRFToken": csrf },
    body: body
      ? body instanceof FormData
        ? body
        : JSON.stringify(body)
      : undefined,
  });
  const d = await response
    .json()
    .catch(() => ({ error: "Máy chủ không trả về dữ liệu hợp lệ." }));
  if (!response.ok) {
    const error = new Error(formatError(d.error));
    error.code = d.code;
    if (d.error && typeof d.error === "object" && !Array.isArray(d.error)) {
      error.fieldErrors = Object.fromEntries(
        Object.entries(d.error).map(([field, value]) => [field, formatError(value)]),
      );
    }
    throw error;
  }
  if (d.csrf) csrf = d.csrf;
  return d;
}


export async function downloadApi(path, body, method = 'POST') {
 const response=await fetch('/api/'+path,{method,credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRFToken':csrf},body:method==='GET'?undefined:JSON.stringify(body)});
 if(!response.ok){const result=await response.json().catch(()=>({error:'Không tải được bản sao lưu.'}));throw new Error(formatError(result.error));}
 const blob=await response.blob(),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=response.headers.get('Content-Disposition')?.match(/filename="?([^";]+)/)?.[1]||'backup.zip';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);
}
