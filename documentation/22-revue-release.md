# 22 - Revue d'une release

À chaque nouvelle release de MiniPavi, la skill `minipavi-release` répond à deux questions : tout est-il encore compatible, et quelles nouveautés `site.yaml` pourrait-il proposer ? Elle lit les différences de code de MiniPavi, lance les contrôles, puis rend un rapport. Elle ne modifie rien et attend une décision.

Cette version est écrite pour un petit modèle local, `unsloth/Qwen4-35B-A3B-GGUF:UD-IQ4_XS`, utilisé dans [Pi](https://github.com/badlogic/pi-mono) à travers LiteLLM. Son contexte est limité à environ 67 000 tokens : le script `review.py` lui donne donc les différences par morceaux et garde ses notes sur le disque.

## Lancer une revue

Depuis la racine du dépôt, LiteLLM étant démarré :

```bash
pi --model 'litellm/(local) unsloth/Qwen4-35B-A3B-GGUF:UD-IQ4_XS' '/skill:minipavi-release'
```

Au premier lancement, Pi demande s'il faut faire confiance au dossier : accepter, sinon la skill n'est pas chargée.

S'il n'y a pas de nouvelle release, la skill le dit et s'arrête là.

Pour relire une période passée, l'indiquer après le nom de la skill : `'/skill:minipavi-release revoir de 1.5.1 à 1.6.0'`.

## Ce qu'il faut

- Docker, `python3`, `git`, et `gh` connecté à GitHub.
- Les dépôts `minitel-template` et `nlhomme-minitel` à côté de `docker-minipavi`.
- Le fichier `~/.claude/skills/minipavi-release/reviewed-version`, qui contient la dernière version relue. Il est partagé avec la version de la skill pour Claude Code.

## Où sont les résultats

| Fichier | Contenu |
|---|---|
| `~/.cache/minipavi-review/state.json` | La revue en cours : morceaux, notes, résultats des contrôles |
| `~/.cache/minipavi-review/*.log` | Le détail de chaque contrôle, dont `test.sh` |

Une revue interrompue reprend où elle en était : relancer la même commande. Pour la recommencer à zéro, supprimer `state.json`.

## Ce qu'il faut garder en tête

- Un petit modèle peut se tromper ou oublier une nouveauté. Les faits (« FACTS ») et les résultats des contrôles (« CHECKS ») viennent du script, le reste est l'avis du modèle.
- Aucun contrôle ne voit les écrans : si le dessin de l'émulateur a changé, regarder la page de démonstration en staging.

## Modifier la skill

Après une modification de `review.py`, lancer son contrôle, qui affiche `OK` :

```bash
python3 .agents/skills/minipavi-release/review.py selftest
```
