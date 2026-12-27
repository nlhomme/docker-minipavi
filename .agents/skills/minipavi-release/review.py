#!/usr/bin/env python3
"""Conduit la revue d'une release de MiniPavi pour un modèle au contexte limité.
  review.py start [OLD] [NEW]   prépare la revue (par défaut : reviewed-version -> dernière release)
  review.py next                affiche le prochain morceau de différences à lire
  review.py note 'TEXTE'        enregistre la note de ce morceau, passe au suivant
  review.py checks              lance test.sh et les contrôles des deux sites
  review.py report              affiche tout ce qu'il faut pour écrire le rapport
  review.py done                note la version comme relue (seulement quand le propriétaire le dit)
  review.py selftest            contrôle ce script
Tout est gardé dans ~/.cache/minipavi-review : une revue survit à un résumé du contexte ou à une nouvelle session.
Les différences sont affichées d'ici, jamais par `git diff` dans le shell : dans Pi, rtk les raccourcit.
Les messages affichés sont en anglais : ils s'adressent au modèle, comme SKILL.md.
"""
import contextlib, difflib, json, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DOCKER = Path(__file__).resolve().parents[3]
SITES = DOCKER.parent
UPSTREAM = Path.home() / ".cache/minipavi-upstream"
WORK = Path.home() / ".cache/minipavi-review"
STATE = WORK / "state.json"
# Partagé avec la version de la skill pour Claude Code : les deux savent ce qui a été relu
REVIEWED = Path.home() / ".claude/skills/minipavi-release/reviewed-version"
PART = 14000  # caractères, environ 5000 tokens
LINE = 1000   # les lignes plus longues (code minifié) sont coupées
CLIENT = "services/MiniPaviAcc/MiniPaviCli.php"
IMAGE = "minipavi-review"  # à part : nlhomme-minitel:dev est l'image de développement du propriétaire

# La première zone qui correspond gagne ; le reste va dans Other : aucun fichier n'est oublié
AREAS = [
    ("Client library", r"services/MiniPaviAcc/MiniPaviCli\.php$",
     "New functions, constants or parameters a service can use?"),
    ("Emulator pages and WebMedia", r"(emulminitel/(index[^/]*\.php|import/|.*minipavi-webmedia\.(js|css)$)|webmedia/)",
     "What changes for the visitor? What could break? (not Videotex drawing)"),
    ("Emulator drawing code", r"emulminitel/(library|css|font|app)/",
     "New escape sequences a service can send? What is drawn differently?"),
    ("Configuration samples", r"(minipavi-(base|full)\.conf|services/EXTcall/extcall\.conf|services/MiniPaviAcc/paviacc\.conf|asterisk/)",
     "New or renamed settings?"),
    ("Gateway", r"(minipavi\.php|lib/|css/)",
     "New command names (case '...'), new param fields (param->...), new constants? Bug fixes? What could break?"),
    ("Services", r"services/", "What changes in the services shipped with MiniPavi?"),
    ("Other", r"", "Anything that matters to a site, the images or the documentation?"),
]


def git(*args):
    return subprocess.run(["git", "-C", str(UPSTREAM), *args], check=True, capture_output=True).stdout.decode("utf-8", "replace")


def area_of(path):
    return next(i for i, (_, pattern, _) in enumerate(AREAS) if re.match(pattern, path))


def split(text, size=PART):
    """Coupe un diff en morceaux d'au plus `size` caractères, entre deux lignes, sans en perdre."""
    parts, current, length = [], [], 0
    for line in text.splitlines():
        if len(line) > LINE:
            line = line[:LINE] + " [line cut]"
        if current and length + len(line) + 1 > size:
            parts.append("\n".join(current))
            current, length = [], 0
        current.append(line)
        length += len(line) + 1
    return parts + ["\n".join(current)] if current else parts


def load():
    if not STATE.exists():
        sys.exit("No review in progress. Run: review.py start")
    return json.loads(STATE.read_text())


def save(state):
    WORK.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1))


def saved(state):
    """Où est mise de côté une revue quand on en commence une autre."""
    return WORK / f"state-{state['old']}-{state['new']}.json".replace("/", "_")


def start(old=None, new=None):
    if not (UPSTREAM / ".git").exists():
        subprocess.run(["git", "clone", "-q", "https://github.com/ludosevilla/minipavi", str(UPSTREAM)], check=True)
    git("fetch", "-q", "--tags", "origin")
    old = old or REVIEWED.read_text().strip()
    # Même source que les Dockerfiles : la dernière release publiée
    new = new or subprocess.run(["gh", "api", "repos/ludosevilla/minipavi/releases/latest", "-q", ".tag_name"],
                                check=True, capture_output=True, text=True).stdout.strip()
    if old == new:
        print(f"Nothing new: {new} is already reviewed. STOP HERE and tell the owner.")
        return
    if subprocess.run(["git", "-C", str(UPSTREAM), "rev-parse", old, new], capture_output=True).returncode:
        sys.exit(f"Unknown version: {old} or {new}. The review in progress, if any, is unchanged.")
    wanted = {"old": old, "new": new}
    if STATE.exists():
        state = load()
        if (state["old"], state["new"]) != (old, new):
            STATE.rename(saved(state))
            print(f"Review {state['old']} -> {state['new']} set aside, nothing is lost. To go back to it: review.py start {state['old']} {state['new']}")
    if not STATE.exists() and saved(wanted).exists():
        saved(wanted).rename(STATE)
    if STATE.exists():
        state = load()
        print(f"Review {old} -> {new} already started: {len(state['notes'])} of {len(state['parts'])} parts noted.")
        print("NEXT COMMAND: review.py next")
        return
    files = [f for f in git("diff", "--name-only", "--no-renames", old, new).splitlines() if f]
    parts = []
    for i, (title, _, _) in enumerate(AREAS):
        mine = [f for f in files if area_of(f) == i]
        # -w : MiniPavi réindente souvent des fichiers entiers
        text = git("diff", "-w", "-U2", "--no-renames", old, new, "--", *mine) if mine else ""
        parts += [{"area": i, "text": t} for t in split(text)]
        print(f"{title}: " + (", ".join(mine) or "no change"))
    save({"old": old, "new": new, "files": files, "parts": parts, "notes": [], "checks": None})
    print(f"\nReview {old} -> {new}: {len(parts)} parts to read.\nNEXT COMMAND: review.py next")


def next_part():
    state = load()
    n, total = len(state["notes"]), len(state["parts"])
    if n == total:
        print(f"All {total} parts are noted.\nNEXT COMMAND: review.py checks")
        return
    part = state["parts"][n]
    title, _, question = AREAS[part["area"]]
    if not part["text"].startswith("diff --git"):
        before = "\n".join(p["text"] for p in state["parts"][:n])
        title += f" (continues {re.findall(r'^diff --git a/(.*) b/', before, re.M)[-1]})"
    print(f"PART {n + 1} of {total} - {title}\n{part['text']}\n")
    print(f"QUESTION for part {n + 1}: {question}")
    print("NEXT COMMAND: review.py note '...'  (single quotes, no apostrophe inside; exact names from the lines above; 'nothing for a service' if so)")


def note(text):
    state = load()
    if len(state["notes"]) == len(state["parts"]):
        sys.exit("All parts are already noted. NEXT COMMAND: review.py checks")
    if len(text.strip()) < 15:
        sys.exit("Note too short: say what changed, with exact names.")
    state["notes"].append(text.strip())
    save(state)
    print(f"Note {len(state['notes'])} of {len(state['parts'])} saved.\n")
    next_part()


def run(name, command, cwd):
    result = subprocess.run(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    log = WORK / f"{name}.log"
    log.write_bytes(result.stdout)
    last = result.stdout.decode("utf-8", "replace").strip().splitlines()[-1:]
    return f"{'PASS' if result.returncode == 0 else 'FAIL'} {name}: {' '.join(last)[:200]} (log: {log})"


def checks():
    state = load()
    if len(state["notes"]) < len(state["parts"]):
        sys.exit("Some parts are not read yet. NEXT COMMAND: review.py next")
    site, template = SITES / "nlhomme-minitel", SITES / "minitel-template"
    results = [run("build-image", ["docker", "build", "-t", IMAGE, "-f", "staging-Dockerfile", "."], site)]
    php = ["docker", "run", "--rm", "--entrypoint", "php"]
    jobs = [("test.sh", ["./test.sh", state["new"], "asterisk"], DOCKER)]
    site_jobs = [(f"check-{repo.name}", php + ["-v", f"{repo}/src:/var/www/html:ro", IMAGE, "/var/www/html/engine/check.php",
                                               "site.yaml", "showcase.yaml"], repo) for repo in (site, template)]
    site_jobs.append(("tests-nlhomme-minitel", php + ["-v", f"{site}:/app", "-w", "/app", IMAGE, "tests/run.php"], site))
    if results[0].startswith("PASS"):
        jobs += site_jobs
    else:  # une ancienne image donnerait un résultat trompeur
        results += [f"NOT RUN {name}: the image did not build" for name, _, _ in site_jobs]
    with ThreadPoolExecutor() as pool:
        results += pool.map(lambda job: run(*job), jobs)
    state["checks"] = results
    save(state)
    print("\n".join(results) + "\nNEXT COMMAND: review.py report")


def differing(a, b):
    """Nombre de lignes différentes entre deux textes, sans compter celles attendues entre les sites."""
    expected = r"DEFAULT_MINIPAVI_GW|\$redirectUrl|@author|^\?>$"
    a, b = ([l for l in text.splitlines() if not re.search(expected, l.strip())] for text in (a, b))
    return sum(l[0] in "+-" for l in list(difflib.unified_diff(a, b, n=0, lineterm=""))[2:])


def xml_settings(text):
    """Les balises d'une configuration XML, avec leur section : {"capture/key", ...}. Rien pour les autres formats."""
    if "<?xml" not in text[:100]:
        return set()
    found, stack = set(), [""]
    for closing, tag in re.findall(r"<(/?)([a-zA-Z_][\w-]*)[^>]*>", re.sub(r"<!--.*?-->", "", text, flags=re.S)):
        if not closing:
            found.add(f"{stack[-1]}/{tag}")
            stack.append(tag)
        elif tag in stack:
            while stack.pop() != tag:
                pass
    return found


def facts(state):
    yes = lambda title: any(AREAS[area_of(f)][0] == title for f in state["files"])
    out = [f"Client library changed: {'YES' if yes('Client library') else 'NO'}",
           f"Emulator drawing code changed: {'YES' if yes('Emulator drawing code') else 'NO'}"]
    upstream = git("show", f"{state['new']}:{CLIENT}")
    for name in ("minitel-template", "nlhomme-minitel"):
        copy = (SITES / name / "src/engine/MiniPaviCli.php").read_text(errors="replace")
        count = differing(upstream, copy)
        out.append(f"{name}: MiniPaviCli.php " + ("up to date with upstream" if not count else f"differs from upstream by {count} unexpected lines"))
    a, b = (SITES / n / "src/engine" for n in ("minitel-template", "nlhomme-minitel"))
    names = {p.relative_to(r) for r in (a, b) for p in r.rglob("*") if p.is_file()}
    odd = [str(n) for n in sorted(names) if not ((a / n).exists() and (b / n).exists())
           or differing((a / n).read_text(errors="replace"), (b / n).read_text(errors="replace"))]
    out.append("Engines of the two sites: " + ("identical, apart from the expected lines" if not odd else "UNEXPECTED difference in " + ", ".join(odd)))
    configs = [f for f in state["files"] if AREAS[area_of(f)][0] == "Configuration samples"]
    def upstream_settings(ref):
        paths = git("ls-tree", "-r", "--name-only", ref, "--", *configs).splitlines() if configs else []
        return set().union(*(xml_settings(git("show", f"{ref}:{path}")) for path in paths))
    ours = set().union(*(xml_settings(p.read_text(errors="replace")) for p in DOCKER.glob("*/**/*.template")))
    missing = sorted(upstream_settings(state["new"]) - upstream_settings(state["old"]) - ours)
    out.append("New upstream XML settings (section/name) absent from the docker-minipavi templates: " + (", ".join(missing) or "none")
               + ". Asterisk files are not XML and not covered here: see your notes")
    return out


def report():
    state = load()
    if len(state["notes"]) < len(state["parts"]):
        sys.exit("Some parts are not read yet. NEXT COMMAND: review.py next")
    print(f"REVIEW {state['old']} -> {state['new']}\n\nFACTS (established by the script, copy them as they are)")
    print("\n".join("- " + f for f in facts(state)))
    print("\nCHECKS")
    print("\n".join("- " + c for c in state["checks"] or ["NOT RUN: say so in the report"]))
    print("\nYOUR NOTES")
    for part, text in zip(state["parts"], state["notes"]):
        print(f"- [{AREAS[part['area']][0]}] {text}")


def version(tag):
    """[1, 6, 1] pour 1.6.1 ; vide, donc jamais plus récent, pour une branche ou un commit."""
    return [int(n) for n in tag.split(".")] if re.fullmatch(r"\d+(\.\d+)*", tag) else []


def done():
    state = load()
    if len(state["notes"]) < len(state["parts"]):
        sys.exit("Not recorded: some parts are not read yet. NEXT COMMAND: review.py next")
    if not state["checks"]:
        sys.exit("Not recorded: the checks have not run. NEXT COMMAND: review.py checks")
    current = REVIEWED.read_text().strip()
    if state["old"] != current:
        sys.exit(f"Not recorded: this review starts from {state['old']}, but {current} is the last reviewed version.")
    if version(state["new"]) <= version(current):
        sys.exit(f"Not recorded: {state['new']} is not newer than {current}, the last reviewed version.")
    REVIEWED.write_text(state["new"] + "\n")
    print(f"Recorded: {state['new']} is reviewed.")


def selftest_done():
    """`done` n'enregistre qu'une revue complète et plus récente ; essayé dans un dossier temporaire."""
    global WORK, STATE, REVIEWED
    with tempfile.TemporaryDirectory() as folder:
        WORK = Path(folder)
        STATE, REVIEWED = WORK / "state.json", WORK / "reviewed-version"
        good = {"old": "1.6.1", "new": "1.7.0", "parts": [{}], "notes": ["n"], "checks": ["PASS"]}
        for change in ({"notes": []}, {"checks": None}, {"old": "1.6.0"}, {"new": "1.6.0"}, {"new": "fix-2"}, {}):
            REVIEWED.write_text("1.6.1\n")
            save(good | change)
            with contextlib.suppress(SystemExit), contextlib.redirect_stdout(None):
                done()
            assert REVIEWED.read_text().strip() == ("1.6.1" if change else "1.7.0"), change


def selftest():
    text = "\n".join(f"+line {i}" for i in range(5000))
    parts = split(text, 1000)
    assert "\n".join(parts) == text and all(len(p) <= 1000 for p in parts)
    assert split("") == [] and split("x" * (LINE + 1))[0].endswith("[line cut]")
    names = {f: AREAS[area_of(f)][0] for f in (CLIENT, "emulminitel/library/minitel/minitel-minipavi-webmedia.js",
             "emulminitel/css/minitel-minipavi-webmedia.css", "emulminitel/library/minitel/decoder.js",
             "lib/class.MiniPavi.php", "minipavi-full.conf", "services/EXTcall/index.php", "README.md")}
    assert list(names.values()) == ["Client library", "Emulator pages and WebMedia", "Emulator pages and WebMedia",
                                    "Emulator drawing code", "Gateway", "Configuration samples", "Services", "Other"], names
    assert differing("a\n@author X\n", "a\n@author Y\n") == 0 and differing("a\n", "b\n") == 2
    assert differing("a\nb\n", "b\na\n") and differing("a\na\n", "a\n") == 1 and differing("a\n", "a\n") == 0
    assert xml_settings("<?xml?><c><!-- <no> --><a><key>1</key></a><b x='1'><key>2</key></b></c>") == {"/c", "c/a", "a/key", "c/b", "b/key"}
    assert xml_settings("callerid=<sip:1>") == set()
    assert version("1.10.0") > version("1.9.2") and version("fix-2") <= version("1.6.1")
    selftest_done()
    print("OK")


COMMANDS = {"start": start, "next": next_part, "note": note, "checks": checks, "report": report, "done": done, "selftest": selftest}
if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)
    try:
        COMMANDS[sys.argv[1]](*sys.argv[2:])
    except TypeError as error:
        sys.exit(f"Wrong arguments: {error}\n{__doc__}")
