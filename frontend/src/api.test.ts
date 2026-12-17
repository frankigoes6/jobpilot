import { afterEach, describe, expect, it, vi } from "vitest";
import { streamChat } from "./lib/api";
import { etatInitial } from "./lib/store";

describe("streamChat", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("envoie template_cv, template_lettre et reasoning_effort dans le body JSON", async () => {
    let corps = "";
    const fetchMock = vi.fn(async (_url: string, init?: RequestInit) => {
      corps = String(init?.body ?? "");
      return new Response('event: token\ndata: {"texte":"ok"}\n\n', {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    const events: string[] = [];
    await streamChat(
      {
        etat: etatInitial(),
        question: "bonjour",
        niveau: 2,
        template_cv: "compact",
        template_lettre: "moderne",
        reasoning_effort: "medium",
      },
      (ev) => events.push(ev.event),
    );

    expect(fetchMock).toHaveBeenCalledWith("/api/chat", expect.objectContaining({ method: "POST" }));
    const payload = JSON.parse(corps);
    expect(payload.template_cv).toBe("compact");
    expect(payload.template_lettre).toBe("moderne");
    expect(payload.question).toBe("bonjour");
    expect(payload.niveau).toBe(2);
    expect(payload.reasoning_effort).toBe("medium");
    expect(events).toEqual(["token"]);
  });
});
