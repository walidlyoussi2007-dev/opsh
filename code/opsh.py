#!/usr/bin/env python3
# opsh : un mini-shell en Python (projet Systèmes d'Exploitation, UIR/ESIN)
#
# Utilisation :
#   python3 code/opsh.py               mode interactif
#   python3 code/opsh.py script.opsh   mode script

import os
import re
import readline
import shlex
import signal
import sys

# Le shell ignore Ctrl+C pour ne pas se fermer (les enfants le rétablissent)
signal.signal(signal.SIGINT, signal.SIG_IGN)

# Traduction des noms opsh vers les vraies commandes Linux
ALIAS = {
    "list": "ls", "show": "cat", "copy": "cp", "move": "mv",
    "del": "rm", "newdir": "mkdir", "newfile": "touch",
    "say": "echo", "path": "pwd",
}
BUILTINS = ["go", "quit", "export", "osinfo", "info", "past"]
COMMANDES = sorted(list(ALIAS) + BUILTINS)

fonds = []                                   # pids des commandes lancées avec &
variables = {}                               # variables locales du shell
etat = {"statut": 0, "fond": None}           # valeurs de $? et $!


def recolter(signum, frame):
    # SIGCHLD : récolter les enfants d'arrière-plan terminés (évite les zombies)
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
    return 128 - code if code < 0 else code   # tué par un signal -> 128 + signal


# ---------- substitution $(...) et `...` ----------
SUBST = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")


def capturer(texte):
    """Exécute 'texte' dans un enfant et renvoie ce qu'il affiche."""
    lecture, ecriture = os.pipe()
    pid = os.fork()
    if pid == 0:
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        os.close(lecture)
        os.dup2(ecriture, 1)                 # la sortie de l'enfant va dans le tuyau
        os.close(ecriture)
        executer_ligne(texte)
        os._exit(etat["statut"])
    os.close(ecriture)                       # le parent ne garde que le bout de lecture
    donnees = b""
    while True:
        bloc = os.read(lecture, 4096)
        if not bloc:                         # EOF : tous les écrivains ont fini
            break
        donnees += bloc
    os.close(lecture)
    os.waitpid(pid, 0)
    return donnees.decode(errors="replace").rstrip("\n").replace("\n", " ")


def substituer(ligne):
    return SUBST.sub(lambda m: capturer(m.group(1) or m.group(2)), ligne)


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
    # Tourne dans l'enfant : redirections puis exec. Ne retourne jamais.
    commande, entree, sortie, mode = separer_redirections(mots)
    try:
        if entree:
            fd = os.open(entree, os.O_RDONLY)
            os.dup2(fd, 0)                   # l'entrée standard lit le fichier
            os.close(fd)
        if sortie:
            flags = os.O_WRONLY | os.O_CREAT
            flags |= os.O_APPEND if mode == ">>" else os.O_TRUNC
            fd = os.open(sortie, flags, 0o644)
            os.dup2(fd, 1)                   # la sortie standard écrit dans le fichier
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
    precedent = None                         # bout de lecture du tuyau précédent
    for i, seg in enumerate(segments):
        dernier = (i == len(segments) - 1)
        if not dernier:
            lecture, ecriture = os.pipe()
        pid = os.fork()
        if pid == 0:                         # ENFANT
            signal.signal(signal.SIGINT, signal.SIG_DFL)
            if precedent is not None:
                os.dup2(precedent, 0)
                os.close(precedent)
            if not dernier:
                os.dup2(ecriture, 1)
                os.close(ecriture)
                os.close(lecture)
            executer_enfant(seg)
        # PARENT : fermer ce qui ne sert plus (sinon le lecteur ne voit jamais la fin)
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
    for pid in pids:                         # statut final = celui de la dernière commande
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
        os.environ[nom] = variables.get(nom, "")


def afficher_info():
    print("Commandes internes : go quit export osinfo info past")
    print("Alias : " + ", ".join(f"{a}={r}" for a, r in ALIAS.items()))
    print("Pipe : ->    Redirections : > >> <    Arrière-plan : &")


def afficher_historique():
    for i in range(1, readline.get_current_history_length() + 1):
        print(i, readline.get_history_item(i))


# ---------- exécution d'une ligne ----------
def executer_ligne(ligne):
    """Exécute une ligne. Renvoie "quit" si l'utilisateur veut quitter."""
    ligne = substituer(ligne)
    try:
        mots = shlex.split(ligne)
    except ValueError:
        print("opsh : guillemet non fermé")
        return
    mots = [etendre(m) for m in mots]
    if not mots:
        return

    fond = False
    if mots[-1] == "&":
        fond = True
        mots = mots[:-1]
        if not mots:
            return

    if re.fullmatch(r"\w+=.*", mots[0]):          # NOM=valeur
        nom, val = mots[0].split("=", 1)
        variables[nom] = val
        if nom in os.environ:
            os.environ[nom] = val
        etat["statut"] = 0
        return

    # builtins : exécutés par le shell lui-même, sans fork
    if mots[0] == "quit":
        return "quit"
    elif mots[0] == "go":
        try:
            os.chdir(mots[1] if len(mots) > 1 else os.path.expanduser("~"))
            etat["statut"] = 0
        except OSError as e:
            print("opsh : go :", e)
            etat["statut"] = 1
        return
    elif mots[0] == "export":
        faire_export(mots[1:])
        etat["statut"] = 0
        return
    elif mots[0] == "osinfo":
        print("Systèmes d'Exploitation -- UIR/ESIN")
        etat["statut"] = 0
        return
    elif mots[0] == "info":
        afficher_info()
        etat["statut"] = 0
        return
    elif mots[0] == "past":
        afficher_historique()
        etat["statut"] = 0
        return

    # découpage par ->
    segments = [[]]
    for m in mots:
        if m == "->":
            segments.append([])
        else:
            segments[-1].append(m)
    if any(len(s) == 0 for s in segments):
        print("opsh : erreur de syntaxe près de ->")
        etat["statut"] = 2
        return

    etat["statut"] = lancer(segments, fond)


# ---------- complétion avec Tab ----------
def completer(texte, n):
    avant = readline.get_line_buffer()[:readline.get_begidx()]
    if avant.strip() == "":                       # 1er mot : une commande
        candidats = [c for c in COMMANDES if c.startswith(texte)]
    else:                                         # sinon : un fichier
        dossier = os.path.dirname(texte)
        base = os.path.basename(texte)
        try:
            noms = os.listdir(dossier or ".")
        except OSError:
            noms = []
        candidats = []
        for nom in sorted(noms):
            if nom.startswith(base):
                chemin = os.path.join(dossier, nom) if dossier else nom
                if os.path.isdir(chemin):
                    chemin += "/"
                candidats.append(chemin)
    return candidats[n] if n < len(candidats) else None


def charger_rc():
    chemin = os.path.expanduser("~/.opshrc")
    if not os.path.exists(chemin):
        return
    with open(chemin) as f:
        for ligne in f:
            ligne = ligne.strip()
            if ligne and not ligne.startswith("#"):
                executer_ligne(ligne)


# ---------- mode script : if / for / while ----------
class Interruption(Exception):
    pass


def attendre(lignes, i, mot):
    if i >= len(lignes) or lignes[i] != mot:
        raise ValueError(f"'{mot}' attendu")
    return i + 1


def analyser(lignes, i, fins):
    """Transforme les lignes en instructions. S'arrête sur un mot de 'fins'."""
    instrs = []
    while i < len(lignes):
        ligne = lignes[i]
        mot = ligne.split()[0]
        if ligne in fins:
            return instrs, i
        if ligne in ("fi", "done", "else", "then", "do"):
            raise ValueError(f"'{ligne}' inattendu")

        if mot == "if":
            cond = ligne[2:].strip()
            if not cond:
                raise ValueError("if : condition manquante")
            i = attendre(lignes, i + 1, "then")
            alors, i = analyser(lignes, i, ("else", "fi"))
            sinon = []
            if i < len(lignes) and lignes[i] == "else":
                sinon, i = analyser(lignes, i + 1, ("fi",))
            i = attendre(lignes, i, "fi")
            instrs.append(("if", cond, alors, sinon))

        elif mot == "for":
            parties = ligne.split()
            if len(parties) < 4 or parties[2] != "in":
                raise ValueError("syntaxe : for VAR in valeurs")
            i = attendre(lignes, i + 1, "do")
            corps, i = analyser(lignes, i, ("done",))
            i = attendre(lignes, i, "done")
            instrs.append(("for", parties[1], " ".join(parties[3:]), corps))

        elif mot == "while":
            cond = ligne[5:].strip()
            if not cond:
                raise ValueError("while : condition manquante")
            i = attendre(lignes, i + 1, "do")
            corps, i = analyser(lignes, i, ("done",))
            i = attendre(lignes, i, "done")
            instrs.append(("while", cond, corps))

        else:
            instrs.append(("cmd", ligne))
            i += 1

    if fins:                                  # fin du fichier sans avoir fermé le bloc
        raise ValueError(f"'{fins[-1]}' manquant")
    return instrs, i


def verifier_interruption():
    # un enfant tué par Ctrl+C renvoie 130 : on arrête le script
    if etat["statut"] == 130:
        raise Interruption


def affecter(nom, val):
    variables[nom] = val
    if nom in os.environ:
        os.environ[nom] = val


def executer(instrs):
    for ins in instrs:
        genre = ins[0]

        if genre == "cmd":
            if executer_ligne(ins[1]) == "quit":
                return "quit"
            verifier_interruption()

        elif genre == "if":
            _, cond, alors, sinon = ins
            executer_ligne(cond)                        # la condition est une commande
            verifier_interruption()
            branche = alors if etat["statut"] == 0 else sinon    # 0 = vrai
            if executer(branche) == "quit":
                return "quit"

        elif genre == "for":
            _, var, liste, corps = ins
            valeurs = [etendre(v) for v in shlex.split(substituer(liste))]
            for v in valeurs:
                affecter(var, v)
                if executer(corps) == "quit":
                    return "quit"

        elif genre == "while":
            _, cond, corps = ins
            while True:
                executer_ligne(cond)
                verifier_interruption()
                if etat["statut"] != 0:                  # condition fausse : on sort
                    break
                if executer(corps) == "quit":
                    return "quit"


def lancer_script(chemin):
    try:
        with open(chemin) as f:
            lignes = [l.strip() for l in f]
    except OSError as e:
        print("opsh :", e)
        return 1
    lignes = [l for l in lignes if l and not l.startswith("#")]
    try:
        instrs, _ = analyser(lignes, 0, ())             # 1) analyser tout le fichier
        executer(instrs)                                # 2) puis exécuter
    except ValueError as e:
        print("opsh : erreur de script :", e)
        return 2
    except Interruption:
        print("opsh : script interrompu")
        return 130
    return etat["statut"]


# ---------- programme principal ----------
def main():
    if len(sys.argv) > 1:                               # mode script : opsh script.opsh
        sys.exit(lancer_script(sys.argv[1]))

    fichier_hist = os.path.expanduser("~/.opsh_history")
    try:
        readline.read_history_file(fichier_hist)
    except FileNotFoundError:
        pass
    readline.set_completer(completer)
    readline.set_completer_delims(" \t\n")
    readline.parse_and_bind("tab: complete")

    charger_rc()
    while True:
        try:
            ligne = input("opsh> ")
        except EOFError:
            print()
            break
        if executer_ligne(ligne) == "quit":
            break
    readline.write_history_file(fichier_hist)


main()
