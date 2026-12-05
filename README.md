# opsh

Un mini-shell écrit en Python, réalisé dans le cadre du projet semestriel de Systèmes d'Exploitation (UIR/ESIN).

L'idée du projet est de comprendre ce que fait vraiment un terminal quand on tape une commande. Au lieu d'utiliser Bash, on a reconstruit les bases nous-mêmes : lancer des programmes, rediriger leurs entrées et sorties, les relier avec des pipes, gérer les signaux, et même exécuter de petits scripts.

**Auteurs :** Walid Nasr Lyoussi et Lina Bennis, groupe de TPA

## Pour le lancer

```bash
git clone https://github.com/walidlyoussi2007-dev/opsh.git
cd opsh
python3 code/opsh.py
```

Pour exécuter un script, on ajoute son nom à la fin :

```bash
python3 code/opsh.py exemples/test.opsh
```

On quitte avec `quit` ou Ctrl+D.

## Ce qu'on peut faire avec

Les commandes ont des noms différents de Bash, comme demandé dans le sujet. `opsh` les traduit en vraies commandes Linux avant de les lancer.

| opsh | Bash | opsh | Bash |
|---|---|---|---|
| `list` | `ls` | `copy` | `cp` |
| `show` | `cat` | `move` | `mv` |
| `say` | `echo` | `del` | `rm` |
| `path` | `pwd` | `newdir` | `mkdir` |
| | | `newfile` | `touch` |

Quelques commandes sont gérées directement par le shell, sans créer de processus : `go` (pour changer de dossier), `quit`, `export`, `osinfo` (qui affiche « Systèmes d'Exploitation -- UIR/ESIN »), `info` pour l'aide et `past` pour l'historique. Elles doivent être internes parce qu'un processus enfant ne peut pas modifier le dossier courant ou l'environnement de son parent.

Les redirections `>`, `>>` et `<` fonctionnent comme en Bash. Pour enchaîner des commandes, le pipe s'écrit `->` au lieu de `|`, par exemple `show f.txt -> wc -l`. Une commande suivie de `&` tourne en arrière-plan, et Ctrl+C arrête la commande en cours sans fermer le shell.

On peut aussi utiliser des variables (`NOM=Walid`, puis `$NOM` ou `${NOM}`), consulter le code de retour de la dernière commande avec `$?`, le PID de la dernière commande d'arrière-plan avec `$!`, et rendre une variable visible aux programmes avec `export`. La substitution `$(commande)` permet d'insérer le résultat d'une commande dans une autre.

Au démarrage, le shell lit le fichier `~/.opshrc` s'il existe. Les flèches du clavier retrouvent les anciennes commandes (sauvegardées dans `~/.opsh_history`), et la touche Tab complète les noms de commandes et de fichiers.

## Les scripts

Un script est un fichier texte avec une commande par ligne. Il peut contenir des `if`, des `for` et des `while`. Chaque mot-clé (`then`, `do`, `else`, `fi`, `done`) doit être seul sur sa ligne. Une condition est simplement une commande : elle est vraie si elle se termine avec le code 0.

```
n=1
while test $n -le 3
do
  say Tour numero $n
  n=$(expr $n + 1)
done
```

## Un petit exemple

```
opsh> list
opsh> go ..
opsh> say hello > f.txt
opsh> show f.txt -> wc -l
opsh> sleep 10 &
opsh> NOM=$(whoami)
opsh> say Bonjour $NOM
```

## Contenu du dépôt

Le code est dans `code/opsh.py`, avec un script de démonstration dans `exemples/test.opsh`. Le rapport est dans `report.pdf` et la vidéo dans `demo.mp4`.

## Ce qui n'est pas géré

On a préféré le dire clairement plutôt que de le cacher : les guillemets simples n'empêchent pas l'expansion des variables, les `$(...)` imbriqués ne marchent pas, `if`, `for` et `while` ne fonctionnent qu'en mode script, et le contrôle des jobs (`jobs`, `fg`, `bg`) n'est pas implémenté.
