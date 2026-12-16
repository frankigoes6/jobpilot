import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { cn } from "../lib/cn";

const composants: Components = {
  a: ({ node, ...props }) => {
    void node;
    return <a {...props} target="_blank" rel="noreferrer noopener" />;
  },
};

export function Markdown({ contenu, curseur = false }: { contenu: string; curseur?: boolean }) {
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
