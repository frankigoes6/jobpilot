import type { TemplateCv, TemplateLettre } from "./types";

export type PoliceApercu = "sans" | "serif";

export interface ApercuCvSpec {
  description: string;
  police: PoliceApercu;
  accent: string;
  margeCm: number;
  nomPt: number;
  titrePt: number;
  corpsPt: number;
  titreGras: boolean;
  titreAccent: boolean;
  coordGris: boolean;
  coordPt: number;
  sectionPt: number;
  filet: boolean;
  interligne: number;
  espaceApresPt: number;
}

export interface ApercuLettreSpec {
  description: string;
  police: PoliceApercu;
  accent: string;
  margeCm: number;
  entetePt: number;
  corpsPt: number;
  interligne: number;
  espaceApresPt: number;
  filet: boolean;
  objetAccent: boolean;
  objetPlusGrand: boolean;
  formuleDroite: boolean;
}

export const APERCUS_CV: Record<TemplateCv, ApercuCvSpec> = {
  ats: {
    description: "Lisible par les ATS",
    police: "sans",
    accent: "#000000",
    margeCm: 2.0,
    nomPt: 15,
    titrePt: 12,
    corpsPt: 11,
    titreGras: true,
    titreAccent: false,
    coordGris: false,
    coordPt: 11,
    sectionPt: 12,
    filet: false,
    interligne: 1.0,
    espaceApresPt: 3,
  },
  moderne: {
    description: "Titres bleus et filets",
    police: "sans",
    accent: "#1F4E79",
    margeCm: 2.0,
    nomPt: 22,
    titrePt: 15,
    corpsPt: 10.5,
    titreGras: true,
    titreAccent: true,
    coordGris: true,
    coordPt: 10.5,
    sectionPt: 14,
    filet: true,
    interligne: 1.08,
    espaceApresPt: 4,
  },
  compact: {
    description: "Une page dense",
    police: "sans",
    accent: "#000000",
    margeCm: 1.2,
    nomPt: 12,
    titrePt: 11,
    corpsPt: 9,
    titreGras: false,
    titreAccent: false,
    coordGris: true,
    coordPt: 8.5,
    sectionPt: 11,
    filet: false,
    interligne: 1.0,
    espaceApresPt: 0,
  },
};

export const APERCUS_LETTRE: Record<TemplateLettre, ApercuLettreSpec> = {
  classique: {
    description: "Serif, mise en page formelle",
    police: "serif",
    accent: "#000000",
    margeCm: 2.5,
    entetePt: 13,
    corpsPt: 11,
    interligne: 1.15,
    espaceApresPt: 8,
    filet: false,
    objetAccent: false,
    objetPlusGrand: false,
    formuleDroite: true,
  },
  moderne: {
    description: "Accent bleu et filet",
    police: "sans",
    accent: "#1F4E79",
    margeCm: 2.0,
    entetePt: 18,
    corpsPt: 10.5,
    interligne: 1.15,
    espaceApresPt: 8,
    filet: true,
    objetAccent: true,
    objetPlusGrand: true,
    formuleDroite: false,
  },
  compact: {
    description: "Format court et serré",
    police: "sans",
    accent: "#000000",
    margeCm: 1.2,
    entetePt: 11,
    corpsPt: 9.5,
    interligne: 1.0,
    espaceApresPt: 2,
    filet: false,
    objetAccent: false,
    objetPlusGrand: false,
    formuleDroite: false,
  },
};
