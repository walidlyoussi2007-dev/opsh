import os
import re
import shlex
import signal

signal.signal(signal.SIGINT, signal.SIG_IGN)

ALIAS = {
    "list": "ls", "show": "cat", "copy": "cp", "move": "mv",
    "del": "rm", "newdir": "mkdir", "newfile": "touch",
    "say": "echo", "path": "pwd",
}

fonds = []                       # pids des commandes lancées avec &
variables = {}                   # variables locales du shell
etat = {"statut": 0, "fond": None}   # $? et $!

def recolter(signum, frame):
    # SIGCHLD : récolter les enfants d'arrière-plan terminés
    for pid in fonds[:]:
        try:
            fini, _ = os.waitpid(pid, os.WNOHANG)
            if fini != 0:
                fonds.remove(pid)
        except ChildProcessError:
            fonds.remove(pid)

signal.signal(signal.SIGCHLD, recolter)

# ---------- expansion des variables ----------
MOTIF = re.compile(r"\$\{(\w+)\}|\$(\?|!|\w+)")

def valeur(nom):
    if nom == "?":
        return str(etat["statut"])
    if nom == "!":
        return str(etat["fond"] or "")
    return variables.get(nom, os.environ.get(nom, ""))

def etendre(mot):
    return MOTIF.sub(lambda m: valeur(m.group(1) or m.group(2)), mot)

def code_sortie(statut):
    code = os.waitstatus_to_exitcode(statut)
    return 128 - code if code < 0 else code   # tué par signal -> 128+signal

# ---------- redirections ----------
def separer_redirections(mots):
    commande, entree, sortie, mode = [], None, None, None
    i = 0
    while i < len(mots):
        if mots[i] in (">", ">>") and i + 1 < len(mots):
            mode, sortie = mots[i], mots[i + 1]
            i += 2
        elif mots[i] == "<" and i + 1 < len(mots):
            entree = mots[i + 1]
            i += 2
        else:
            commande.append(mots[i])
            i += 1
    return commande, entree, sortie, mode

def executer_enfant(mots):
    # tourne dans l'enfant : redirections puis exec, ne retourne jamais
    commande, entree, sortie, mode = separer_redirections(mots)
    try:
        if entree:
            fd = os.open(entree, os.O_RDONLY)
            os.dup2(fd, 0)
            os.close(fd)
        if sortie:
            flags = os.O_WRONLY | os.O_CREAT
            flags |= os.O_APPEND if mode == ">>" else os.O_TRUNC
            fd = os.open(sortie, flags, 0o644)
            os.dup2(fd, 1)
            os.close(fd)
        commande[0] = ALIAS.get(commande[0], commande[0])
        os.execvp(commande[0], commande)
    except FileNotFoundError:
        print("introuvable :", commande[0])
        os._exit(127)
    except OSError as e:
        print("erreur :", e)
        os._exit(1)

# ---------- lancement (pipes, arrière-plan) ----------
def lancer(segments, fond):
    pids = []
    precedent = None
    for i, seg in enumerate(segments):
        dernier = (i == len(segments) - 1)
        if not dernier:
            lecture, ecriture = os.pipe()
        pid = os.fork()
        if pid == 0:
            signal.signal(signal.SIGINT, signal.SIG_DFL)
            if precedent is not None:
                os.dup2(precedent, 0)
                os.close(precedent)
            if not dernier:
                os.dup2(ecriture, 1)
                os.close(ecriture)
                os.close(lecture)
            executer_enfant(seg)
        pids.append(pid)
        if precedent is not None:
            os.close(precedent)
        if not dernier:
            os.close(ecriture)
            precedent = lecture

    if fond:
        print("[arrière-plan] pid", pids[-1])
        fonds.extend(pids)
        etat["fond"] = pids[-1]
        return 0
    statut = 0
    for pid in pids:                     # le statut final = celui de la dernière commande
        try:
            _, s = os.waitpid(pid, 0)
            statut = code_sortie(s)
        except ChildProcessError:
            pass
    return statut

# ---------- builtins ----------
def faire_export(args):
    for arg in args:
        if "=" in arg:
            nom, val = arg.split("=", 1)
            variables[nom] = val
        else:
            nom = arg
        os.environ[nom] = variables.get(nom, "")   # copie dans l'environnement

# ---------- boucle principale ----------
while True:
    try:
        ligne = input("opsh> ")
    except EOFError:
        break
    try:
        mots = shlex.split(ligne)        # gère les guillemets : say "a b"
    except ValueError:
        print("opsh : guillemet non fermé")
        continue
    mots = [etendre(m) for m in mots]    # $VAR, ${VAR}, $?, $!
    if not mots:
        continue

    fond = False
    if mots[-1] == "&":
        fond = True
        mots = mots[:-1]
        if not mots:
            continue

    # affectation : NOM=valeur
    if re.fullmatch(r"\w+=.*", mots[0]):
        nom, val = mots[0].split("=", 1)
        variables[nom] = val
        if nom in os.environ:            # déjà exportée : garder l'environnement à jour
            os.environ[nom] = val
        etat["statut"] = 0
        continue

    # builtins : exécutés par le shell lui-même, sans fork
    if mots[0] == "quit":
        break
    elif mots[0] == "go":
        try:
            os.chdir(mots[1] if len(mots) > 1 else os.path.expanduser("~"))
            etat["statut"] = 0
        except OSError as e:
            print("opsh : go :", e)
            etat["statut"] = 1
        continue
    elif mots[0] == "export":
        faire_export(mots[1:])
        etat["statut"] = 0
        continue
    elif mots[0] == "osinfo":
        print("Systèmes d'Exploitation -- UIR/ESIN")
        etat["statut"] = 0
        continue

    segments = [[]]
    for m in mots:
        if m == "->":
            segments.append([])
        else:
            segments[-1].append(m)
    if any(len(s) == 0 for s in segments):
        print("opsh : erreur de syntaxe près de ->")
        etat["statut"] = 2
        continue

    etat["statut"] = lancer(segments, fond)
