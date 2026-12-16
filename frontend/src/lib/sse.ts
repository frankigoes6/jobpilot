export interface RawSSEEvent {
  event: string;
  data: string;
}

export interface SSEEvent {
  event: string;
  data: unknown;
}

/**
 * Parseur incrémental SSE (format `event: x\ndata: y\n\n`).
 * Tolère les chunks coupés au milieu d'une ligne, d'un \r\n ou d'un caractère UTF-8.
 */
export class SSEParser {
  private buffer = "";
  private decoder = new TextDecoder("utf-8");
  private eventName = "";
  private dataLines: string[] = [];
  private finished = false;

  push(chunk: Uint8Array | string): RawSSEEvent[] {
    if (typeof chunk === "string") {
      this.buffer += chunk;
    } else {
      this.buffer += this.decoder.decode(chunk, { stream: true });
    }
    return this.drain(false);
  }

  /** Termine le flux : traite un éventuel événement final sans ligne vide. */
  finish(): RawSSEEvent[] {
    if (this.finished) return [];
    this.finished = true;
    this.buffer += this.decoder.decode();
    const events = this.drain(true);
    if (this.buffer.length > 0) {
      const ev = this.processLine(this.buffer);
      if (ev) events.push(ev);
      this.buffer = "";
    }
    const dernier = this.dispatch();
    if (dernier) events.push(dernier);
    return events;
  }

  private drain(final: boolean): RawSSEEvent[] {
    const events: RawSSEEvent[] = [];
    let start = 0;
    for (let i = 0; i < this.buffer.length; i++) {
      const ch = this.buffer[i];
      if (ch !== "\n" && ch !== "\r") continue;
      // Un \r en fin de chunk peut être suivi d'un \n dans le chunk suivant.
      if (ch === "\r" && i === this.buffer.length - 1 && !final) break;
      const line = this.buffer.slice(start, i);
      if (ch === "\r" && this.buffer[i + 1] === "\n") i++;
      start = i + 1;
      const ev = this.processLine(line);
      if (ev) events.push(ev);
    }
    this.buffer = this.buffer.slice(start);
    return events;
  }

  private processLine(line: string): RawSSEEvent | null {
    if (line === "") return this.dispatch();
    if (line.startsWith(":")) return null;
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let valeur = colon === -1 ? "" : line.slice(colon + 1);
    if (valeur.startsWith(" ")) valeur = valeur.slice(1);
    if (field === "event") this.eventName = valeur;
    else if (field === "data") this.dataLines.push(valeur);
    return null;
  }

  private dispatch(): RawSSEEvent | null {
    if (this.dataLines.length === 0) {
      this.eventName = "";
      return null;
    }
    const ev: RawSSEEvent = {
      event: this.eventName || "message",
      data: this.dataLines.join("\n"),
    };
    this.eventName = "";
    this.dataLines = [];
    return ev;
  }
}

/** Décode le JSON d'un événement SSE ; renvoie null si illisible. */
export function parseEvenement(raw: RawSSEEvent): SSEEvent | null {
  const texte = raw.data.trim();
  if (texte === "") return { event: raw.event, data: {} };
  try {
    return { event: raw.event, data: JSON.parse(texte) as unknown };
  } catch {
    return null;
  }
}
