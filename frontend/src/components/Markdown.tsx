import { Fragment, cloneElement, createElement, isValidElement, useMemo, type ReactElement, type ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { cn } from "../lib/cn";
import { segmenterTexte } from "../lib/offres";
import type { OffreSource } from "../lib/types";
import { OffreBadge } from "./OffreBadge";

const BALISES_IGNOREES = new Set(["a", "code", "pre", "kbd", "script", "style"]);

function transformerEnfants(enfants: ReactNode, offres: OffreSource[], cle: string): ReactNode {
  if (typeof enfants === "string") {
    const segments = segmenterTexte(enfants, offres);
    if (segments.length === 1 && segments[0].type === "texte") return enfants;
    return segments.map((seg, i) =>
      seg.type === "offre" && seg.offre ? (
        <OffreBadge key={`${cle}-${i}`} code={seg.texte} offre={seg.offre} />
      ) : (
        <Fragment key={`${cle}-${i}`}>{seg.texte}</Fragment>
      ),
    );
  }
  if (Array.isArray(enfants)) {
    return enfants.map((enfant, i) => transformerEnfants(enfant, offres, `${cle}-${i}`));
  }
  if (isValidElement(enfants)) {
    const type = enfants.type;
    if (typeof type === "string" && !BALISES_IGNOREES.has(type)) {
      const props = enfants.props as { children?: ReactNode };
      if (props.children !== undefined) {
        return cloneElement(enfants as ReactElement<{ children?: ReactNode }>, {
          children: transformerEnfants(props.children, offres, `${cle}-${type}`),
        });
      }
    }
  }
  return enfants;
}

type Balise = "p" | "li" | "td" | "th" | "h1" | "h2" | "h3" | "h4" | "h5" | "h6";

const composantsBase: Components = {
  a: ({ node, ...props }) => {
    void node;
    return <a {...props} target="_blank" rel="noreferrer noopener" />;
  },
};

function creerComposants(offres: OffreSource[]): Components {
  const avecOffres = (Tag: Balise) => {
    return function ComposantAvecOffres({
      node,
      children,
    }: {
      node?: unknown;
      children?: ReactNode;
    }) {
      void node;
      return createElement(Tag, null, transformerEnfants(children, offres, Tag));
    };
  };
  return {
    ...composantsBase,
    p: avecOffres("p"),
    li: avecOffres("li"),
    td: avecOffres("td"),
    th: avecOffres("th"),
    h1: avecOffres("h1"),
    h2: avecOffres("h2"),
    h3: avecOffres("h3"),
    h4: avecOffres("h4"),
    h5: avecOffres("h5"),
    h6: avecOffres("h6"),
  };
}

export function Markdown({
  contenu,
  curseur = false,
  offres,
}: {
  contenu: string;
  curseur?: boolean;
  offres?: OffreSource[];
}) {
  const composants = useMemo(
    () => (offres && offres.length > 0 ? creerComposants(offres) : composantsBase),
    [offres],
  );
  if (!contenu) {
    return curseur ? (
      <span className="markdown-curseur" aria-hidden="true">
        ▍
      </span>
    ) : null;
  }
  return (
    <div className={cn("markdown", curseur && "markdown-streaming")}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={composants}>
        {contenu}
      </ReactMarkdown>
    </div>
  );
}
