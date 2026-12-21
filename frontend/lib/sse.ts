export interface SSEEvent {
  event: string;
  data: unknown;
}

/**
 * Incremental SSE parser compatible with fetch() ReadableStream (POST bodies).
 * Handles arbitrary chunk splits, CRLF endings, multi-line data fields, and comments.
 */
export function createSSEParser(onEvent: (ev: SSEEvent) => void) {
  let buffer = "";

  const emitBlock = (block: string) => {
    const lines = block.split(/\r?\n/);
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of lines) {
      if (!line || line.startsWith(":")) continue;
      const idx = line.indexOf(":");
      const field = idx === -1 ? line : line.slice(0, idx);
      let val = idx === -1 ? "" : line.slice(idx + 1);
      if (val.startsWith(" ")) val = val.slice(1);
      if (field === "event") eventName = val;
      else if (field === "data") dataLines.push(val);
    }
    if (dataLines.length === 0) return;
    const raw = dataLines.join("\n");
    try {
      onEvent({ event: eventName, data: JSON.parse(raw) });
    } catch {
      onEvent({ event: eventName, data: raw });
    }
  };

  return {
    feed(chunk: string) {
      buffer += chunk;
      let sepIdx = buffer.search(/\r?\n\r?\n/);
      while (sepIdx !== -1) {
        const match = buffer.match(/\r?\n\r?\n/);
        const sepLen = match ? match[0].length : 2;
        const block = buffer.slice(0, sepIdx);
        buffer = buffer.slice(sepIdx + sepLen);
        if (block.trim()) emitBlock(block);
        sepIdx = buffer.search(/\r?\n\r?\n/);
      }
    },
    flush() {
      if (buffer.trim()) emitBlock(buffer);
      buffer = "";
    },
  };
}

export async function consumeSSE(
  url: string,
  init: RequestInit,
  onEvent: (ev: SSEEvent) => void
): Promise<void> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      msg = body?.detail?.message || body?.detail || body?.error || msg;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  if (!res.body) {
    throw new Error("Empty response stream");
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  const parser = createSSEParser(onEvent);
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      parser.feed(decoder.decode(value, { stream: true }));
    }
    parser.feed(decoder.decode());
    parser.flush();
  } finally {
    reader.releaseLock();
  }
}
