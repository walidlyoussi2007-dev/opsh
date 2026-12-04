import os
import signal

signal.signal(signal.SIGINT, signal.SIG_IGN)

# traduction opsh -> vraie commande Linux
ALIAS = {
    "list": "ls", "show": "cat", "copy": "cp", "move": "mv",
    "del": "rm", "newdir": "mkdir", "newfile": "touch",
    "say": "echo", "path": "pwd",
}

def separer_redirections(mots):
    """Sépare la commande de ses redirections.
    ['say','hi','>','f.txt'] -> (['say','hi'], None, 'f.txt', '>')"""
    commande, entree, sortie, mode = [], None, None, None
    i = 0
    while i < len(mots):
        if mots[i] in (">", ">>") and i + 1 < len(mots):
            mode = mots[i]
            sortie = mots[i + 1]
            i += 2
        elif mots[i] == "<" and i + 1 < len(mots):
            entree = mots[i + 1]
            i += 2
        else:
            commande.append(mots[i])
            i += 1
    return commande, entree, sortie, mode

def lancer(mots):
    commande, entree, sortie, mode = separer_redirections(mots)
    if not commande:
        return
    commande[0] = ALIAS.get(commande[0], commande[0])   # traduction de l'alias

    pid = os.fork()
    if pid == 0:
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        try:
            if entree:                                   # commande < fichier
                fd = os.open(entree, os.O_RDONLY)
                os.dup2(fd, 0)                           # le tuyau 0 lit le fichier
                os.close(fd)
            if sortie:                                   # commande > ou >> fichier
                flags = os.O_WRONLY | os.O_CREAT
                flags |= os.O_APPEND if mode == ">>" else os.O_TRUNC
                fd = os.open(sortie, flags, 0o644)
                os.dup2(fd, 1)                           # le tuyau 1 écrit dans le fichier
                os.close(fd)
            os.execvp(commande[0], commande)
        except FileNotFoundError:
            print("introuvable :", commande[0])
            os._exit(127)
        except OSError as e:
            print("erreur :", e)
            os._exit(1)
    else:
        os.waitpid(pid, 0)

while True:
    try:
        ligne = input("opsh> ")
    except EOFError:
        break
    mots = ligne.split()
    if not mots:
        continue
    if mots[0] == "quit":
        break
    elif mots[0] == "go":
        os.chdir(mots[1] if len(mots) > 1 else os.path.expanduser("~"))
    elif mots[0] == "osinfo":
        print("Systèmes d'Exploitation -- UIR/ESIN")
    else:
        lancer(mots)
