#!/usr/bin/env bash
# 1er janv. 2027 : une copie par jour des résultats d'EYE (V1, V2, V3), les dix derniers jours gardés.
# Branche eye-copies, toujours un seul commit ; son message dit le jour et le nombre de copies : les autres passages de la journée s'arrêtent après l'avoir lu.
# Chaque copie est la branche eye-data entière : de quoi repartir d'un jour précis. Rien n'est repris tout seul.
set -euo pipefail
J=$(TZ=Europe/Paris date +%F); R=${RUNNER_TEMP:-/tmp}; DOS=${1:-eye}
dit(){ printf '{"j":"%s","n":%d}\n' "$1" "$2" > "$DOS/copies.json"; echo "copies : $2 jour(s), dernière $1"; }
M=${COPIES_MSG-$(gh api "repos/${GITHUB_REPOSITORY:-}/commits/eye-copies" --jq .commit.message 2>/dev/null || true)}
if [[ $M =~ ^copies\ ([0-9]{4}-[0-9]{2}-[0-9]{2})\ ([0-9]+)$ ]]; then
  if [ "${BASH_REMATCH[1]}" = "$J" ]; then dit "$J" "${BASH_REMATCH[2]}"; exit 0; fi
fi
export GIT_INDEX_FILE="$R/index-copies"; rm -f "$GIT_INDEX_FILE"
c=0; git ls-remote --exit-code --heads origin eye-copies > /dev/null || c=$?
if [ "$c" = 0 ]; then git fetch -q --depth 1 origin eye-copies; git read-tree FETCH_HEAD
elif [ "$c" = 2 ]; then git read-tree --empty
else echo "branche eye-copies illisible (code $c) : rien n'est changé"; exit 1; fi
git fetch -q --depth 1 origin eye-data
git archive --format=tar FETCH_HEAD | gzip -9n > "$R/$J.tar.gz"
tar -tzf "$R/$J.tar.gz" > "$R/copie-liste.txt"
for f in etat.json.gz eye.json v2.json v3.json; do grep -qx "$f" "$R/copie-liste.txt" || { echo "copie incomplète ($f) : rien n'est changé"; exit 1; }; done
git update-index --add --cacheinfo "100644,$(git hash-object -w "$R/$J.tar.gz"),$J.tar.gz"
git ls-files | sort | head -n -10 > "$R/copie-vieux.txt"; while read -r f; do git update-index --force-remove "$f"; done < "$R/copie-vieux.txt"
n=$(git ls-files | wc -l)
c=$(git commit-tree "$(git write-tree)" -m "copies $J $n")
for k in 1 2 3; do if git push -qf origin "$c:refs/heads/eye-copies"; then dit "$J" "$n"; exit 0; fi; sleep $((k*6)); done
exit 1
