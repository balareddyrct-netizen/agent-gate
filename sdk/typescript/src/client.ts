export interface UploadReportOptions {
  baseUrl: string;
  apiKey: string;
  report: Record<string, unknown>;
}

export async function uploadReport(opts: UploadReportOptions): Promise<{ run_id?: string; ok: boolean }> {
  const url = `${opts.baseUrl.replace(/\/$/, "")}/api/reports/upload`;
  const resp = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${opts.apiKey}`,
    },
    body: JSON.stringify(opts.report),
  });
  if (!resp.ok) {
    throw new Error(`AgentGate upload failed (${resp.status}): ${await resp.text()}`);
  }
  const data = (await resp.json()) as { run_id?: string };
  return { ok: true, run_id: data.run_id };
}
