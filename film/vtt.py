"""Écrit site/film.vtt depuis montage.json (positions des répliques dans le film monté) et repliques.json."""
import json, pathlib, textwrap
D = pathlib.Path(__file__).parent
M = json.load(open(D / "montage.json")); R = json.load(open(D / "repliques.json"))
V = json.load(open(D / "voix.json"))
ordre = sorted(V, key=lambda n: [r["id"] for r in R].index(n))
def ts(t):
    h, r = divmod(t, 3600); m, s = divmod(r, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}"
out = ["WEBVTT", ""]
for (a, b), n in zip(M["voix"], ordre):
    texte = next(r["texte"] for r in R if r["id"] == n)
    lignes = textwrap.wrap(texte, width=max(30, len(texte) // 2 + 6))
    out += [n, f"{ts(a)} --> {ts(b + .08)}", *lignes, ""]
(D.parent / "site" / "film.vtt").write_text("\n".join(out))
print("\n".join(out))
