#!/usr/bin/env bash
# Crée le dépôt GitHub privé (si besoin) et pousse la branche main.
#
# Le token n'est JAMAIS écrit dans le dépôt : il est lu dans l'environnement.
#
#   GITHUB_TOKEN=github_pat_xxx ./scripts/publier_github.sh jobpilot
#
# Le token doit avoir le droit de créer un dépôt (fine-grained : "Administration"
# en écriture, ou classic : scope "repo"). Ne pas coller le token dans le chat.

set -euo pipefail

NOM="${1:-jobpilot}"
TOKEN="${GITHUB_TOKEN:-${GH_TOKEN:-}}"

if [[ -z "$TOKEN" ]]; then
  echo "ERREUR : GITHUB_TOKEN (ou GH_TOKEN) absent de l'environnement." >&2
  echo "Créer un token fine-grained, puis :" >&2
  echo "  GITHUB_TOKEN=... ./scripts/publier_github.sh $NOM" >&2
  exit 1
fi

API="https://api.github.com"
AUTH=(-H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.github+json" \
      -H "X-GitHub-Api-Version: 2022-11-28" -H "User-Agent: jobpilot")

UTILISATEUR=$(curl -fsS "${AUTH[@]}" "$API/user" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["login"])')

echo "Compte GitHub : $UTILISATEUR"
echo "Dépôt cible  : $UTILISATEUR/$NOM (privé)"

CODE=$(curl -sS -o /tmp/jobpilot_repo.json -w "%{http_code}" \
  -X POST "${AUTH[@]}" "$API/user/repos" \
  -d "{\"name\":\"$NOM\",\"private\":true,\"description\":\"JobPilot — assistant de candidature mesuré (projet académique IA générative)\",\"has_issues\":true,\"has_wiki\":false}")

case "$CODE" in
  201) echo "✅ dépôt créé" ;;
  422) echo "ℹ️  dépôt déjà existant, on continue" ;;
  *)   echo "ERREUR API GitHub ($CODE) :" >&2; cat /tmp/jobpilot_repo.json >&2; exit 1 ;;
esac

git remote remove origin 2>/dev/null || true
git remote add origin "git@github.com:$UTILISATEUR/$NOM.git"
git push -u origin main

echo "✅ poussé sur git@github.com:$UTILISATEUR/$NOM.git"
