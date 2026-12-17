import type { ReactNode } from "react";
import { APERCUS_CV, APERCUS_LETTRE, type PoliceApercu } from "../lib/templates";
import type { TemplateCv, TemplateLettre } from "../lib/types";

// 1 pt -> 0.6 px dans la miniature : proportions DOCX conservées, texte lisible.
const ECHELLE_PT = 0.6;
const ECHELLE_ESPACE_PT = 0.5;

function px(pt: number): string {
  return `${pt * ECHELLE_PT}px`;
}

function espace(pt: number): string {
  return `${pt * ECHELLE_ESPACE_PT}px`;
}

function marge(margeCm: number): string {
  // Page A4 : 21 cm de large, le padding en % se base sur la largeur.
  return `${(margeCm / 21) * 100}%`;
}

const POLICES: Record<PoliceApercu, string> = {
  sans: 'Calibri, "Segoe UI", Arial, sans-serif',
  serif: "Georgia, 'Times New Roman', serif",
};

function Page({ padding, children }: { padding: string; children: ReactNode }) {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none mx-auto aspect-[210/297] w-full max-w-[160px] select-none overflow-hidden rounded-[2px] border border-encre/20 bg-white text-[#000000] shadow-sm"
    >
      <div className="flex h-full w-full flex-col" style={{ padding, fontFamily: POLICES.sans }}>
        {children}
      </div>
    </div>
  );
}

export function ApercuCv({ template }: { template: TemplateCv }) {
  const spec = APERCUS_CV[template];
  const police = POLICES[spec.police];
  const espaceBloc = espace(spec.espaceApresPt);
  const couleurCoord = spec.coordGris ? "#595959" : spec.accent;
  const styleSection = {
    fontFamily: police,
    fontSize: px(spec.sectionPt),
    fontWeight: 700,
    color: spec.accent,
    marginTop: espaceBloc,
    paddingBottom: spec.filet ? "1px" : 0,
    borderBottom: spec.filet ? `1.5px solid ${spec.accent}` : undefined,
  };

  return (
    <Page padding={marge(spec.margeCm)}>
      <div style={{ fontFamily: police, lineHeight: 1.1 }}>
        <div
          style={{
            fontFamily: police,
            fontSize: px(spec.nomPt),
            fontWeight: 700,
            color: spec.accent,
            lineHeight: 1,
          }}
        >
          Camille Durand
        </div>
        <div
          style={{
            fontFamily: police,
            fontSize: px(spec.titrePt),
            fontWeight: spec.titreGras ? 700 : 400,
            color: spec.titreAccent ? spec.accent : "#000000",
            marginTop: espace(1),
          }}
        >
          Data Analyst
        </div>
        <div
          style={{
            fontFamily: police,
            fontSize: px(spec.coordPt),
            color: couleurCoord,
            marginTop: espace(2),
          }}
        >
          Paris | 06 12 34 56 78 | camille@exemple.fr
        </div>

        <div style={{ ...styleSection, marginTop: `calc(${espace(Math.max(4, spec.espaceApresPt))} + 2%)` }}>
          Expériences
        </div>
        <div style={{ fontSize: px(spec.corpsPt), fontFamily: police, lineHeight: spec.interligne }}>
          <strong>Data Analyst | Acme</strong>
          <div style={{ fontSize: px(spec.corpsPt), color: "#595959", fontStyle: "italic" }}>
            2021 - 2024, Paris
          </div>
        </div>
        <div
          style={{
            fontSize: px(spec.corpsPt),
            fontFamily: police,
            lineHeight: spec.interligne,
            marginTop: espace(Math.max(2, spec.espaceApresPt)),
          }}
        >
          Analyse des ventes et reporting Power BI.
        </div>

        <div style={styleSection}>Compétences</div>
        <div style={{ fontSize: px(spec.corpsPt), fontFamily: police, lineHeight: spec.interligne }}>
          Python, SQL, Power BI
        </div>

        <div style={styleSection}>Formation</div>
        <div style={{ fontSize: px(spec.corpsPt), fontFamily: police, lineHeight: spec.interligne }}>
          Master MIASHS, 2021
        </div>
      </div>
    </Page>
  );
}

export function ApercuLettre({ template }: { template: TemplateLettre }) {
  const spec = APERCUS_LETTRE[template];
  const police = POLICES[spec.police];
  const espaceBloc = espace(spec.espaceApresPt);
  const objetTaille = spec.objetPlusGrand ? spec.corpsPt + 1 : spec.corpsPt;
  const paragraphe = {
    fontFamily: police,
    fontSize: px(spec.corpsPt),
    lineHeight: spec.interligne,
    marginTop: espaceBloc,
  };

  return (
    <Page padding={marge(spec.margeCm)}>
      <div style={{ fontFamily: police, lineHeight: spec.interligne, fontSize: px(spec.corpsPt) }}>
        <div
          style={{
            fontFamily: police,
            fontSize: px(spec.entetePt),
            fontWeight: 700,
            color: spec.accent,
            lineHeight: 1.05,
          }}
        >
          Camille Durand
        </div>
        <div
          style={{
            fontSize: px(Math.max(8, spec.corpsPt - 2)),
            color: "#595959",
            marginTop: espace(2),
            paddingBottom: spec.filet ? "2px" : 0,
            borderBottom: spec.filet ? `1.5px solid ${spec.accent}` : undefined,
          }}
        >
          Offre Data Analyst - Acme
        </div>

        <div
          style={{
            ...paragraphe,
            fontWeight: 700,
            color: spec.objetAccent ? spec.accent : "#000000",
            fontSize: px(objetTaille),
          }}
        >
          Objet : candidature au poste de Data Analyst
        </div>

        <div style={paragraphe}>Madame, Monsieur,</div>

        <div style={paragraphe}>
          Je vous adresse ma candidature au poste de Data Analyst. Mon expérience en analyse de
          données et en reporting me permettra de contribuer à vos projets.
        </div>

        <div
          style={{
            ...paragraphe,
            textAlign: spec.formuleDroite ? "right" : "left",
          }}
        >
          Je vous prie d'agréer, Madame, Monsieur, mes salutations distinguées.
        </div>
      </div>
    </Page>
  );
}
