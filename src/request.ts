type Api = (path: string, init?: RequestInit) => Promise<any>;

// Invalid success JSON is an unknown result, never a substitute success body.
export async function readApiResponse(response: Response) {
  let body: any;
  try { body = await response.json(); }
  catch {
    throw Object.assign(new Error('伺服器回應異常，請稍後重試。'), {
      status: response.ok ? undefined : response.status,
    });
  }
  if (!response.ok) {
    throw Object.assign(new Error(typeof body?.detail === 'string' ? body.detail : '請確認輸入內容'), {
      status: response.status,
    });
  }
  return body;
}

// Critical save operations must release the UI even if the connection stalls.
// Aborting a request does not prove that the server cancelled its transaction.
export async function requestWithTimeout(api: Api, path: string, init: RequestInit = {}) {
  const controller = new AbortController();
  let timer: ReturnType<typeof setTimeout>;
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => {
      reject(new Error('連線等待逾時，請確認網路後重試。'));
      controller.abort();
    }, 15000);
  });
  try {
    return await Promise.race([api(path, {...init, signal: controller.signal}), timeout]);
  } finally {
    clearTimeout(timer!);
  }
}
