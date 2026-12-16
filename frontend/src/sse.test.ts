import { describe, expect, it } from "vitest";
import { SSEParser, parseEvenement, type RawSSEEvent } from "./lib/sse";

function tousLesChunks(parser: SSEParser, morceaux: Array<string | Uint8Array>): RawSSEEvent[] {
  const events: RawSSEEvent[] = [];
  for (const m of morceaux) events.push(...parser.push(m));
  events.push(...parser.finish());
  return events;
}

describe("SSEParser", () => {
  it("découpe des événements nommés répartis sur plusieurs chunks", () => {
    const parser = new SSEParser();
    const events = tousLesChunks(parser, [
      'event: statut\ndata: {"texte":"Recherche',
      ' des passages…"}\n\nevent: token\ndata: {"texte":"Bon',
      'jour"}\n\n',
    ]);
    expect(events).toEqual([
      { event: "statut", data: '{"texte":"Recherche des passages…"}' },
      { event: "token", data: '{"texte":"Bonjour"}' },
    ]);
  });

  it("gère un caractère UTF-8 multibyte coupé entre deux chunks binaires", () => {
    const source = 'event: token\ndata: {"texte":"échec : 中文 ✓"}\n\n';
    const octets = new TextEncoder().encode(source);
    const coupure = octets.indexOf(0xc3) + 1; // au milieu du "é"
    const parser = new SSEParser();
    const events = tousLesChunks(parser, [octets.slice(0, coupure), octets.slice(coupure)]);
    expect(events).toHaveLength(1);
    expect(JSON.parse(events[0].data)).toEqual({ texte: "échec : 中文 ✓" });
  });

  it("tolère les fins de ligne CRLF, y compris quand \\r et \\n sont dans deux chunks", () => {
    const parser = new SSEParser();
    const events = tousLesChunks(parser, [
      "event: outil\r",
      "\ndata: {\"nom\":\"rechercher_offres\"}\r\n\r",
      "\nevent: fin\r\ndata: {\"ok\":true}\r\n\r\n",
    ]);
    expect(events).toEqual([
      { event: "outil", data: '{"nom":"rechercher_offres"}' },
      { event: "fin", data: '{"ok":true}' },
    ]);
  });

  it("émet un dernier événement incomplet (sans ligne vide finale) via finish()", () => {
    const parser = new SSEParser();
    expect(parser.push('event: token\ndata: {"texte":"fin"}\n\n')).toHaveLength(1);
    const partiel = parser.push('event: fin\ndata: {"etat":null}');
    expect(partiel).toHaveLength(0);
    expect(parser.finish()).toEqual([{ event: "fin", data: '{"etat":null}' }]);
    expect(parser.finish()).toEqual([]);
  });

  it("ignore les commentaires, joint plusieurs lignes data et nomme 'message' par défaut", () => {
    const parser = new SSEParser();
    const events = tousLesChunks(parser, [
      ": keep-alive\ndata: ligne 1\ndata: ligne 2\n\n",
      "event: vide\n\n",
    ]);
    expect(events).toEqual([{ event: "message", data: "ligne 1\nligne 2" }]);
  });

  it("parseEvenement décode le JSON et renvoie null si illisible", () => {
    expect(parseEvenement({ event: "token", data: '{"texte":"a"}' })).toEqual({
      event: "token",
      data: { texte: "a" },
    });
    expect(parseEvenement({ event: "token", data: "pas du json" })).toBeNull();
    expect(parseEvenement({ event: "erreur", data: "" })).toEqual({
      event: "erreur",
      data: {},
    });
  });
});
