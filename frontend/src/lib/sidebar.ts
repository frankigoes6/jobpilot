export const CLE_SIDEBAR_REPLIEE = "jobpilot_sidebar_repliee";

export function lireSidebarRepliee(): boolean {
  try {
    if (typeof localStorage === "undefined") return false;
    return localStorage.getItem(CLE_SIDEBAR_REPLIEE) === "1";
  } catch {
    return false;
  }
}

export function sauvegarderSidebarRepliee(repliee: boolean): void {
  try {
    if (typeof localStorage === "undefined") return;
    localStorage.setItem(CLE_SIDEBAR_REPLIEE, repliee ? "1" : "0");
  } catch {
    // stockage indisponible : on continue sans persister
  }
}
